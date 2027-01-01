// SPDX-License-Identifier: GPL-2.0-only
/*
 * Samsung S2MM005 USB Type-C / PD Controller Driver
 *
 * Designed for the Samsung Galaxy Book Go LTE (SC7180), Port A (i2c-2 @ 0x33)
 * and Port B (i2c-7 @ 0x33). Register protocol (16-bit LE address, 5x 0x0008
 * LPM wake, 0x0020..0x0023 state word) decoded from Samsung Windows EmuEC.sys.
 *
 * Defaults to non-intrusive read-only polling so active USB-PD charging is
 * never disturbed; updates Linux Type-C port roles and orientation switch.
 */

#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/property.h>
#include <linux/usb/typec.h>
#include <linux/usb/typec_altmode.h>
#include <linux/usb/typec_mux.h>
#include <linux/workqueue.h>

#define S2MM005_REG_FW_VER		0x0000
#define S2MM005_REG_LPM_WAKE		0x0008
#define S2MM005_REG_CMD			0x0010
#define S2MM005_REG_STATE		0x0020

/* Byte 1 (0x0021): CC1 / CC2 state nibbles (0x4 = open/unterminated on HW) */
#define S2MM005_CC1_MASK		0x07
#define S2MM005_CC2_SHIFT		4
#define S2MM005_CC2_MASK		0x70
#define S2MM005_CC_OPEN			0x04

/* Byte 3 (0x0023): plug / role / fault flags (EmuEC.sys 0x00f738..0x00f818) */
#define S2MM005_B3_ATTACH		BIT(0)
#define S2MM005_B3_IS_DFP		BIT(1)
#define S2MM005_B3_IS_SOURCE		BIT(2)
#define S2MM005_B3_RP_MASK		GENMASK(4, 3)
#define S2MM005_B3_CC_SHORT		BIT(5)
#define S2MM005_B3_SBU_SHORT		BIT(6)

static unsigned int poll_ms = 5000;
module_param(poll_ms, uint, 0644);
MODULE_PARM_DESC(poll_ms, "Fallback polling interval in ms when no IRQ is wired (1000..30000, default 5000)");

static bool control_vbus;
module_param(control_vbus, bool, 0644);
MODULE_PARM_DESC(control_vbus, "Drive optional vbus-gpios on DFP+Source (default: N)");

static bool use_irq;
module_param(use_irq, bool, 0644);
MODULE_PARM_DESC(use_irq, "Request client IRQ and write 0x0010=0x01 clear (default: N, read-only poll)");

struct s2mm005 {
	struct i2c_client *client;
	struct device *dev;
	struct typec_port *port;
	struct typec_partner *partner;
	struct typec_switch *sw;
	struct typec_mux *mux;
	struct gpio_desc *vbus_gpio;
	struct delayed_work work;
	bool irq_requested;
	struct mutex lock;

	u8 fw_ver[4];
	u8 raw_state[4];
	bool attached;
	enum typec_orientation orientation;
	enum typec_data_role data_role;
	enum typec_role pwr_role;
};

static int s2mm005_read_block(struct s2mm005 *chip, u16 reg, u8 *buf, u16 len)
{
	u8 addr[2] = { reg & 0xff, reg >> 8 };
	struct i2c_msg msgs[2] = {
		{
			.addr = chip->client->addr,
			.flags = 0,
			.len = sizeof(addr),
			.buf = addr,
		},
		{
			.addr = chip->client->addr,
			.flags = I2C_M_RD,
			.len = len,
			.buf = buf,
		},
	};
	int ret = i2c_transfer(chip->client->adapter, msgs, ARRAY_SIZE(msgs));

	return (ret == ARRAY_SIZE(msgs)) ? 0 : (ret < 0 ? ret : -EIO);
}

static int s2mm005_write_u8(struct s2mm005 *chip, u16 reg, u8 val)
{
	u8 pkt[3] = { reg & 0xff, reg >> 8, val };
	struct i2c_msg msg = {
		.addr = chip->client->addr,
		.flags = 0,
		.len = sizeof(pkt),
		.buf = pkt,
	};
	int ret = i2c_transfer(chip->client->adapter, &msg, 1);

	return (ret == 1) ? 0 : (ret < 0 ? ret : -EIO);
}

/* EmuEC.sys 0x00efa0: 5 dummy reads of 0x0008 + 10 us settle to wake LPM */
static void s2mm005_lpm_wake(struct s2mm005 *chip)
{
	u8 dummy;
	int i;

	for (i = 0; i < 5; i++)
		s2mm005_read_block(chip, S2MM005_REG_LPM_WAKE, &dummy, 1);
	udelay(20);
}

/* Observed after idle. A 10 ms delay helped, but wake time is not known. */
static bool s2mm005_transient(const u8 *s)
{
	return (s[0] == 0xa3 || s[0] == 0) && !s[1] && !s[2] && !s[3];
}

/* Returns false, keeping the last state, if the chip gave no usable state. */
static bool s2mm005_update_locked(struct s2mm005 *chip)
{
	u8 s[4] = {};
	u8 cc1, cc2, b3;
	bool attached, dfp, src;
	enum typec_orientation orient;
	enum typec_data_role drole;
	enum typec_role prole;
	struct typec_mux_state mstate = {};

	s2mm005_lpm_wake(chip);
	if (s2mm005_read_block(chip, S2MM005_REG_STATE, s, sizeof(s)))
		return false;
	if (s2mm005_transient(s)) {
		usleep_range(10000, 12000);
		if (s2mm005_read_block(chip, S2MM005_REG_STATE, s, sizeof(s)) ||
		    s2mm005_transient(s))
			return false;
	}

	memcpy(chip->raw_state, s, sizeof(s));
	cc1 = s[1] & S2MM005_CC1_MASK;
	cc2 = (s[1] & S2MM005_CC2_MASK) >> S2MM005_CC2_SHIFT;
	b3 = s[3];

	/*
	 * Hardware verification (FW 07.00.00.02):
	 *  - Unattached port: s = 00:44:ff:08 (s[0]==0, cc1==4, cc2==4, b3 BIT(0)==0)
	 *  - Active PD sink:  s = 15:42:ff:00 / 15:00:ff:19 (s[0]==0x15, active CC != 4)
	 */
	attached = !!(b3 & S2MM005_B3_ATTACH) || (s[0] != 0);
	dfp = !!(b3 & S2MM005_B3_IS_DFP);
	src = !!(b3 & S2MM005_B3_IS_SOURCE);

	if (!attached)
		orient = TYPEC_ORIENTATION_NONE;
	else if (cc1 != S2MM005_CC_OPEN && cc2 == S2MM005_CC_OPEN)
		orient = TYPEC_ORIENTATION_NORMAL;
	else if (cc2 != S2MM005_CC_OPEN && cc1 == S2MM005_CC_OPEN)
		orient = TYPEC_ORIENTATION_REVERSE;
	else if (chip->orientation != TYPEC_ORIENTATION_NONE)
		orient = chip->orientation;
	else
		orient = TYPEC_ORIENTATION_NORMAL;

	drole = dfp ? TYPEC_HOST : TYPEC_DEVICE;
	prole = src ? TYPEC_SOURCE : TYPEC_SINK;

	if (orient != chip->orientation) {
		chip->orientation = orient;
		typec_set_orientation(chip->port, orient);
		if (chip->sw)
			typec_switch_set(chip->sw, orient);
		if (chip->mux) {
			mstate.mode = attached ? TYPEC_STATE_USB : TYPEC_STATE_SAFE;
			typec_mux_set(chip->mux, &mstate);
		}
	}

	if (drole != chip->data_role) {
		chip->data_role = drole;
		typec_set_data_role(chip->port, drole);
	}

	if (prole != chip->pwr_role) {
		chip->pwr_role = prole;
		typec_set_pwr_role(chip->port, prole);
	}

	if (control_vbus && chip->vbus_gpio) {
		bool vbus_on = attached && src &&
			       !(b3 & (S2MM005_B3_CC_SHORT | S2MM005_B3_SBU_SHORT));
		gpiod_set_value_cansleep(chip->vbus_gpio, vbus_on);
	}

	if (attached != chip->attached) {
		chip->attached = attached;
		if (attached) {
			struct typec_partner_desc pdesc = {};

			if (!chip->partner) {
				chip->partner = typec_register_partner(chip->port, &pdesc);
				if (IS_ERR(chip->partner))
					chip->partner = NULL;
			}
		} else if (chip->partner) {
			typec_unregister_partner(chip->partner);
			chip->partner = NULL;
		}
		dev_info(chip->dev,
			 "attach=%d orient=%d dfp=%d src=%d cc1=%u cc2=%u pd=%u raw=%02x:%02x:%02x:%02x\n",
			 attached, orient, dfp, src, cc1, cc2, s[2],
			 s[0], s[1], s[2], s[3]);
	}
	return true;
}

static void s2mm005_schedule(struct s2mm005 *chip)
{
	schedule_delayed_work(&chip->work,
			      msecs_to_jiffies(clamp(poll_ms, 1000U, 30000U)));
}

static void s2mm005_work(struct work_struct *w)
{
	struct s2mm005 *chip = container_of(to_delayed_work(w), struct s2mm005, work);
	bool ok;

	mutex_lock(&chip->lock);
	ok = s2mm005_update_locked(chip);
	mutex_unlock(&chip->lock);

	/* In IRQ mode this only runs until a missed state has been read. */
	if (!ok || !chip->irq_requested)
		s2mm005_schedule(chip);
}

static irqreturn_t s2mm005_irq_thread(int irq, void *data)
{
	struct s2mm005 *chip = data;

	mutex_lock(&chip->lock);
	/* The interrupt is cleared below, so a missed state must be read later. */
	if (!s2mm005_update_locked(chip))
		s2mm005_schedule(chip);
	s2mm005_lpm_wake(chip);
	s2mm005_write_u8(chip, S2MM005_REG_CMD, 0x01);
	mutex_unlock(&chip->lock);
	return IRQ_HANDLED;
}

static ssize_t state_raw_show(struct device *dev,
			      struct device_attribute *attr, char *buf)
{
	struct s2mm005 *chip = dev_get_drvdata(dev);
	u8 s[4], fw[4];

	mutex_lock(&chip->lock);
	s2mm005_update_locked(chip);
	memcpy(s, chip->raw_state, sizeof(s));
	memcpy(fw, chip->fw_ver, sizeof(fw));
	mutex_unlock(&chip->lock);

	return sysfs_emit(buf,
			  "fw=%02x.%02x.%02x.%02x state=%02x:%02x:%02x:%02x attach=%d cc1=%u cc2=%u pd=%u dfp=%d src=%d\n",
			  fw[0], fw[1], fw[2], fw[3],
			  s[0], s[1], s[2], s[3],
			  chip->attached,
			  s[1] & S2MM005_CC1_MASK,
			  (s[1] & S2MM005_CC2_MASK) >> S2MM005_CC2_SHIFT,
			  s[2],
			  !!(s[3] & S2MM005_B3_IS_DFP),
			  !!(s[3] & S2MM005_B3_IS_SOURCE));
}
static DEVICE_ATTR_RO(state_raw);

static struct attribute *s2mm005_attrs[] = {
	&dev_attr_state_raw.attr,
	NULL,
};
ATTRIBUTE_GROUPS(s2mm005);

static int s2mm005_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct typec_capability cap = {};
	struct fwnode_handle *conn;
	struct s2mm005 *chip;
	bool ok;
	int ret;

	if (!i2c_check_functionality(client->adapter, I2C_FUNC_I2C))
		return -EOPNOTSUPP;

	chip = devm_kzalloc(dev, sizeof(*chip), GFP_KERNEL);
	if (!chip)
		return -ENOMEM;

	chip->client = client;
	chip->dev = dev;
	chip->orientation = TYPEC_ORIENTATION_NONE;
	chip->data_role = TYPEC_DEVICE;
	chip->pwr_role = TYPEC_SINK;
	mutex_init(&chip->lock);
	INIT_DELAYED_WORK(&chip->work, s2mm005_work);
	i2c_set_clientdata(client, chip);

	s2mm005_lpm_wake(chip);
	ret = s2mm005_read_block(chip, S2MM005_REG_FW_VER,
				 chip->fw_ver, sizeof(chip->fw_ver));
	if (ret)
		return dev_err_probe(dev, ret,
				     "S2MM005 did not respond at 0x%02x\n",
				     client->addr);

	chip->vbus_gpio = devm_gpiod_get_optional(dev, "vbus",
						  control_vbus ? GPIOD_OUT_LOW : GPIOD_ASIS);
	if (IS_ERR(chip->vbus_gpio))
		return dev_err_probe(dev, PTR_ERR(chip->vbus_gpio),
				     "failed to get vbus-gpios\n");

	conn = device_get_named_child_node(dev, "connector");
	chip->sw = fwnode_typec_switch_get(conn ? conn : dev_fwnode(dev));
	if (IS_ERR(chip->sw)) {
		ret = PTR_ERR(chip->sw);
		fwnode_handle_put(conn);
		return dev_err_probe(dev, ret, "typec switch not ready\n");
	}

	chip->mux = fwnode_typec_mux_get(conn ? conn : dev_fwnode(dev));
	if (IS_ERR(chip->mux)) {
		ret = PTR_ERR(chip->mux);
		typec_switch_put(chip->sw);
		fwnode_handle_put(conn);
		return dev_err_probe(dev, ret, "typec mux not ready\n");
	}

	cap.type = TYPEC_PORT_DRP;
	cap.data = TYPEC_PORT_DRD;
	cap.revision = USB_TYPEC_REV_1_2;
	cap.pd_revision = 0x0200;
	cap.fwnode = conn ? conn : dev_fwnode(dev);
	cap.driver_data = chip;

	chip->port = typec_register_port(dev, &cap);
	fwnode_handle_put(conn);
	if (IS_ERR(chip->port)) {
		ret = PTR_ERR(chip->port);
		typec_mux_put(chip->mux);
		typec_switch_put(chip->sw);
		return dev_err_probe(dev, ret, "failed to register typec port\n");
	}

	if (use_irq && client->irq > 0) {
		/* The handler can queue recovery work before request returns. */
		chip->irq_requested = true;
		ret = devm_request_threaded_irq(dev, client->irq, NULL,
						s2mm005_irq_thread,
						IRQF_TRIGGER_LOW | IRQF_ONESHOT,
						dev_name(dev), chip);
		if (ret) {
			chip->irq_requested = false;
			dev_warn(dev, "IRQ request failed (%d), using polling\n", ret);
		}
	}

	dev_info(dev, "Samsung S2MM005 FW %02x.%02x.%02x.%02x ready (irq=%d, poll=%u ms, ro=%d)\n",
		 chip->fw_ver[0], chip->fw_ver[1], chip->fw_ver[2], chip->fw_ver[3],
		 chip->irq_requested, clamp(poll_ms, 1000U, 30000U), !chip->irq_requested && !control_vbus);

	mutex_lock(&chip->lock);
	ok = s2mm005_update_locked(chip);
	mutex_unlock(&chip->lock);

	if (!ok || !chip->irq_requested)
		s2mm005_schedule(chip);
	return 0;
}

static void s2mm005_remove(struct i2c_client *client)
{
	struct s2mm005 *chip = i2c_get_clientdata(client);

	/* The IRQ thread takes chip->lock and uses the Type-C objects below. */
	if (chip->irq_requested)
		devm_free_irq(&client->dev, client->irq, chip);
	cancel_delayed_work_sync(&chip->work);
	mutex_lock(&chip->lock);
	if (chip->partner) {
		typec_unregister_partner(chip->partner);
		chip->partner = NULL;
	}
	mutex_unlock(&chip->lock);

	typec_unregister_port(chip->port);
	typec_mux_put(chip->mux);
	typec_switch_put(chip->sw);
}

static const struct i2c_device_id s2mm005_id[] = {
	{ "s2mm005" },
	{ }
};
MODULE_DEVICE_TABLE(i2c, s2mm005_id);

static const struct of_device_id s2mm005_of_match[] = {
	{ .compatible = "samsung,s2mm005" },
	{ }
};
MODULE_DEVICE_TABLE(of, s2mm005_of_match);

static struct i2c_driver s2mm005_driver = {
	.driver = {
		.name = "s2mm005-pd",
		.of_match_table = s2mm005_of_match,
		.dev_groups = s2mm005_groups,
	},
	.probe = s2mm005_probe,
	.remove = s2mm005_remove,
	.id_table = s2mm005_id,
};
module_i2c_driver(s2mm005_driver);

MODULE_DESCRIPTION("Samsung S2MM005 USB Type-C / PD Controller driver");
MODULE_LICENSE("GPL");

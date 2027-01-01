// SPDX-License-Identifier: GPL-2.0-only
/*
 * Parade PS8743B USB Type-C SuperSpeed / DisplayPort Redriver Switch Driver
 *
 * Designed for the Samsung Galaxy Book Go LTE (SC7180), right-hand USB-C port
 * (i2c-1 @ 0x10, enable GPIO TLMM 67). Register values cross-verified against
 * Samsung Windows EmuEC.sys disassembly and hardware register dumps.
 */

#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/pm.h>
#include <linux/property.h>
#include <linux/usb/typec_dp.h>
#include <linux/usb/typec_mux.h>

#define PS8743_REG_MODE			0x00
#define PS8743_REG_STATUS		0x09
#define PS8743_REG_USB_EQ_TX		0x32
#define PS8743_REG_USB_EQ_35		0x35
#define PS8743_REG_USB_EQ_RX		0x3b
#define PS8743_REG_USB_EQ_3E		0x3e
#define PS8743_REG_REV2			0xf0
#define PS8743_REG_REV1			0xf1
#define PS8743_REG_CHIP_ID2		0xf2
#define PS8743_REG_CHIP_ID1		0xf3

#define PS8743_CHIP_ID1_VAL		0x87
#define PS8743_CHIP_ID2_VAL		0x41

/* Mode values from EmuEC.sys (0x008068..0x008330) */
#define PS8743_MODE_SAFE		0xab
#define PS8743_MODE_USB3_NORMAL		0xba
#define PS8743_MODE_USB3_FLIP		0xbe
#define PS8743_MODE_DP4_NORMAL		0xeb
#define PS8743_MODE_DP4_FLIP		0xef
#define PS8743_MODE_DP2_USB3_NORMAL	0xfb
#define PS8743_MODE_DP2_USB3_FLIP	0xff

/* Board-calibrated EQ / swing settings from EmuEC.sys (0x008004..0x008048) */
#define PS8743_EQ_32_VAL		0xa0
#define PS8743_EQ_35_VAL		0x40
#define PS8743_EQ_3B_VAL		0x80
#define PS8743_EQ_3E_VAL		0x40

static bool default_usb3 = true;
module_param(default_usb3, bool, 0644);
MODULE_PARM_DESC(default_usb3, "Keep USB3 SuperSpeed path enabled when orientation is unknown (default: Y)");

static bool read_only;
module_param(read_only, bool, 0644);
MODULE_PARM_DESC(read_only, "Probe and expose status without writing PS8743 registers (default: N)");

struct ps8743 {
	struct i2c_client *client;
	struct device *dev;
	struct gpio_desc *enable_gpio;
	struct typec_switch_dev *sw;
	struct typec_mux_dev *mux;
	struct mutex lock;

	enum typec_orientation orientation;
	unsigned long mode;
	u16 svid;		/* alternate mode that @mode belongs to, 0 if none */
	u8 cur_reg_mode;
	u8 rev1;
	u8 rev2;
};

static int ps8743_read(struct ps8743 *ps, u8 reg, u8 *val)
{
	int ret = i2c_smbus_read_byte_data(ps->client, reg);

	if (ret < 0)
		return ret;
	*val = (u8)ret;
	return 0;
}

static int ps8743_write(struct ps8743 *ps, u8 reg, u8 val)
{
	if (read_only)
		return 0;
	return i2c_smbus_write_byte_data(ps->client, reg, val);
}

static int ps8743_program_eq(struct ps8743 *ps)
{
	static const struct {
		u8 reg;
		u8 val;
	} eq_init[] = {
		{ PS8743_REG_USB_EQ_TX, PS8743_EQ_32_VAL },
		{ PS8743_REG_USB_EQ_35, PS8743_EQ_35_VAL },
		{ PS8743_REG_USB_EQ_RX, PS8743_EQ_3B_VAL },
		{ PS8743_REG_USB_EQ_3E, PS8743_EQ_3E_VAL },
	};
	unsigned int i;
	int ret;

	for (i = 0; i < ARRAY_SIZE(eq_init); i++) {
		ret = ps8743_write(ps, eq_init[i].reg, eq_init[i].val);
		if (ret)
			return ret;
	}
	return 0;
}

static u8 ps8743_calc_mode(struct ps8743 *ps)
{
	bool flip = (ps->orientation == TYPEC_ORIENTATION_REVERSE);

	if (ps->orientation == TYPEC_ORIENTATION_NONE)
		return default_usb3 ? PS8743_MODE_USB3_NORMAL : PS8743_MODE_SAFE;

	if (ps->mode == TYPEC_STATE_SAFE)
		return PS8743_MODE_SAFE;

	/* USB4 and accessory modes have the same numbers as DP states C, D and E. */
	if (ps->svid == USB_TYPEC_DP_SID) {
		switch (ps->mode) {
		case TYPEC_DP_STATE_C:
		case TYPEC_DP_STATE_E:
			return flip ? PS8743_MODE_DP4_FLIP : PS8743_MODE_DP4_NORMAL;
		case TYPEC_DP_STATE_D:
			return flip ? PS8743_MODE_DP2_USB3_FLIP : PS8743_MODE_DP2_USB3_NORMAL;
		}
	}
	return flip ? PS8743_MODE_USB3_FLIP : PS8743_MODE_USB3_NORMAL;
}

static int ps8743_apply_locked(struct ps8743 *ps)
{
	u8 target = ps8743_calc_mode(ps);
	u8 rb = 0;
	int ret;

	if (read_only) {
		ps8743_read(ps, PS8743_REG_MODE, &ps->cur_reg_mode);
		return 0;
	}

	ret = ps8743_program_eq(ps);
	if (ret)
		return ret;

	ret = ps8743_write(ps, PS8743_REG_MODE, target);
	if (ret)
		return ret;

	ret = ps8743_read(ps, PS8743_REG_MODE, &rb);
	if (!ret)
		ps->cur_reg_mode = rb;

	dev_dbg(ps->dev, "mode set 0x%02x (readback 0x%02x, orient=%d)\n",
		target, rb, ps->orientation);
	return 0;
}

static int ps8743_sw_set(struct typec_switch_dev *sw,
			 enum typec_orientation orientation)
{
	struct ps8743 *ps = typec_switch_get_drvdata(sw);
	int ret;

	mutex_lock(&ps->lock);
	ps->orientation = orientation;
	ret = ps8743_apply_locked(ps);
	mutex_unlock(&ps->lock);
	return ret;
}

static int ps8743_mux_set(struct typec_mux_dev *mux,
			  struct typec_mux_state *state)
{
	struct ps8743 *ps = typec_mux_get_drvdata(mux);
	int ret;

	mutex_lock(&ps->lock);
	ps->mode = state->mode;
	ps->svid = state->alt ? state->alt->svid : 0;
	ret = ps8743_apply_locked(ps);
	mutex_unlock(&ps->lock);
	return ret;
}

static ssize_t status_reg_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	struct ps8743 *ps = dev_get_drvdata(dev);
	u8 mode = 0, status = 0;
	int ret;

	mutex_lock(&ps->lock);
	ret = ps8743_read(ps, PS8743_REG_MODE, &mode);
	if (!ret)
		ret = ps8743_read(ps, PS8743_REG_STATUS, &status);
	mutex_unlock(&ps->lock);
	if (ret)
		return ret;

	return sysfs_emit(buf, "mode=0x%02x status=0x%02x rev=%02x.%02x\n",
			  mode, status, ps->rev1, ps->rev2);
}
static DEVICE_ATTR_RO(status_reg);

static struct attribute *ps8743_attrs[] = {
	&dev_attr_status_reg.attr,
	NULL,
};
ATTRIBUTE_GROUPS(ps8743);

static int ps8743_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct typec_switch_desc sw_desc = {};
	struct typec_mux_desc mux_desc = {};
	struct ps8743 *ps;
	u8 id1 = 0, id2 = 0;
	int ret;

	if (!i2c_check_functionality(client->adapter, I2C_FUNC_SMBUS_BYTE_DATA))
		return -EOPNOTSUPP;

	ps = devm_kzalloc(dev, sizeof(*ps), GFP_KERNEL);
	if (!ps)
		return -ENOMEM;

	ps->client = client;
	ps->dev = dev;
	ps->orientation = TYPEC_ORIENTATION_NONE;
	ps->mode = TYPEC_STATE_USB;
	mutex_init(&ps->lock);
	i2c_set_clientdata(client, ps);

	/*
	 * On Galaxy Book Go, TLMM GPIO 67 powers/enables the PS8743B.
	 * When booted with the right USB-C port empty, UEFI leaves GPIO 67 low
	 * and the chip does not ACK on I2C until enabled + ~250 ms settle.
	 */
	ps->enable_gpio = devm_gpiod_get_optional(dev, "enable", GPIOD_OUT_HIGH);
	if (IS_ERR(ps->enable_gpio))
		return dev_err_probe(dev, PTR_ERR(ps->enable_gpio),
				     "failed to acquire enable-gpios\n");
	if (ps->enable_gpio)
		msleep(250);

	ret = ps8743_read(ps, PS8743_REG_CHIP_ID1, &id1);
	if (!ret)
		ret = ps8743_read(ps, PS8743_REG_CHIP_ID2, &id2);
	if (ret)
		return dev_err_probe(dev, ret, "PS8743B did not respond at 0x%02x\n",
				     client->addr);

	if (id1 != PS8743_CHIP_ID1_VAL || id2 != PS8743_CHIP_ID2_VAL)
		return dev_err_probe(dev, -ENODEV,
				     "unexpected chip ID 0x%02x/0x%02x (expected 0x87/0x41)\n",
				     id1, id2);

	ps8743_read(ps, PS8743_REG_REV1, &ps->rev1);
	ps8743_read(ps, PS8743_REG_REV2, &ps->rev2);

	mutex_lock(&ps->lock);
	ret = ps8743_apply_locked(ps);
	mutex_unlock(&ps->lock);
	if (ret)
		return dev_err_probe(dev, ret, "failed to initialize PS8743B mode\n");

	sw_desc.drvdata = ps;
	sw_desc.fwnode = dev_fwnode(dev);
	sw_desc.set = ps8743_sw_set;
	ps->sw = typec_switch_register(dev, &sw_desc);
	if (IS_ERR(ps->sw))
		return dev_err_probe(dev, PTR_ERR(ps->sw),
				     "failed to register typec switch\n");

	mux_desc.drvdata = ps;
	mux_desc.fwnode = dev_fwnode(dev);
	mux_desc.set = ps8743_mux_set;
	ps->mux = typec_mux_register(dev, &mux_desc);
	if (IS_ERR(ps->mux)) {
		typec_switch_unregister(ps->sw);
		return dev_err_probe(dev, PTR_ERR(ps->mux),
				     "failed to register typec mux\n");
	}

	dev_info(dev, "Parade PS8743B rev %02x.%02x ready (mode=0x%02x, ro=%d)\n",
		 ps->rev1, ps->rev2, ps->cur_reg_mode, read_only);
	return 0;
}

static void ps8743_remove(struct i2c_client *client)
{
	struct ps8743 *ps = i2c_get_clientdata(client);

	typec_mux_unregister(ps->mux);
	typec_switch_unregister(ps->sw);
}

static int ps8743_resume(struct device *dev)
{
	struct ps8743 *ps = dev_get_drvdata(dev);
	int ret;

	if (ps->enable_gpio) {
		gpiod_set_value_cansleep(ps->enable_gpio, 1);
		msleep(250);
	}
	mutex_lock(&ps->lock);
	ret = ps8743_apply_locked(ps);
	mutex_unlock(&ps->lock);
	return ret;
}

static DEFINE_SIMPLE_DEV_PM_OPS(ps8743_pm_ops, NULL, ps8743_resume);

static const struct i2c_device_id ps8743_id[] = {
	{ "ps8743b" },
	{ }
};
MODULE_DEVICE_TABLE(i2c, ps8743_id);

static const struct of_device_id ps8743_of_match[] = {
	{ .compatible = "parade,ps8743b" },
	{ }
};
MODULE_DEVICE_TABLE(of, ps8743_of_match);

static struct i2c_driver ps8743_driver = {
	.driver = {
		.name = "ps8743b-mux",
		.of_match_table = ps8743_of_match,
		.dev_groups = ps8743_groups,
		.pm = pm_sleep_ptr(&ps8743_pm_ops),
	},
	.probe = ps8743_probe,
	.remove = ps8743_remove,
	.id_table = ps8743_id,
};
module_i2c_driver(ps8743_driver);

MODULE_DESCRIPTION("Parade PS8743B USB Type-C Redriver Switch / Mux driver");
MODULE_LICENSE("GPL");

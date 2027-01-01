// SPDX-License-Identifier: GPL-2.0-only
/*
 * TI BQ25710 SMBus narrow-VDC buck-boost charger — host-controlled charging
 *
 * Written for the Samsung Galaxy Book Go (SC7180). On that machine nothing but
 * the Windows "EmuEC" driver programs the charger, and the BQ25710 watchdog
 * (ChargeOption0[14:13], 175 s) resets ChargeCurrent() to 0 when the host stops
 * writing it — so under Linux charging stops about three minutes after boot.
 *
 * This driver:
 *  - registers a "mains" power supply (adapter present, charge state, input
 *    voltage/current from the charger ADC, programmed charge current/voltage);
 *  - every @interval seconds relays the smart battery's requested charge
 *    voltage/current (SBS ChargingVoltage/ChargingCurrent, read through the
 *    battery's own power_supply — sbs-battery) to the charger, clamped to
 *    conservative limits, which also feeds the watchdog;
 *  - writes ChargeCurrent() = 0 whenever any condition is not met, and on
 *    unbind/shutdown. If this driver stops running, the charger's watchdog
 *    stops charging within 175 s (fail-safe).
 *
 * Limits (module parameters can only lower them):
 *  - charge current  <= 2048 mA (cap_ma)
 *  - charge voltage  <= 8760 mV (2-cell, gauge design 7720 mV)
 *  - battery temp    0..45 °C
 *  - gauge voltage request 8000..8900 mV, current request 1..65534 mA
 *  - battery reports FULL -> stop; optional capacity limit (charge_limit %)
 *
 * Register map (SLUSD20, SMBus command codes, 16-bit little endian):
 *  0x12 ChargeOption0   0x14 ChargeCurrent (b12:6, 64 mA)
 *  0x15 MaxChargeVoltage (b14:3, 8 mV)    0x20 ChargerStatus
 *  0x22 IIN_DPM (b14:8, 50 mA)            0x23 ADCVBUS/PSYS (VBUS b15:8, 64 mV + 3200 mV)
 *  0x24 ADCIBAT (ICHG b14:8 64 mA, IDCHG b6:0 256 mA)
 *  0x25 ADCIINCMPIN (IIN b15:8, 50 mA)    0x26 ADCVSYSVBAT (b15:8 / b7:0, 64 mV + 2880 mV)
 *  0x35 ADCOption       0xFE ManufacturerID (0x0040)   0xFF DeviceID (0x0089)
 */

#include <linux/delay.h>
#include <linux/i2c.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/property.h>
#include <linux/power_supply.h>
#include <linux/workqueue.h>

#define BQ25710_CHARGE_OPTION0		0x12
#define BQ25710_CHARGE_CURRENT		0x14
#define BQ25710_MAX_CHARGE_VOLTAGE	0x15
#define BQ25710_CHARGER_STATUS		0x20
#define BQ25710_IIN_DPM			0x22
#define BQ25710_ADC_VBUS_PSYS		0x23
#define BQ25710_ADC_IBAT		0x24
#define BQ25710_ADC_IIN_CMPIN		0x25
#define BQ25710_ADC_VSYS_VBAT		0x26
#define BQ25710_ADC_OPTION		0x35
#define BQ25710_MANUFACTURER_ID		0xfe
#define BQ25710_DEVICE_ID		0xff

#define BQ25710_MFR_TI			0x0040
#define BQ25710_DEV_BQ25710		0x0089

#define CHGOPT0_WDTMR_MASK		GENMASK(14, 13)
#define CHGOPT0_WDTMR_175S		(3 << 13)

#define STATUS_AC_STAT			BIT(15)
#define STATUS_IN_FCHRG			BIT(10)
#define STATUS_IN_PCHRG			BIT(9)
#define STATUS_FAULT_ACOV		BIT(7)
#define STATUS_FAULT_BATOC		BIT(6)
#define STATUS_FAULT_ACOC		BIT(5)
#define STATUS_FAULT_SYSOVP		BIT(4)

/* one-shot conversion, full-scale, all channels */
#define ADC_ONESHOT_ALL			0x60ff
#define ADC_START			BIT(14)

#define HARD_CAP_MA			2048
#define HARD_VMAX_MV			8760
#define REQ_VMIN_MV			8000
#define REQ_VMAX_MV			8900
#define TEMP_MIN_DC			0	/* 0.1 °C */
#define TEMP_MAX_DC			450

static unsigned int cap_ma = HARD_CAP_MA;
module_param(cap_ma, uint, 0644);
MODULE_PARM_DESC(cap_ma, "Charge current cap in mA (max 2048)");

static unsigned int interval = 30;
module_param(interval, uint, 0644);
MODULE_PARM_DESC(interval, "Seconds between charger updates (5..120, watchdog is 175)");

static unsigned int charge_limit = 100;
module_param(charge_limit, uint, 0644);
MODULE_PARM_DESC(charge_limit, "Stop charging at this capacity %, resume 5% below (50..100)");

static bool enable = true;
module_param(enable, bool, 0644);
MODULE_PARM_DESC(enable, "Allow charging (0 = always write ChargeCurrent 0)");

static char *battery = "sbs-4-000b";
module_param(battery, charp, 0444);
MODULE_PARM_DESC(battery, "Battery power_supply name if no ti,battery phandle in DT");

struct bq25710 {
	struct i2c_client *client;
	struct device *dev;
	struct power_supply *psy;
	struct power_supply *bat;
	struct delayed_work work;
	struct mutex lock;		/* charger registers and cached state */

	/* cached state, updated by the work */
	u16 status;
	u16 ichg_reg;
	u16 vchg_reg;
	u16 iin_dpm;
	u16 adc_vbus;
	u16 adc_iin;
	bool online;
	bool iin_dpm_valid;
	bool limit_hold;		/* stopped by charge_limit, waiting for hysteresis */
	char reason[64];		/* last decision, for logging changes only */
};

static int bq_read(struct bq25710 *bq, u8 reg, u16 *val)
{
	int ret = i2c_smbus_read_word_data(bq->client, reg);

	if (ret < 0)
		return ret;
	*val = ret;
	return 0;
}

static int bq_write(struct bq25710 *bq, u8 reg, u16 val)
{
	return i2c_smbus_write_word_data(bq->client, reg, val);
}

static int bq_stop(struct bq25710 *bq)
{
	return bq_write(bq, BQ25710_CHARGE_CURRENT, 0);
}

/* Find the battery: DT phandle "ti,battery", else module parameter name. */
static struct power_supply *bq_get_battery(struct bq25710 *bq)
{
	struct power_supply *bat = NULL;

	if (bq->bat)
		return bq->bat;
	if (dev_fwnode(bq->dev) &&
	    fwnode_property_present(dev_fwnode(bq->dev), "ti,battery")) {
		/* 7.x: power_supply_get_by_phandle() -> power_supply_get_by_reference() */
		bat = power_supply_get_by_reference(dev_fwnode(bq->dev), "ti,battery");
		if (IS_ERR(bat))
			bat = NULL;
	}
	if (!bat && battery && *battery)
		bat = power_supply_get_by_name(battery);
	bq->bat = bat;
	return bat;
}

static int bat_prop(struct power_supply *bat, enum power_supply_property psp, int *out)
{
	union power_supply_propval v;
	int ret = power_supply_get_property(bat, psp, &v);

	if (!ret)
		*out = v.intval;
	return ret;
}

static void bq_adc_sample(struct bq25710 *bq)
{
	u16 opt;
	int i;

	if (bq_write(bq, BQ25710_ADC_OPTION, ADC_ONESHOT_ALL))
		return;
	for (i = 0; i < 10; i++) {
		msleep(30);
		if (!bq_read(bq, BQ25710_ADC_OPTION, &opt) && !(opt & ADC_START))
			break;
	}
	bq_read(bq, BQ25710_ADC_VBUS_PSYS, &bq->adc_vbus);
	bq_read(bq, BQ25710_ADC_IIN_CMPIN, &bq->adc_iin);
}

/*
 * Decide the charge setpoint. Returns 0 and fills mv/ma to charge, or a
 * positive "stop" with reason set. Called with bq->lock held.
 */
static int bq_decide(struct bq25710 *bq, unsigned int *mv, unsigned int *ma)
{
	struct power_supply *bat = bq_get_battery(bq);
	int temp, ireq, vreq, st, cap;
	unsigned int lim = clamp(charge_limit, 50U, 100U);
	unsigned int capma = min(cap_ma, (unsigned int)HARD_CAP_MA);

#define STOP(fmt, ...) do { snprintf(bq->reason, sizeof(bq->reason), fmt, ##__VA_ARGS__); return 1; } while (0)

	if (!enable)
		STOP("disabled");
	if (!bq->online)
		STOP("no adapter");
	if (!bat)
		STOP("battery '%s' not found", battery);
	if (bat_prop(bat, POWER_SUPPLY_PROP_TEMP, &temp) ||
	    bat_prop(bat, POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT_MAX, &ireq) ||
	    bat_prop(bat, POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE_MAX, &vreq) ||
	    bat_prop(bat, POWER_SUPPLY_PROP_STATUS, &st))
		STOP("battery read failed");
	if (temp < TEMP_MIN_DC || temp > TEMP_MAX_DC)
		STOP("battery temperature %d.%d C", temp / 10, abs(temp % 10));
	if (st == POWER_SUPPLY_STATUS_FULL)
		STOP("battery full");
	ireq /= 1000;	/* µA -> mA */
	vreq /= 1000;	/* µV -> mV */
	if (ireq <= 0 || ireq >= 65535)
		STOP("battery requests no current");
	if (vreq < REQ_VMIN_MV || vreq > REQ_VMAX_MV)
		STOP("battery voltage request %d mV out of range", vreq);
	if (lim < 100 && !bat_prop(bat, POWER_SUPPLY_PROP_CAPACITY, &cap)) {
		if (cap >= lim)
			bq->limit_hold = true;
		else if (cap < lim - 5)
			bq->limit_hold = false;
		if (bq->limit_hold)
			STOP("charge limit %u%% (at %d%%)", lim, cap);
	}

	*mv = min_t(unsigned int, vreq, HARD_VMAX_MV) / 8 * 8;
	*ma = min_t(unsigned int, ireq, capma) / 64 * 64;
	if (!*ma)
		STOP("current below 64 mA");
	snprintf(bq->reason, sizeof(bq->reason), "charge %u mV %u mA", *mv, *ma);
	return 0;
#undef STOP
}

static void bq_work(struct work_struct *w)
{
	struct bq25710 *bq = container_of(to_delayed_work(w), struct bq25710, work);
	unsigned int mv = 0, ma = 0;
	char before[sizeof(bq->reason)];
	bool was_online;
	int ret;

	mutex_lock(&bq->lock);
	was_online = bq->online;
	strscpy(before, bq->reason, sizeof(before));

	if (bq_read(bq, BQ25710_CHARGER_STATUS, &bq->status)) {
		/* can't see the charger: stop and retry */
		bq->iin_dpm_valid = false; /* this cycle skips IIN_DPM */
		bq_stop(bq);
		snprintf(bq->reason, sizeof(bq->reason), "charger read failed");
		goto out;
	}
	bq->online = !!(bq->status & STATUS_AC_STAT);

	if (bq_decide(bq, &mv, &ma) == 0) {
		/* voltage first, then current; both writes feed the watchdog */
		ret = bq_write(bq, BQ25710_MAX_CHARGE_VOLTAGE, mv);
		if (!ret)
			ret = bq_write(bq, BQ25710_CHARGE_CURRENT, ma);
		if (ret) {
			bq_stop(bq);
			snprintf(bq->reason, sizeof(bq->reason), "charger write failed (%d)", ret);
		}
	} else {
		bq_stop(bq);
	}

	bq_read(bq, BQ25710_CHARGE_CURRENT, &bq->ichg_reg);
	bq_read(bq, BQ25710_MAX_CHARGE_VOLTAGE, &bq->vchg_reg);
	bq->iin_dpm_valid = !bq_read(bq, BQ25710_IIN_DPM, &bq->iin_dpm);
	/* ADC 변환(~0.1 s) 뒤에 상태를 읽어야 방금 쓴 설정으로 들어간 충전 상태가 보임 */
	bq_adc_sample(bq);
	bq_read(bq, BQ25710_CHARGER_STATUS, &bq->status);
out:
	if (strcmp(before, bq->reason))
		dev_info(bq->dev, "%s\n", bq->reason);
	mutex_unlock(&bq->lock);

	if (was_online != bq->online || strcmp(before, bq->reason))
		power_supply_changed(bq->psy);

	schedule_delayed_work(&bq->work, clamp(interval, 5U, 120U) * HZ);
}

static enum power_supply_property bq_props[] = {
	POWER_SUPPLY_PROP_ONLINE,
	POWER_SUPPLY_PROP_STATUS,
	POWER_SUPPLY_PROP_CHARGE_TYPE,
	POWER_SUPPLY_PROP_HEALTH,
	POWER_SUPPLY_PROP_VOLTAGE_NOW,
	POWER_SUPPLY_PROP_CURRENT_NOW,
	POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT,
	POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT,
	POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT_MAX,
	POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE,
	POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE_MAX,
	POWER_SUPPLY_PROP_MANUFACTURER,
	POWER_SUPPLY_PROP_MODEL_NAME,
};

static int bq_get_property(struct power_supply *psy, enum power_supply_property psp,
			   union power_supply_propval *val)
{
	struct bq25710 *bq = power_supply_get_drvdata(psy);
	int ret = 0;

	mutex_lock(&bq->lock);
	switch (psp) {
	case POWER_SUPPLY_PROP_ONLINE:
		val->intval = bq->online;
		break;
	case POWER_SUPPLY_PROP_STATUS:
		if (!bq->online)
			val->intval = POWER_SUPPLY_STATUS_DISCHARGING;
		else if (bq->status & (STATUS_IN_FCHRG | STATUS_IN_PCHRG))
			val->intval = POWER_SUPPLY_STATUS_CHARGING;
		else
			val->intval = POWER_SUPPLY_STATUS_NOT_CHARGING;
		break;
	case POWER_SUPPLY_PROP_CHARGE_TYPE:
		if (bq->status & STATUS_IN_FCHRG)
			val->intval = POWER_SUPPLY_CHARGE_TYPE_FAST;
		else if (bq->status & STATUS_IN_PCHRG)
			val->intval = POWER_SUPPLY_CHARGE_TYPE_TRICKLE;
		else
			val->intval = POWER_SUPPLY_CHARGE_TYPE_NONE;
		break;
	case POWER_SUPPLY_PROP_HEALTH:
		if (bq->status & (STATUS_FAULT_ACOV | STATUS_FAULT_SYSOVP))
			val->intval = POWER_SUPPLY_HEALTH_OVERVOLTAGE;
		else if (bq->status & (STATUS_FAULT_ACOC | STATUS_FAULT_BATOC))
			val->intval = POWER_SUPPLY_HEALTH_OVERCURRENT;
		else
			val->intval = POWER_SUPPLY_HEALTH_GOOD;
		break;
	case POWER_SUPPLY_PROP_VOLTAGE_NOW:	/* adapter VBUS, µV */
		val->intval = bq->online ? ((bq->adc_vbus >> 8) * 64 + 3200) * 1000 : 0;
		break;
	case POWER_SUPPLY_PROP_CURRENT_NOW:	/* adapter input current, µA */
		val->intval = (bq->adc_iin >> 8) * 50 * 1000;
		break;
	case POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT:	/* limit in effect, µA (SLUSD20B: code 0 = 50 mA) */
		if (!bq->iin_dpm_valid) {
			ret = -ENODATA;
			break;
		}
		val->intval = max_t(unsigned int, (bq->iin_dpm >> 8) & 0x7f, 1U) * 50 * 1000;
		break;
	case POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT:
		val->intval = (bq->ichg_reg & 0x1fc0) * 1000;
		break;
	case POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT_MAX:
		val->intval = min(cap_ma, (unsigned int)HARD_CAP_MA) * 1000;
		break;
	case POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE:
		val->intval = (bq->vchg_reg & 0x7ff8) * 1000;
		break;
	case POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE_MAX:
		val->intval = HARD_VMAX_MV * 1000;
		break;
	case POWER_SUPPLY_PROP_MANUFACTURER:
		val->strval = "Texas Instruments";
		break;
	case POWER_SUPPLY_PROP_MODEL_NAME:
		val->strval = "BQ25710";
		break;
	default:
		ret = -EINVAL;
	}
	mutex_unlock(&bq->lock);
	return ret;
}

static const struct power_supply_desc bq_desc = {
	.name		= "bq25710-charger",
	.type		= POWER_SUPPLY_TYPE_MAINS,
	.properties	= bq_props,
	.num_properties	= ARRAY_SIZE(bq_props),
	.get_property	= bq_get_property,
};

/*
 * Make sure the 175 s watchdog is on: it is our fail-safe if this driver
 * stops running. Other drivers (e.g. mainline bq257xx) turn it off, and
 * the setting survives reboots while the charger stays powered.
 */
static int bq_enable_watchdog(struct bq25710 *bq)
{
	struct device *dev = bq->dev;
	u16 opt0;
	int ret;

	ret = bq_read(bq, BQ25710_CHARGE_OPTION0, &opt0);
	if (ret)
		return dev_err_probe(dev, ret, "cannot read watchdog setting\n");
	if ((opt0 & CHGOPT0_WDTMR_MASK) == CHGOPT0_WDTMR_175S)
		return 0;

	dev_info(dev, "watchdog was 0x%x, setting 175 s\n",
		 (unsigned int)((opt0 & CHGOPT0_WDTMR_MASK) >> 13));
	ret = bq_write(bq, BQ25710_CHARGE_OPTION0,
		       (opt0 & ~CHGOPT0_WDTMR_MASK) | CHGOPT0_WDTMR_175S);
	if (ret)
		return dev_err_probe(dev, ret, "cannot set watchdog to 175 s\n");
	ret = bq_read(bq, BQ25710_CHARGE_OPTION0, &opt0);
	if (ret)
		return dev_err_probe(dev, ret, "cannot verify watchdog setting\n");
	if ((opt0 & CHGOPT0_WDTMR_MASK) != CHGOPT0_WDTMR_175S)
		return dev_err_probe(dev, -EIO, "watchdog not set to 175 s\n");
	return 0;
}

static int bq_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct power_supply_config cfg = {};
	struct bq25710 *bq;
	u16 mfr, devid;
	int ret;

	if (!i2c_check_functionality(client->adapter, I2C_FUNC_SMBUS_WORD_DATA))
		return -EOPNOTSUPP;

	bq = devm_kzalloc(dev, sizeof(*bq), GFP_KERNEL);
	if (!bq)
		return -ENOMEM;
	bq->client = client;
	bq->dev = dev;
	mutex_init(&bq->lock);
	INIT_DELAYED_WORK(&bq->work, bq_work);
	i2c_set_clientdata(client, bq);

	ret = bq_read(bq, BQ25710_MANUFACTURER_ID, &mfr);
	if (!ret)
		ret = bq_read(bq, BQ25710_DEVICE_ID, &devid);
	if (ret)
		return dev_err_probe(dev, ret, "cannot read chip ID\n");
	if (mfr != BQ25710_MFR_TI || devid != BQ25710_DEV_BQ25710)
		return dev_err_probe(dev, -ENODEV,
				     "not a BQ25710 (mfr 0x%04x dev 0x%04x), not touching it\n",
				     mfr, devid);

	ret = bq_enable_watchdog(bq);
	if (ret) {
		/*
		 * A charge current programmed earlier would keep running with
		 * neither this driver nor the watchdog to end it.
		 */
		if (bq_stop(bq))
			dev_err(dev, "cannot stop charging, unplug the adapter\n");
		return ret;
	}

	cfg.drv_data = bq;
	cfg.fwnode = dev_fwnode(dev);
	bq->psy = devm_power_supply_register(dev, &bq_desc, &cfg);
	if (IS_ERR(bq->psy))
		return dev_err_probe(dev, PTR_ERR(bq->psy), "power supply register\n");

	dev_info(dev, "BQ25710, cap %u mA / %u mV, every %u s\n",
		 min(cap_ma, (unsigned int)HARD_CAP_MA), HARD_VMAX_MV, clamp(interval, 5U, 120U));
	schedule_delayed_work(&bq->work, 0);
	return 0;
}

static void bq_teardown(struct bq25710 *bq)
{
	cancel_delayed_work_sync(&bq->work);
	mutex_lock(&bq->lock);
	bq_stop(bq);
	if (bq->bat) {
		power_supply_put(bq->bat);
		bq->bat = NULL;
	}
	mutex_unlock(&bq->lock);
}

static void bq_remove(struct i2c_client *client)
{
	struct bq25710 *bq = i2c_get_clientdata(client);

	bq_teardown(bq);
	dev_info(bq->dev, "removed, charge current 0\n");
}

static void bq_shutdown(struct i2c_client *client)
{
	bq_teardown(i2c_get_clientdata(client));
}

static const struct i2c_device_id bq_id[] = {
	{ "bq25710" },
	{ }
};
MODULE_DEVICE_TABLE(i2c, bq_id);

static const struct of_device_id bq_of_match[] = {
	{ .compatible = "ti,bq25710" },
	{ }
};
MODULE_DEVICE_TABLE(of, bq_of_match);

static struct i2c_driver bq_driver = {
	.driver = {
		.name = "bq25710-charger",
		.of_match_table = bq_of_match,
	},
	.probe = bq_probe,
	.remove = bq_remove,
	.shutdown = bq_shutdown,
	.id_table = bq_id,
};
module_i2c_driver(bq_driver);

MODULE_DESCRIPTION("TI BQ25710 charger: host-controlled charging relay for smart batteries");
MODULE_LICENSE("GPL");

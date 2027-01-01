/* BQ25710 probe: 워치독을 보장하지 못하면 등록·예약 없이 충전을 멈추는지 본다. */
#include "kstub.h"

enum power_supply_property {
	POWER_SUPPLY_PROP_ONLINE, POWER_SUPPLY_PROP_STATUS, POWER_SUPPLY_PROP_CHARGE_TYPE,
	POWER_SUPPLY_PROP_HEALTH, POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_CURRENT_NOW,
	POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT, POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT,
	POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT_MAX, POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE,
	POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE_MAX, POWER_SUPPLY_PROP_MANUFACTURER,
	POWER_SUPPLY_PROP_MODEL_NAME, POWER_SUPPLY_PROP_TEMP, POWER_SUPPLY_PROP_CAPACITY,
};
enum { POWER_SUPPLY_STATUS_CHARGING, POWER_SUPPLY_STATUS_DISCHARGING, POWER_SUPPLY_STATUS_NOT_CHARGING, POWER_SUPPLY_STATUS_FULL };
enum { POWER_SUPPLY_CHARGE_TYPE_NONE, POWER_SUPPLY_CHARGE_TYPE_TRICKLE, POWER_SUPPLY_CHARGE_TYPE_FAST };
enum { POWER_SUPPLY_HEALTH_GOOD, POWER_SUPPLY_HEALTH_OVERVOLTAGE, POWER_SUPPLY_HEALTH_OVERCURRENT };
enum { POWER_SUPPLY_TYPE_MAINS };
union power_supply_propval { int intval; const char *strval; };
struct power_supply { void *drvdata; };
struct power_supply_config { void *drv_data; struct fwnode_handle *fwnode; };
struct power_supply_desc {
	const char *name;
	int type;
	const enum power_supply_property *properties;
	size_t num_properties;
	int (*get_property)(struct power_supply *, enum power_supply_property, union power_supply_propval *);
};
static struct power_supply charger, sbs;
static const struct power_supply_desc *charger_desc;
static int registered;
static struct power_supply *devm_power_supply_register(struct device *d, const struct power_supply_desc *desc,
						       const struct power_supply_config *cfg)
{
	(void)d;
	charger_desc = desc;
	charger.drvdata = cfg->drv_data;
	registered++;
	return &charger;
}
#define power_supply_get_drvdata(p) ((p)->drvdata)
#define power_supply_changed(p) assert((p) == &charger)
#define power_supply_put(p) assert((p) == &sbs)
#define power_supply_get_by_name(n) ((void)(n), &sbs)
#define power_supply_get_by_reference(f, n) ((void)(f), &sbs)
#define fwnode_property_present(f, n) ((void)(f), true)
static int power_supply_get_property(struct power_supply *p, enum power_supply_property psp, union power_supply_propval *v)
{
	assert(p == &sbs);
	switch (psp) {
	case POWER_SUPPLY_PROP_TEMP: v->intval = 250; return 0;
	case POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT_MAX: v->intval = 2000000; return 0;
	case POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE_MAX: v->intval = 8700000; return 0;
	case POWER_SUPPLY_PROP_STATUS: v->intval = POWER_SUPPLY_STATUS_CHARGING; return 0;
	default: return -EINVAL;
	}
}

static u16 regs[256];
static int fail_status;
static int opt0_reads, writes, stop_writes, charge_writes, fail_opt0_read, fail_opt0_write, stuck, fail_stop, fail_iin_dpm;
static int i2c_smbus_read_word_data(struct i2c_client *c, u8 reg)
{
	(void)c;
	if (reg == 0x12 && ++opt0_reads == fail_opt0_read)
		return -EREMOTEIO;
	if (reg == 0x22 && fail_iin_dpm)
		return -EREMOTEIO;
	if (reg == 0x20 && fail_status)
		return -EREMOTEIO;
	return regs[reg];
}
static int i2c_smbus_write_word_data(struct i2c_client *c, u8 reg, u16 val)
{
	(void)c;
	writes++;
	if (reg == 0x14) {
		if (val == 0)
			stop_writes++;
		else
			charge_writes++;
	}
	if ((reg == 0x12 && fail_opt0_write) || (reg == 0x14 && fail_stop))
		return -ETIMEDOUT;
	if (reg == 0x35)
		val &= ~BIT(14);	/* 변환이 바로 끝남 */
	if (!(reg == 0x12 && stuck))
		regs[reg] = val;
	return 0;
}

#include DRIVER

int main(int argc, char **argv)
{
	static struct i2c_client client;
	const char *t = argc > 1 ? argv[1] : "";
	int want = 0, ret;

	regs[0xfe] = 0x0040;
	regs[0xff] = 0x0089;
	regs[0x12] = 0x820e;		/* 워치독 꺼짐, 나머지 비트는 보존돼야 함 */
	regs[0x14] = 1024;		/* 이전에 설정된 충전 전류 */
	regs[0x20] = BIT(15);
	if (!strcmp(t, "already")) regs[0x12] = 0xe20e;
	else if (!strcmp(t, "set")) ;
	else if (!strcmp(t, "read")) fail_opt0_read = 1, want = -EREMOTEIO;
	else if (!strcmp(t, "write")) fail_opt0_write = 1, want = -ETIMEDOUT;
	else if (!strcmp(t, "verify")) fail_opt0_read = 2, want = -EREMOTEIO;
	else if (!strcmp(t, "stuck")) stuck = 1, want = -EIO;
	else if (!strcmp(t, "stop-fails")) fail_opt0_write = fail_stop = 1, want = -ETIMEDOUT;
	else if (!strcmp(t, "other-chip")) regs[0xff] = 0, want = -ENODEV;
	else if (!strcmp(t, "iin-dpm")) regs[0x12] = 0xe20e;
	else return 2;

	ret = the_driver->probe(&client);
	assert(ret == want);
	if (ret) {
		assert(!registered && !schedules);
		if (!strcmp(t, "other-chip")) {
			assert(!writes);
		} else {
			assert(stop_writes == 1);
			assert(regs[0x14] == (fail_stop ? 1024 : 0));
		}
		return 0;
	}
	assert(registered == 1 && schedules == 1 && regs[0x12] == 0xe20e);
	if (!strcmp(t, "iin-dpm")) {
		struct bq25710 *bq = i2c_get_clientdata(&client);
		union power_supply_propval v = { .intval = -1 };
		const struct { u16 reg; int want_ua; } cases[] = {
			{ 0x0000,   50000 },	/* SLUSD20B: code 0 reads back as 50 mA */
			{ 0x0100,   50000 },
			{ 0x0a00,  500000 },
			{ 0x8aff,  500000 },	/* reserved bits do not change the code */
			{ 0x4100, 3250000 },
			{ 0x7f00, 6350000 },
		};
		size_t i;

		assert(charger_desc->get_property(&charger, POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT, &v) == -ENODATA);
		for (i = 0; i < ARRAY_SIZE(cases); i++) {
			regs[0x22] = cases[i].reg;
			bq_work(&bq->work.work);
			v.intval = -1;
			assert(charger_desc->get_property(&charger, POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT, &v) == 0);
			assert(v.intval == cases[i].want_ua);
		}
		fail_iin_dpm = 1;
		bq_work(&bq->work.work);
		assert(charger_desc->get_property(&charger, POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT, &v) == -ENODATA);
		fail_iin_dpm = 0;
		regs[0x22] = 0x0900;
		bq_work(&bq->work.work);
		assert(charger_desc->get_property(&charger, POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT, &v) == 0);
		assert(v.intval == 450000);
		fail_status = 1;	/* work exits before reading IIN_DPM */
		bq_work(&bq->work.work);
		assert(charger_desc->get_property(&charger, POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT, &v) == -ENODATA);
		fail_status = 0;
		regs[0x22] = 0;
		bq_work(&bq->work.work);
		assert(charger_desc->get_property(&charger, POWER_SUPPLY_PROP_INPUT_CURRENT_LIMIT, &v) == 0);
		assert(v.intval == 50000);
		the_driver->remove(&client);
		assert(regs[0x14] == 0 && !work_pending);
		return 0;
	}
	assert(writes == !strcmp(t, "set"));
	/* 정상 경로: 충전을 요청하고, 해제하면 0 으로 끝난다. */
	the_driver->remove(&client);
	assert(charge_writes == 1 && stop_writes == 1);
	assert(regs[0x15] == 8696 && regs[0x14] == 0 && !work_pending);
	return 0;
}

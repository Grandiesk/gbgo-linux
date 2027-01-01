/* PS8743B 먹스: 방향과 모드가 레지스터 값으로 옮겨지는지, 실패하면 정리되는지 본다.
 * 레지스터 값 자체가 이 칩에서 맞는지는 실기에서만 알 수 있다.
 * 모형 칩은 전원 GPIO 를 켜고 250 ms 가 지나야 응답한다. */
#include "kstub.h"

struct gpio_desc { int unused; };
enum { GPIOD_OUT_HIGH };
enum typec_orientation { TYPEC_ORIENTATION_NONE, TYPEC_ORIENTATION_NORMAL, TYPEC_ORIENTATION_REVERSE };
/* 값은 커널의 typec_altmode.h, typec_dp.h 와 같다. 모드와 DP 상태의 번호가 겹친다. */
enum { TYPEC_STATE_SAFE, TYPEC_STATE_USB, TYPEC_STATE_MODAL };
enum { TYPEC_MODE_USB2 = TYPEC_STATE_MODAL, TYPEC_MODE_USB3, TYPEC_MODE_USB4, TYPEC_MODE_AUDIO, TYPEC_MODE_DEBUG };
enum { TYPEC_DP_STATE_A = TYPEC_STATE_MODAL, TYPEC_DP_STATE_B, TYPEC_DP_STATE_C, TYPEC_DP_STATE_D, TYPEC_DP_STATE_E, TYPEC_DP_STATE_F };
#define USB_TYPEC_DP_SID 0xff01
struct typec_altmode { u16 svid; };
struct typec_mux_state { struct typec_altmode *alt; unsigned long mode; void *data; };
struct typec_switch_dev { bool live; void *drvdata; int (*set)(struct typec_switch_dev *, enum typec_orientation); };
struct typec_mux_dev { bool live; void *drvdata; int (*set)(struct typec_mux_dev *, struct typec_mux_state *); };
struct typec_switch_desc { void *drvdata; struct fwnode_handle *fwnode; int (*set)(struct typec_switch_dev *, enum typec_orientation); };
struct typec_mux_desc { void *drvdata; struct fwnode_handle *fwnode; int (*set)(struct typec_mux_dev *, struct typec_mux_state *); };
#define typec_switch_get_drvdata(s) ((s)->drvdata)
#define typec_mux_get_drvdata(m) ((m)->drvdata)

static struct typec_switch_dev sw;
static struct typec_mux_dev mux;
static bool fail_sw, fail_mux, fail_gpio;
static struct typec_switch_dev *typec_switch_register(struct device *d, const struct typec_switch_desc *desc)
{
	assert(desc->fwnode == &d->fwnode);
	if (fail_sw)
		return ERR_PTR(-ENOMEM);
	sw = (struct typec_switch_dev){ true, desc->drvdata, desc->set };
	/* 등록되는 순간부터 포트 드라이버가 부를 수 있다. */
	assert(!sw.set(&sw, TYPEC_ORIENTATION_NONE));
	return &sw;
}
static struct typec_mux_dev *typec_mux_register(struct device *d, const struct typec_mux_desc *desc)
{
	struct typec_mux_state usb = { .mode = TYPEC_STATE_USB };

	assert(desc->fwnode == &d->fwnode);
	if (fail_mux)
		return ERR_PTR(-ENOMEM);
	mux = (struct typec_mux_dev){ true, desc->drvdata, desc->set };
	assert(!mux.set(&mux, &usb));
	return &mux;
}
#define typec_switch_unregister(s) (assert((s)->live), (s)->live = false)
#define typec_mux_unregister(m) (assert((m)->live), (m)->live = false)

static struct gpio_desc gpio;
static bool powered;
static int settled;
#undef msleep
#define msleep(ms) ((void)(settled += powered ? (ms) : 0))
static struct gpio_desc *devm_gpiod_get_optional(struct device *d, const char *n, int flags)
{
	(void)d;
	assert(!strcmp(n, "enable") && flags == GPIOD_OUT_HIGH);
	if (fail_gpio)
		return ERR_PTR(-EPROBE_DEFER);
	powered = true;
	return &gpio;
}
static void gpiod_set_value_cansleep(struct gpio_desc *g, int v) { assert(g == &gpio); powered = v; }

static u8 regs[256];
static int writes, fail_write = -1;
static int i2c_smbus_read_byte_data(struct i2c_client *c, u8 reg)
{
	(void)c;
	return settled >= 250 ? regs[reg] : -ENXIO;
}
static int i2c_smbus_write_byte_data(struct i2c_client *c, u8 reg, u8 val)
{
	(void)c;
	writes++;
	if (settled < 250)
		return -ENXIO;
	if (reg == fail_write)
		return -ETIMEDOUT;
	regs[reg] = val;
	return 0;
}

#include DRIVER

static u8 set(enum typec_orientation o, struct typec_altmode *alt, unsigned long mode)
{
	struct typec_mux_state s = { .alt = alt, .mode = mode };

	assert(!sw.set(&sw, o));
	assert(!mux.set(&mux, &s));
	return regs[0];
}

static void test_modes(void)
{
	struct typec_altmode dp = { USB_TYPEC_DP_SID }, tbt = { 0x8087 };
	const enum typec_orientation n = TYPEC_ORIENTATION_NORMAL, r = TYPEC_ORIENTATION_REVERSE;
	const struct { struct typec_altmode *alt; unsigned long mode; u8 normal, flip; } t[] = {
		{ NULL, TYPEC_STATE_SAFE, 0xab, 0xab },
		{ NULL, TYPEC_STATE_USB, 0xba, 0xbe },
		{ &dp, TYPEC_STATE_SAFE, 0xab, 0xab },
		{ &dp, TYPEC_DP_STATE_C, 0xeb, 0xef },
		{ &dp, TYPEC_DP_STATE_D, 0xfb, 0xff },
		{ &dp, TYPEC_DP_STATE_E, 0xeb, 0xef },
		/* 번호는 DP 상태와 같지만 DP 가 아니다. */
		{ NULL, TYPEC_MODE_USB4, 0xba, 0xbe },
		{ NULL, TYPEC_MODE_AUDIO, 0xba, 0xbe },
		{ NULL, TYPEC_MODE_DEBUG, 0xba, 0xbe },
		{ &tbt, TYPEC_DP_STATE_C, 0xba, 0xbe },
	};
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(t); i++) {
		assert(set(n, t[i].alt, t[i].mode) == t[i].normal);
		assert(set(r, t[i].alt, t[i].mode) == t[i].flip);
		/* 방향만 바뀌어도 모드는 유지된다. */
		assert(!sw.set(&sw, n) && regs[0] == t[i].normal);
	}
	assert(regs[0x32] == 0xa0 && regs[0x35] == 0x40 && regs[0x3b] == 0x80 && regs[0x3e] == 0x40);
}

int main(int argc, char **argv)
{
	static struct i2c_client client = { .addr = 0x10 };
	const char *t = argc > 1 ? argv[1] : "";
	struct typec_mux_state usb = { .mode = TYPEC_STATE_USB };
	char buf[128];
	int want = 0;

	regs[0xf3] = 0x87;
	regs[0xf2] = 0x41;
	if (!strcmp(t, "read-only")) read_only = true, regs[0] = 0x55;
	else if (!strcmp(t, "unknown-orientation")) default_usb3 = false;
	else if (!strcmp(t, "gpio-error")) fail_gpio = true, want = -EPROBE_DEFER;
	else if (!strcmp(t, "no-answer")) settled = -1000, want = -ENXIO;
	else if (!strcmp(t, "other-chip")) regs[0xf2] = 0x42, want = -ENODEV;
	else if (!strcmp(t, "init-error")) fail_write = 0, want = -ETIMEDOUT;
	else if (!strcmp(t, "switch-error")) fail_sw = true, want = -ENOMEM;
	else if (!strcmp(t, "mux-error")) fail_mux = true, want = -ENOMEM;
	else if (strcmp(t, "modes") && strcmp(t, "set-error") && strcmp(t, "resume")) return 2;

	assert(the_driver->probe(&client) == want);
	if (want) {
		assert(!sw.live && !mux.live);
		if (!strcmp(t, "other-chip") || !strcmp(t, "no-answer") || !strcmp(t, "gpio-error"))
			assert(!writes);
		return 0;
	}
	assert(sw.live && mux.live);

	if (!strcmp(t, "modes")) {
		assert(regs[0] == 0xba);
		test_modes();
	} else if (!strcmp(t, "unknown-orientation")) {
		assert(regs[0] == 0xab);
		assert(set(TYPEC_ORIENTATION_REVERSE, NULL, TYPEC_STATE_USB) == 0xbe);
		assert(set(TYPEC_ORIENTATION_NONE, NULL, TYPEC_STATE_USB) == 0xab);
		default_usb3 = true;
		assert(set(TYPEC_ORIENTATION_NONE, NULL, TYPEC_STATE_USB) == 0xba);
	} else if (!strcmp(t, "read-only")) {
		assert(set(TYPEC_ORIENTATION_REVERSE, NULL, TYPEC_STATE_USB) == 0x55);
		assert(!the_driver->driver.pm->resume(&client.dev));
		dev_attr_status_reg.show(&client.dev, &dev_attr_status_reg, buf);
		assert(!writes && strstr(buf, "mode=0x55"));
	} else if (!strcmp(t, "set-error")) {
		fail_write = 0;
		assert(sw.set(&sw, TYPEC_ORIENTATION_REVERSE) == -ETIMEDOUT);
		assert(mux.set(&mux, &usb) == -ETIMEDOUT);
		fail_write = 0x3b;
		assert(mux.set(&mux, &usb) == -ETIMEDOUT && regs[0] == 0xba);
		/* 실패한 방향을 기억해 다음 호출에서 적용하고, 잠금은 풀려 있다. */
		fail_write = -1;
		assert(!mux.set(&mux, &usb) && regs[0] == 0xbe);
	} else {
		assert(set(TYPEC_ORIENTATION_REVERSE, NULL, TYPEC_STATE_USB) == 0xbe);
		/* 절전 중 전원이 꺼져 레지스터를 잃었다. */
		powered = false;
		settled = 0;
		regs[0] = regs[0x32] = 0;
		assert(!the_driver->driver.pm->resume(&client.dev));
		assert(regs[0] == 0xbe && regs[0x32] == 0xa0);
	}
	the_driver->remove(&client);
	assert(!sw.live && !mux.live);
	return 0;
}

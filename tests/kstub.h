/* 드라이버 C 소스를 사용자 공간에서 그대로 컴파일하기 위한 최소 커널 모형.
 * 잠금, 작업 예약, IRQ, Type-C 객체의 수명을 추적하고 어기면 abort 한다.
 * 실제 커널 API 와 맞는지는 커널 빌드(kernel/build-custom-kernel.sh)가 확인한다. */
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

typedef uint8_t u8;
typedef uint16_t u16;
#define BIT(n) (1U << (n))
#define GENMASK(h, l) ((~0U >> (31 - (h))) & (~0U << (l)))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define min_t(t, a, b) min((t)(a), (t)(b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define max_t(t, a, b) max((t)(a), (t)(b))
#define clamp(v, lo, hi) ((v) < (lo) ? (lo) : (v) > (hi) ? (hi) : (v))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define strscpy(d, s, n) snprintf(d, n, "%s", s)
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define HZ 100
#define msecs_to_jiffies(ms) (ms)
#define msleep(ms) ((void)(ms))
#define udelay(us) ((void)(us))
static unsigned long slept_us __attribute__((unused));
#define usleep_range(lo, hi) ((void)(hi), slept_us += (lo))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))

#define module_param(n, t, m)
#define MODULE_PARM_DESC(n, d)
#define MODULE_DEVICE_TABLE(b, t)
#define MODULE_DESCRIPTION(d)
#define MODULE_LICENSE(l)

struct fwnode_handle { int unused; };
struct device { void *drvdata; struct fwnode_handle fwnode; };
struct attribute { const char *name; };
struct attribute_group { struct attribute **attrs; };
struct device_attribute {
	struct attribute attr;
	ssize_t (*show)(struct device *, struct device_attribute *, char *);
};
#define DEVICE_ATTR_RO(n) struct device_attribute dev_attr_##n = { { #n }, n##_show }
#define ATTRIBUTE_GROUPS(n) \
	static const struct attribute_group n##_group = { n##_attrs }; \
	static const struct attribute_group *n##_groups[] = { &n##_group, NULL }
#define sysfs_emit sprintf
#define dev_get_drvdata(d) ((d)->drvdata)
#define dev_fwnode(d) (&(d)->fwnode)

static void klog(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
}
#define dev_info(d, ...) ((void)(d), klog(__VA_ARGS__))
#define dev_warn dev_info
#define dev_err dev_info
#define dev_dbg dev_info
#define dev_err_probe(d, e, ...) (dev_info(d, __VA_ARGS__), (e))

static void *devm_kzalloc(struct device *d, size_t n, int gfp)
{
	(void)d; (void)gfp;
	return calloc(1, n);
}

/* 잠금: 이미 잡힌 잠금을 다시 잡으면 실제로는 교착이다. */
struct mutex { bool held; };
#define mutex_init(m) ((m)->held = false)
static void mutex_lock(struct mutex *m) { assert(!m->held); m->held = true; }
static void mutex_unlock(struct mutex *m) { assert(m->held); m->held = false; }

/* 작업: 취소는 실행 중이던 작업이 끝나기를 기다리므로 한 번 실행한 뒤 지운다. */
struct work_struct { int unused; };
struct delayed_work { struct work_struct work; void (*fn)(struct work_struct *); bool pending; };
#define to_delayed_work(w) container_of(w, struct delayed_work, work)
#define INIT_DELAYED_WORK(w, f) ((w)->fn = (f))
static int schedules;
static unsigned long work_delay;
static bool work_pending;
static void schedule_delayed_work(struct delayed_work *w, unsigned long delay)
{
	assert(w->fn);
	if (w->pending)
		return;
	work_delay = delay;
	w->pending = work_pending = true;
	schedules++;
}
static void cancel_delayed_work_sync(struct delayed_work *w)
{
	assert(w->fn);
	if (w->pending)
		w->fn(&w->work);
	w->pending = work_pending = false;
}

struct i2c_adapter { int unused; };
struct i2c_client { struct device dev; struct i2c_adapter *adapter; u16 addr; int irq; };
struct i2c_msg { u16 addr, flags, len; u8 *buf; };
struct i2c_device_id { const char *name; };
struct of_device_id { const char *compatible; };
struct dev_pm_ops { int (*suspend)(struct device *), (*resume)(struct device *); };
#define DEFINE_SIMPLE_DEV_PM_OPS(n, s, r) const struct dev_pm_ops n = { s, r }
#define pm_sleep_ptr(p) (p)
struct i2c_driver {
	struct {
		const char *name;
		const struct of_device_id *of_match_table;
		const struct attribute_group **dev_groups;
		const struct dev_pm_ops *pm;
	} driver;
	int (*probe)(struct i2c_client *);
	void (*remove)(struct i2c_client *);
	void (*shutdown)(struct i2c_client *);
	const struct i2c_device_id *id_table;
};
#define module_i2c_driver(d) static struct i2c_driver *the_driver = &d
#define I2C_M_RD 1
#define I2C_FUNC_I2C 1
#define I2C_FUNC_SMBUS_WORD_DATA 2
#define I2C_FUNC_SMBUS_BYTE_DATA 4
#define i2c_check_functionality(a, f) ((void)(a), (void)(f), true)
#define i2c_set_clientdata(c, d) ((c)->dev.drvdata = (d))
#define i2c_get_clientdata(c) ((c)->dev.drvdata)
#define dev_name(d) ((void)(d), "test")

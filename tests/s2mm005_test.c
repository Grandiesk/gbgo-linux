/* S2MM005 remove: 콜백이 끝난 뒤에만 Type-C 객체를 놓는지 본다.
 * IRQ 해제와 작업 취소는 실행 중이던 콜백을 기다리므로, 모형은 그 안에서 콜백을 한 번 실행한다. */
#include "kstub.h"

struct gpio_desc { int unused; };
enum { GPIOD_ASIS, GPIOD_OUT_LOW };
#define devm_gpiod_get_optional(d, n, f) ((void)(d), (void)(f), (struct gpio_desc *)NULL)
#define gpiod_set_value_cansleep(g, v) ((void)(g), (void)(v))
#define device_get_named_child_node(d, n) ((void)(d), (struct fwnode_handle *)NULL)
#define fwnode_handle_put(f) ((void)(f))

enum typec_orientation { TYPEC_ORIENTATION_NONE, TYPEC_ORIENTATION_NORMAL, TYPEC_ORIENTATION_REVERSE };
enum typec_data_role { TYPEC_DEVICE, TYPEC_HOST };
enum typec_role { TYPEC_SINK, TYPEC_SOURCE };
enum { TYPEC_STATE_SAFE, TYPEC_STATE_USB, TYPEC_PORT_DRP, TYPEC_PORT_DRD, USB_TYPEC_REV_1_2 };
struct typec_capability { int type, data, revision, pd_revision; struct fwnode_handle *fwnode; void *driver_data; };
struct typec_partner_desc { int unused; };
struct typec_mux_state { int mode; };
struct typec_port { bool live; };
struct typec_partner { bool live; };
struct typec_switch { bool live; };
struct typec_mux { bool live; };
static struct typec_port port;
static struct typec_partner partner;
static struct typec_switch sw;
static struct typec_mux mux;
#define get(o) ((o)->live = true, (o))
#define put(o) (assert((o)->live), (o)->live = false)
#define use(o) assert((o)->live)
#define typec_register_port(d, c) ((void)(c), get(&port))
#define typec_unregister_port(p) (assert(!partner.live), put(p))
#define typec_register_partner(p, d) (use(p), (void)(d), get(&partner))
#define typec_unregister_partner(p) put(p)
#define fwnode_typec_switch_get(f) ((void)(f), get(&sw))
#define fwnode_typec_mux_get(f) ((void)(f), get(&mux))
#define typec_switch_put(s) put(s)
#define typec_mux_put(m) put(m)
static int orient_sets, sw_sets, mux_sets;
#define typec_set_orientation(p, o) (use(p), orient_sets++)
#define typec_set_data_role(p, r) use(p)
#define typec_set_pwr_role(p, r) use(p)
#define typec_switch_set(s, o) (use(s), sw_sets++)
#define typec_mux_set(m, s) ((void)(s), use(m), mux_sets++)

typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define IRQF_TRIGGER_LOW 8
#define IRQF_ONESHOT 0x2000
static irqreturn_t (*handler)(int, void *);
static void *handler_data;
static int requests, fail_irq, clears;
static u8 state[4] = { 0x15, 0x42, 0xff, 0x00 };
static const u8 *first;
static int state_reads, fail_read;
static unsigned long asleep;
static int devm_request_threaded_irq(struct device *d, int irq, void *hard, irqreturn_t (*fn)(int, void *),
				     unsigned long flags, const char *name, void *data)
{
	(void)d; (void)irq; (void)hard; (void)flags; (void)name;
	requests++;
	if (fail_irq)
		return -EBUSY;
	handler = fn;
	handler_data = data;
	return 0;
}
static void devm_free_irq(struct device *d, int irq, void *data)
{
	(void)d;
	assert(handler && data == handler_data);
	handler(irq, data);
	handler = NULL;
}
static int i2c_transfer(struct i2c_adapter *a, struct i2c_msg *m, int n)
{
	(void)a;
	if (n == 2 && m[0].buf[0] == 0x20) {
		state_reads++;
		if (state_reads == fail_read)
			return -EIO;
		/* 깨어나는 데 10 ms 가 걸린다. 그 전에는 몇 번을 읽어도 과도기 값이다. */
		if (first && slept_us - asleep >= 10000)
			first = NULL;
		memcpy(m[1].buf, first ? first : state, m[1].len);
	} else if (n == 2)
		memcpy(m[1].buf, (u8[4]){ 7, 0, 0, 2 }, m[1].len);
	else if (m[0].len == 3 && m[0].buf[0] == 0x10 && m[0].buf[1] == 0x00 && m[0].buf[2] == 0x01)
		clears++;
	return n;
}

#include DRIVER

static void run_pending(struct s2mm005 *chip)
{
	assert(work_pending && chip->work.pending && work_delay == 5000);
	work_pending = chip->work.pending = false;
	chip->work.fn(&chip->work.work);
}

static void test_wake(struct i2c_client *client)
{
	const u8 a3[4] = { 0xa3 }, zero[4] = {};
	const u8 sink[4] = { 0x15, 0x42, 0xff, 0x00 };
	struct s2mm005 *chip;

	use_irq = true;
	first = a3;
	memcpy(state, (u8[]){ 0, 0x44, 0xff, 8 }, 4);
	assert(!the_driver->probe(client));
	chip = i2c_get_clientdata(client);
	assert(state_reads == 2 && !partner.live && !orient_sets && !work_pending);
	assert(!memcmp(chip->raw_state, state, 4));

	first = zero;
	asleep = slept_us;
	state[1] = 0x11;
	handler(client->irq, handler_data);
	assert(state_reads == 4 && !partner.live && !orient_sets);
	assert(!memcmp(chip->raw_state, state, 4));

	memcpy(state, sink, 4);
	handler(client->irq, handler_data);
	assert(state_reads == 5 && partner.live && orient_sets == 1 && slept_us == 20000);
	memcpy(state, zero, 4);
	handler(client->irq, handler_data);
	assert(state_reads == 7 && partner.live && orient_sets == 1);
	assert(!memcmp(chip->raw_state, sink, 4) && clears == 3);

	/* 인터럽트는 해제됐으므로 놓친 상태를 작업이 읽을 때까지 다시 시도하고, 읽으면 멈춘다. */
	run_pending(chip);
	assert(state_reads == 9 && partner.live && work_pending);
	memcpy(state, (u8[]){ 0, 0x44, 0xff, 8 }, 4);
	run_pending(chip);
	assert(state_reads == 10 && !partner.live && orient_sets == 2 && !work_pending);
	memcpy(state, a3, 4);
	handler(client->irq, handler_data);
	assert(state_reads == 12 && !partner.live && orient_sets == 2 && work_pending);
	fail_read = 13;
	handler(client->irq, handler_data);
	assert(clears == 5 && schedules == 3 && work_pending && !partner.live);
	fail_read = 15;
	run_pending(chip);
	assert(state_reads == 15 && !partner.live && work_pending && schedules == 4);
	the_driver->remove(client);
	assert(!handler && !work_pending && !port.live);
}

int main(int argc, char **argv)
{
	static struct i2c_client client = { .irq = 42, .addr = 0x33 };
	const char *t = argc > 1 ? argv[1] : "";
	bool irq = !strcmp(t, "irq") || !strcmp(t, "irq-param-off");
	int want_clears = irq ? 1 : 0;

	if (!strcmp(t, "wake")) {
		test_wake(&client);
		return 0;
	}
	if (!strcmp(t, "probe-error")) {
		use_irq = true;
		fail_read = 1;
		assert(!the_driver->probe(&client));
		assert(handler && work_pending && !partner.live);
		run_pending(i2c_get_clientdata(&client));
		assert(partner.live && !work_pending && !clears);
		the_driver->remove(&client);
		return 0;
	}
	if (irq) use_irq = true;
	else if (!strcmp(t, "irq-fails")) use_irq = true, fail_irq = 1;
	else if (!strcmp(t, "irq-none")) use_irq = true, client.irq = 0;
	else if (strcmp(t, "poll")) return 2;

	assert(!the_driver->probe(&client));
	assert(requests == (use_irq && client.irq > 0) && !!handler == irq && work_pending == !irq);
	assert(port.live && partner.live && sw.live && mux.live);
	assert(orient_sets == 1 && sw_sets == 1 && mux_sets == 1);

	if (!irq) {
		fail_read = state_reads + 1;
		run_pending(i2c_get_clientdata(&client));
		assert(partner.live && work_pending);
		run_pending(i2c_get_clientdata(&client));
		assert(partner.live && work_pending && !slept_us);
	}

	if (!strcmp(t, "irq-param-off")) {
		/* IRQ 모드로 바인딩된 상태에서 use_irq 를 0 으로 내려도 인터럽트를 해제해야 한다. */
		use_irq = false;
		handler(client.irq, handler_data);
		assert(clears == 1);
		want_clears = 2;
	}

	/* 해제 직전에 케이블 방향을 바꿔, remove 중 실행되는 콜백이 Type-C 객체를 실제로 만지게 한다. */
	state[1] = 0x24;
	the_driver->remove(&client);
	assert(!handler && !work_pending && clears == want_clears);
	assert(orient_sets == 2 && sw_sets == 2 && mux_sets == 2);
	assert(!port.live && !partner.live && !sw.live && !mux.live);
	return 0;
}

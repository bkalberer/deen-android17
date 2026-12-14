/* deen: minimal AIDL android.hardware.light.ILights/default (v2) for Android 17.
 * Android 17's LightsService no longer falls back to the vendor's HIDL light@2.0 HAL, so the
 * brightness slider reached nothing. This exposes one BACKLIGHT light and writes its brightness
 * to /sys/class/leds/lcd-backlight/brightness (mdss, 0-255).
 * Built freestanding against the device's own bionic + libbinder_ndk (no NDK here): see build.sh. */
typedef unsigned int uint32_t;
typedef int int32_t;
typedef unsigned long size_t;
typedef int32_t binder_status_t;
typedef int32_t binder_exception_t;
typedef uint32_t transaction_code_t;
typedef struct AIBinder AIBinder;
typedef struct AIBinder_Class AIBinder_Class;
typedef struct AParcel AParcel;
typedef struct AStatus AStatus;

extern AIBinder_Class *AIBinder_Class_define(const char *, void *(*)(void *), void (*)(void *),
		binder_status_t (*)(AIBinder *, transaction_code_t, const AParcel *, AParcel *));
extern AIBinder *AIBinder_new(const AIBinder_Class *, void *);
extern void AIBinder_markVintfStability(AIBinder *);
extern binder_exception_t AServiceManager_addService(AIBinder *, const char *);
extern int ABinderProcess_setThreadPoolMaxThreadCount(uint32_t);
extern void ABinderProcess_joinThreadPool(void);
extern binder_status_t AParcel_readInt32(const AParcel *, int32_t *);
extern binder_status_t AParcel_writeInt32(AParcel *, int32_t);
extern binder_status_t AParcel_writeString(AParcel *, const char *, int32_t);
extern binder_status_t AParcel_writeStatusHeader(AParcel *, const AStatus *);
extern AStatus *AStatus_newOk(void);
extern AStatus *AStatus_fromExceptionCode(binder_exception_t);
extern void AStatus_delete(AStatus *);
extern int __android_log_print(int, const char *, const char *, ...);
extern int open(const char *, int, ...);
extern long write(int, const void *, size_t);
extern int close(int);
extern int snprintf(char *, size_t, const char *, ...);

#define TAG "lights-deen"
#define BL "/sys/class/leds/lcd-backlight/brightness"
#define DESC "android.hardware.light.ILights"
#define FIRST_CALL 1
#define TX_SET_LIGHT_STATE (FIRST_CALL + 0)
#define TX_GET_LIGHTS (FIRST_CALL + 1)
#define TX_GET_HASH (FIRST_CALL + 16777213)
#define TX_GET_VERSION (FIRST_CALL + 16777214)
#define STATUS_OK 0
#define STATUS_UNKNOWN_TRANSACTION (-74)
#define EX_ILLEGAL_ARGUMENT (-3)
#define ID_BACKLIGHT 0

static int last = -1;

static void set_backlight(int v)
{
	char buf[16];
	int fd, n;

	if (v == last)
		return;
	fd = open(BL, 01 /* O_WRONLY */);
	if (fd < 0) {
		__android_log_print(6, TAG, "open " BL " failed");
		return;
	}
	n = snprintf(buf, sizeof(buf), "%d\n", v);
	if (write(fd, buf, n) == n)
		last = v;
	close(fd);
}

static binder_status_t ok_header(AParcel *out)
{
	AStatus *st = AStatus_newOk();
	binder_status_t r = AParcel_writeStatusHeader(out, st);

	AStatus_delete(st);
	return r;
}

static binder_status_t on_transact(AIBinder *b, transaction_code_t code, const AParcel *in, AParcel *out)
{
	int32_t id, nonnull, size, color, v;

	(void)b;
	switch (code) {
	case TX_SET_LIGHT_STATE:
		/* int id; HwLightState (non-null marker, size, color, flashMode, flashOnMs, flashOffMs, brightnessMode) */
		if (AParcel_readInt32(in, &id) || AParcel_readInt32(in, &nonnull) ||
		    AParcel_readInt32(in, &size) || AParcel_readInt32(in, &color))
			return -22;
		if (id != ID_BACKLIGHT) {
			AStatus *st = AStatus_fromExceptionCode(EX_ILLEGAL_ARGUMENT);
			binder_status_t r = AParcel_writeStatusHeader(out, st);

			AStatus_delete(st);
			return r;
		}
		/* framework packs brightness as 0xffRRGGBB with R=G=B; take the brightest channel */
		v = color & 0xff;
		if (((color >> 8) & 0xff) > v)
			v = (color >> 8) & 0xff;
		if (((color >> 16) & 0xff) > v)
			v = (color >> 16) & 0xff;
		set_backlight(v);
		return ok_header(out);
	case TX_GET_LIGHTS:
		/* HwLight[] = { {id 0, ordinal 0, type BACKLIGHT(0)} } */
		if (ok_header(out) || AParcel_writeInt32(out, 1) || AParcel_writeInt32(out, 1) ||
		    AParcel_writeInt32(out, 16) || AParcel_writeInt32(out, ID_BACKLIGHT) ||
		    AParcel_writeInt32(out, 0) || AParcel_writeInt32(out, 0))
			return -22;
		return STATUS_OK;
	case TX_GET_VERSION:
		if (ok_header(out) || AParcel_writeInt32(out, 2))
			return -22;
		return STATUS_OK;
	case TX_GET_HASH:
		if (ok_header(out) || AParcel_writeString(out, "notfrozen", 9))
			return -22;
		return STATUS_OK;
	}
	return STATUS_UNKNOWN_TRANSACTION;
}

static void *on_create(void *a) { return a; }
static void on_destroy(void *d) { (void)d; }

int main(int argc, char **argv, char **envp)
{
	AIBinder_Class *cls;
	AIBinder *b;
	binder_exception_t ex;

	(void)argc; (void)argv; (void)envp;
	cls = AIBinder_Class_define(DESC, on_create, on_destroy, on_transact);
	b = AIBinder_new(cls, 0);
	AIBinder_markVintfStability(b);
	ex = AServiceManager_addService(b, DESC "/default");
	__android_log_print(4, TAG, "addService " DESC "/default -> %d", ex);
	if (ex)
		return 1;
	ABinderProcess_setThreadPoolMaxThreadCount(0);
	ABinderProcess_joinThreadPool();
	return 1;
}

/* --- crt: bionic's crtbegin_dynamic equivalent (no NDK available) --- */
typedef void (*fn_t)(void);
typedef struct {
	fn_t *preinit_array, *init_array, *fini_array;
	size_t preinit_count, init_count, fini_count;
} structors_array_t;
extern void __libc_init(void *raw_args, void (*onexit)(void), int (*main)(int, char **, char **),
			const structors_array_t *structors) __attribute__((noreturn));
static fn_t empty_array[2] = { (fn_t)-1, 0 };

__attribute__((used)) static void start_main(void *raw_args)
{
	structors_array_t s = { empty_array, empty_array, empty_array, 0, 0, 0 };

	__libc_init(raw_args, 0, main, &s);
}

__asm__(".globl _start\n_start:\n\tmov x0, sp\n\tb start_main\n");

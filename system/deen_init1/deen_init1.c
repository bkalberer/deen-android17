/*
 * deen_init1: first-stage init for Android 17+ GSIs on deen (legacy system-as-root, no ramdisk).
 *
 * Android 17 dropped first stage from /system/bin/init ("Second-stage init requires an argument
 * to main()"); real devices run it from the boot ramdisk. deen's bootloader boots the kernel with
 * skip_initramfs + root=/dev/dm-0 init=/init, so the GSI's /init points here instead. We do what
 * first_stage_init.cpp did for legacy SAR, then exec "/system/bin/init selinux_setup":
 *   tmpfs /dev, devpts, proc (hidepid), sysfs, selinuxfs, the basic char nodes, tmpfs /mnt,
 *   /debug_ramdisk, /second_stage_resources, and the first-stage mounts listed in the DT fstab
 *   (/proc/device-tree/firmware/android/fstab: vendor, oem; "slotselect" adds the slot suffix).
 * Freestanding: raw syscalls, no libc, static. Logs to /dev/kmsg as "deen_init1: ...".
 */
typedef unsigned long u64;
typedef long s64;

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_DIRECTORY 0x4000
#define O_CLOEXEC 0x80000
#define MS_RDONLY 1
#define MS_NOSUID 2
#define MS_NODEV 4
#define MS_NOEXEC 8
#define S_IFCHR 0020000
#define S_IFBLK 0060000

#define NR_getdents64 61
#define NR_mkdirat 34
#define NR_mknodat 33
#define NR_mount 40
#define NR_fchmodat 53
#define NR_openat 56
#define NR_close 57
#define NR_read 63
#define NR_write 64
#define NR_dup3 24
#define NR_exit 93
#define NR_clock_gettime 113
#define NR_execve 221
#define NR_setgroups 159

static s64 sc6(s64 n, s64 a, s64 b, s64 c, s64 d, s64 e, s64 f)
{
	register s64 x8 __asm__("x8") = n;
	register s64 x0 __asm__("x0") = a;
	register s64 x1 __asm__("x1") = b;
	register s64 x2 __asm__("x2") = c;
	register s64 x3 __asm__("x3") = d;
	register s64 x4 __asm__("x4") = e;
	register s64 x5 __asm__("x5") = f;
	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5)
			 : "memory", "cc");
	return x0;
}
#define SC(n, a, b, c, d, e) sc6(n, (s64)(a), (s64)(b), (s64)(c), (s64)(d), (s64)(e), 0)

static u64 slen(const char *s) { u64 n = 0; while (s[n]) n++; return n; }
static int sncmp(const char *a, const char *b, u64 n)
{
	for (u64 i = 0; i < n; i++) {
		if (a[i] != b[i]) return 1;
		if (!a[i]) return 0;
	}
	return 0;
}
static char *scat(char *d, const char *s) { while (*s) *d++ = *s++; *d = 0; return d; }
static char *sutoa(char *d, u64 v)
{
	char t[24]; int n = 0;
	do { t[n++] = '0' + v % 10; v /= 10; } while (v);
	while (n) *d++ = t[--n];
	*d = 0;
	return d;
}
/* clang may emit calls to these for struct/array init */
void *memset(void *d, int c, u64 n) { char *p = d; while (n--) *p++ = (char)c; return d; }
void *memcpy(void *d, const void *s, u64 n) { char *p = d; const char *q = s; while (n--) *p++ = *q++; return d; }

static int kmsg = -1;
static void klog(const char *a, const char *b, s64 v)
{
	char buf[256], *p = buf;
	p = scat(p, "<6>deen_init1: ");
	p = scat(p, a);
	if (b) p = scat(p, b);
	if (v != 0x7fffffff) {
		p = scat(p, " = ");
		if (v < 0) { *p++ = '-'; v = -v; }
		p = sutoa(p, (u64)v);
	}
	*p++ = '\n';
	if (kmsg >= 0) SC(NR_write, kmsg, buf, p - buf, 0, 0);
}
#define NOV 0x7fffffff

static int errors;
static void check(const char *what, const char *arg, s64 r)
{
	if (r < 0 && r != -17 /* EEXIST */) {
		errors++;
		klog(what, arg, r);
	}
}

static void xmount(const char *src, const char *tgt, const char *type, u64 flags, const char *data)
{
	check("mount ", tgt, SC(NR_mount, src, tgt, type, flags, data));
}
static void xmkdir(const char *p, int mode) { check("mkdir ", p, SC(NR_mkdirat, AT_FDCWD, p, mode, 0, 0)); }
static void xmknod(const char *p, int mode, int maj, int min)
{
	check("mknod ", p, SC(NR_mknodat, AT_FDCWD, p, mode, ((maj & 0xfff) << 8) | (min & 0xff) | ((min & ~0xff) << 12), 0));
	SC(NR_fchmodat, AT_FDCWD, p, mode & 07777, 0, 0);	/* umask-proof */
}

/* read a small file (NUL-terminated, trailing NUL/newline stripped) */
static s64 rd(const char *path, char *buf, u64 cap)
{
	s64 fd = SC(NR_openat, AT_FDCWD, path, O_RDONLY | O_CLOEXEC, 0, 0), n = 0, r;
	if (fd < 0) return fd;
	while (n < (s64)cap - 1 && (r = SC(NR_read, fd, buf + n, cap - 1 - n, 0, 0)) > 0) n += r;
	SC(NR_close, fd, 0, 0, 0, 0);
	buf[n] = 0;
	while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == 0)) buf[--n] = 0;
	return n;
}

/* value of key=... on the kernel cmdline */
static char cmdline[4096];
static int cmdline_get(const char *key, char *out, u64 cap)
{
	u64 kl = slen(key);
	for (char *p = cmdline; *p; ) {
		while (*p == ' ') p++;
		if (!sncmp(p, key, kl) && p[kl] == '=') {
			u64 i = 0;
			p += kl + 1;
			while (*p && *p != ' ' && i < cap - 1) out[i++] = *p++;
			out[i] = 0;
			return 1;
		}
		while (*p && *p != ' ') p++;
	}
	return 0;
}

struct dirent64 { u64 ino; s64 off; unsigned short reclen; unsigned char type; char name[]; };

/* find the block device whose PARTNAME is `part`; create /dev/block/<dev>; return its path */
static int find_part(const char *part, char *devpath)
{
	char dents[4096], path[160], ue[512];
	s64 fd = SC(NR_openat, AT_FDCWD, "/sys/class/block", O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0, 0), n;
	int found = 0;
	if (fd < 0) return 0;
	while (!found && (n = SC(NR_getdents64, fd, dents, sizeof(dents), 0, 0)) > 0) {
		for (s64 o = 0; o < n && !found; ) {
			struct dirent64 *d = (struct dirent64 *)(dents + o);
			o += d->reclen;
			if (d->name[0] == '.') continue;
			char *p = scat(path, "/sys/class/block/");
			p = scat(p, d->name);
			scat(p, "/uevent");
			if (rd(path, ue, sizeof(ue)) <= 0) continue;
			int maj = -1, min = -1, match = 0;
			for (char *l = ue; *l; ) {
				char *e = l;
				while (*e && *e != '\n') e++;
				char c = *e; *e = 0;
				if (!sncmp(l, "MAJOR=", 6)) { maj = 0; for (char *q = l + 6; *q; q++) maj = maj * 10 + *q - '0'; }
				if (!sncmp(l, "MINOR=", 6)) { min = 0; for (char *q = l + 6; *q; q++) min = min * 10 + *q - '0'; }
				if (!sncmp(l, "PARTNAME=", 9) && !sncmp(l + 9, part, slen(part) + 1)) match = 1;
				*e = c;
				l = c ? e + 1 : e;
			}
			if (match && maj >= 0 && min >= 0) {
				scat(scat(devpath, "/dev/block/"), d->name);
				xmknod(devpath, S_IFBLK | 0600, maj, min);
				found = 1;
			}
		}
	}
	SC(NR_close, fd, 0, 0, 0, 0);
	return found;
}

static void fstab_mounts(const char *slot)
{
	static const char base[] = "/proc/device-tree/firmware/android/fstab/";
	char dents[2048], p[200], v[200], dev[64], part[64], tgt[64], type[16];
	s64 fd = SC(NR_openat, AT_FDCWD, base, O_RDONLY | O_DIRECTORY | O_CLOEXEC, 0, 0), n;
	if (fd < 0) { klog("no DT fstab", 0, fd); return; }
	while ((n = SC(NR_getdents64, fd, dents, sizeof(dents), 0, 0)) > 0) {
		for (s64 o = 0; o < n; ) {
			struct dirent64 *d = (struct dirent64 *)(dents + o);
			o += d->reclen;
			if (d->name[0] == '.' || d->type != 4 /* DT_DIR */) continue;
			char *e = scat(scat(p, base), d->name);
			scat(e, "/status");
			if (rd(p, v, sizeof(v)) < 0 || sncmp(v, "ok", 3)) continue;
			scat(e, "/type");
			if (rd(p, type, sizeof(type)) <= 0) continue;
			scat(e, "/dev");
			if (rd(p, v, sizeof(v)) <= 0) continue;
			const char *bn = v;
			for (const char *q = v; *q; q++) if (*q == '/') bn = q + 1;
			char *pe = scat(part, bn);
			scat(e, "/fsmgr_flags");
			char fl[200];
			if (rd(p, fl, sizeof(fl)) > 0)
				for (char *q = fl; *q; q++)
					if (!sncmp(q, "slotselect", 10)) { scat(pe, slot); break; }
			scat(e, "/mnt_point");
			if (rd(p, tgt, sizeof(tgt)) <= 0) scat(scat(tgt, "/"), d->name);
			u64 flags = MS_RDONLY;	/* deen's first-stage mounts are all ro,barrier=1,discard */
			if (!find_part(part, dev)) { errors++; klog("no partition ", part, NOV); continue; }
			xmkdir(tgt, 0755);
			s64 r = SC(NR_mount, dev, tgt, type, flags, "barrier=1,discard");
			klog("mount ", tgt, r);
			if (r < 0) errors++;
		}
	}
	SC(NR_close, fd, 0, 0, 0, 0);
}

int deen_main(int argc, char **argv, char **envp)
{
	(void)argc; (void)argv; (void)envp;
	s64 ts[2];
	SC(NR_clock_gettime, 7 /* CLOCK_BOOTTIME */, ts, 0, 0, 0);
	u64 start_ns = (u64)ts[0] * 1000000000ull + (u64)ts[1];

	xmount("tmpfs", "/dev", "tmpfs", MS_NOSUID, "mode=0755");
	xmkdir("/dev/pts", 0755);
	xmkdir("/dev/socket", 0755);
	xmkdir("/dev/dm-user", 0755);
	xmkdir("/dev/block", 0755);
	xmount("devpts", "/dev/pts", "devpts", 0, 0);
	xmount("proc", "/proc", "proc", 0, "hidepid=2,gid=3009");	/* AID_READPROC */
	SC(NR_fchmodat, AT_FDCWD, "/proc/cmdline", 0440, 0, 0);
	{ unsigned int g = 3009; check("setgroups", 0, SC(NR_setgroups, 1, &g, 0, 0, 0)); }
	xmount("sysfs", "/sys", "sysfs", 0, 0);
	xmount("selinuxfs", "/sys/fs/selinux", "selinuxfs", 0, 0);
	xmknod("/dev/kmsg", S_IFCHR | 0600, 1, 11);
	xmknod("/dev/random", S_IFCHR | 0666, 1, 8);
	xmknod("/dev/urandom", S_IFCHR | 0666, 1, 9);
	xmknod("/dev/ptmx", S_IFCHR | 0666, 5, 2);
	xmknod("/dev/null", S_IFCHR | 0666, 1, 3);
	xmount("tmpfs", "/mnt", "tmpfs", MS_NOEXEC | MS_NOSUID | MS_NODEV, "mode=0755,uid=0,gid=1000");
	xmkdir("/mnt/vendor", 0755);
	xmkdir("/mnt/product", 0755);
	xmount("tmpfs", "/debug_ramdisk", "tmpfs", MS_NOEXEC | MS_NOSUID | MS_NODEV, "mode=0755,uid=0,gid=0");
	xmount("tmpfs", "/second_stage_resources", "tmpfs", MS_NOEXEC | MS_NOSUID | MS_NODEV, "mode=0755,uid=0,gid=0");
	/* deen has no metadata partition and the rootfs is read-only: A17 aconfigd keeps its flag
	 * storage in /metadata/aconfig (no flags -> system_server dies), so give it a tmpfs. */
	xmount("tmpfs", "/metadata", "tmpfs", MS_NOSUID | MS_NODEV,
	       "mode=0755,uid=0,gid=0");	/* no context= before policy load; zz-deen.rc relabels */

	/* stdio -> /dev/null (init has no console here), log -> kmsg */
	s64 nul = SC(NR_openat, AT_FDCWD, "/dev/null", O_RDWR | O_CLOEXEC, 0, 0);
	if (nul >= 0) for (int i = 0; i < 3; i++) SC(NR_dup3, nul, i, 0, 0, 0);
	kmsg = (int)SC(NR_openat, AT_FDCWD, "/dev/kmsg", O_WRONLY | O_CLOEXEC, 0, 0);
	klog("first stage started, early errors", 0, errors);

	/* /dev/device-mapper (first stage used to create it; second stage queries dm before ueventd) */
	{
		char mm[32];
		if (rd("/sys/class/misc/device-mapper/dev", mm, sizeof(mm)) > 0) {
			int maj = 0, min = 0; char *q = mm;
			while (*q >= '0' && *q <= '9') maj = maj * 10 + *q++ - '0';
			if (*q == ':') q++;
			while (*q >= '0' && *q <= '9') min = min * 10 + *q++ - '0';
			xmknod("/dev/device-mapper", S_IFCHR | 0600, maj, min);
		} else {
			klog("no device-mapper misc dev", 0, NOV);
		}
	}

	rd("/proc/cmdline", cmdline, sizeof(cmdline));
	char slot[8] = "";
	cmdline_get("androidboot.slot_suffix", slot, sizeof(slot));
	klog("slot ", slot, NOV);
	fstab_mounts(slot);

	char env_start[64], *e = scat(env_start, "FIRST_STAGE_STARTED_AT=");
	sutoa(e, start_ns);
	char *nargv[] = { "/system/bin/init", "selinux_setup", 0 };
	char *nenvp[] = { "PATH=/product/bin:/apex/com.android.runtime/bin:/apex/com.android.art/bin:/system_ext/bin:/system/bin:/system/xbin:/odm/bin:/vendor/bin:/vendor/xbin",
			  env_start, "INIT_MODULE_DURATION_MS=0", 0 };
	klog("exec /system/bin/init selinux_setup, errors", 0, errors);
	s64 r = SC(NR_execve, nargv[0], nargv, nenvp, 0, 0);
	klog("execve failed", 0, r);
	for (;;) SC(NR_exit, 1, 0, 0, 0, 0);
	return 1;
}

/* entry: sp -> argc, argv[], 0, envp[] */
__asm__(".globl _start\n_start:\n"
	"  mov x29, #0\n  mov x30, #0\n"
	"  ldr x0, [sp]\n  add x1, sp, #8\n"
	"  add x2, x1, x0, lsl #3\n  add x2, x2, #8\n"
	"  and sp, x1, #~15\n"	/* keep 16-byte alignment below argv */
	"  bl deen_main\n"
	"  mov x8, #93\n  svc #0\n");

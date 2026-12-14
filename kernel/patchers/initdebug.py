"""deen debug aid, off unless the kernel cmdline has deen_initdebug=1:
 - PID 1 gets TIF_SYSCALL_TRACEPOINT, so arm64 routes its syscalls through syscall_trace_enter/exit;
   there every failed syscall is printk'd (nr, args, ret), and writes to fd 0-2 (init has no
   console on deen, so its stderr would vanish) are printk'd as text.
 - when PID 1 calls exit/exit_group, its user pc/lr and frame-pointer chain are printed as
   file+offset (file offset, so they map straight onto the ELF with readelf/objdump)."""
import os
K = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/')


def patch(rel, pairs, tag='deen_initdebug'):
    p = K + rel
    s = open(p).read()
    if tag in s:
        print('initdebug: %s already patched' % rel)
        return
    for old, new in pairs:
        assert s.count(old) == 1, (rel, old)
        s = s.replace(old, new)
    open(p, 'w').write(s)
    print('initdebug: patched', rel)


HELPERS = r'''
/* deen: PID 1 debug (cmdline deen_initdebug=1) */
#include <linux/moduleparam.h>
#include <linux/mm.h>
#include <linux/uaccess.h>
#include <linux/dcache.h>
bool deen_initdebug;
core_param(deen_initdebug, deen_initdebug, bool, 0444);

static void deen_print_uaddr(const char *what, unsigned long addr)
{
	struct mm_struct *mm = current->mm;
	struct vm_area_struct *vma;

	if (!mm)
		return;
	down_read(&mm->mmap_sem);
	vma = find_vma(mm, addr);
	if (vma && vma->vm_start <= addr && vma->vm_file)
		pr_emerg("deen-init: %s %lx %s+0x%lx\n", what, addr,
			 vma->vm_file->f_path.dentry->d_name.name,
			 addr - vma->vm_start + (vma->vm_pgoff << PAGE_SHIFT));
	else
		pr_emerg("deen-init: %s %lx [anon]\n", what, addr);
	up_read(&mm->mmap_sem);
}

static void deen_dump_init_exit(int code)
{
	struct pt_regs *regs = current_pt_regs();
	unsigned long fp = regs->regs[29], f[2];
	int i;

	pr_emerg("deen-init: pid1 exit(%d) x0=%llx x1=%llx\n", code,
		 regs->regs[0], regs->regs[1]);
	deen_print_uaddr("pc", regs->pc);
	deen_print_uaddr("lr", regs->regs[30]);
	for (i = 0; i < 40 && fp; i++) {
		if (copy_from_user(f, (void __user *)fp, sizeof(f)))
			break;
		deen_print_uaddr("fp", f[1]);
		if (f[0] <= fp)
			break;
		fp = f[0];
	}
}
'''

patch('kernel/exit.c', [(
    'SYSCALL_DEFINE1(exit, int, error_code)\n{\n',
    HELPERS + '\nSYSCALL_DEFINE1(exit, int, error_code)\n{\n'
    '\tif (deen_initdebug && is_global_init(current))\n'
    '\t\tdeen_dump_init_exit(error_code);\n'), (
    'SYSCALL_DEFINE1(exit_group, int, error_code)\n{\n',
    'SYSCALL_DEFINE1(exit_group, int, error_code)\n{\n'
    '\tif (deen_initdebug && is_global_init(current))\n'
    '\t\tdeen_dump_init_exit(error_code);\n')])

patch('init/main.c', [(
    '''static int run_init_process(const char *init_filename)
{
''', '''extern bool deen_initdebug;
static int run_init_process(const char *init_filename)
{
	if (deen_initdebug)
		set_thread_flag(TIF_SYSCALL_TRACEPOINT);
''')])

patch('arch/arm64/kernel/ptrace.c', [(
    '''asmlinkage int syscall_trace_enter(struct pt_regs *regs)
{
''', '''extern bool deen_initdebug;
static void deen_print_ubuf(unsigned long fd, unsigned long p, unsigned long len)
{
	char b[240];
	unsigned long n = min_t(unsigned long, len, sizeof(b) - 1), i;

	if (copy_from_user(b, (void __user *)p, n))
		return;
	for (i = 0; i < n; i++)
		if (b[i] < 0x20 || b[i] > 0x7e)
			b[i] = '.';
	b[n] = 0;
	pr_emerg("deen-init: fd%lu: %s\\n", fd, b);
}

asmlinkage int syscall_trace_enter(struct pt_regs *regs)
{
	/* init has no console and no logd yet: show what it tries to say */
	if (deen_initdebug && is_global_init(current)) {
		if (regs->syscallno == 64 && regs->regs[0] <= 2)	/* write */
			deen_print_ubuf(regs->regs[0], regs->regs[1], regs->regs[2]);
		if (regs->syscallno == 66) {				/* writev */
			struct iovec iov;
			unsigned long k;

			for (k = 0; k < min_t(unsigned long, regs->regs[2], 6); k++) {
				if (copy_from_user(&iov, (void __user *)(regs->regs[1] +
						   k * sizeof(iov)), sizeof(iov)))
					break;
				deen_print_ubuf(regs->regs[0], (unsigned long)iov.iov_base,
						iov.iov_len);
			}
		}
	}
'''), (
    '''asmlinkage void syscall_trace_exit(struct pt_regs *regs)
{
''', '''asmlinkage void syscall_trace_exit(struct pt_regs *regs)
{
	if (deen_initdebug && is_global_init(current) &&
	    IS_ERR_VALUE((unsigned long)regs->regs[0]))
		pr_emerg("deen-init: sys %d(%llx, %llx, %llx) = %lld\\n",
			 (int)regs->syscallno, regs->orig_x0, regs->regs[1],
			 regs->regs[2], (long long)regs->regs[0]);
''')])

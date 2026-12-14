"""deen boot heartbeat: a kthread that logs uptime + VM writeback counters every 5 s for the first
10 minutes. Tells a dead SoC (log stops) from a storage/IO stall (heartbeat continues, dirty/
writeback stuck, hung-task dumps follow). Built in via obj-y in drivers/misc."""
import os
K = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/')

SRC = r'''// SPDX-License-Identifier: GPL-2.0
/* deen: boot-time heartbeat for chasing the A17 odrefresh hang */
#include <linux/kthread.h>
#include <linux/delay.h>
#include <linux/init.h>
#include <linux/mm.h>
#include <linux/vmstat.h>
#include <linux/sched.h>
#include <linux/jiffies.h>

static int deen_hb_fn(void *unused)
{
	int i;

	for (i = 0; i < 120 && !kthread_should_stop(); i++) {
		msleep(5000);
		pr_info("deen_hb: free=%lukB dirty=%lukB wb=%lukB running=%lu iowait=%lu\n",
			global_page_state(NR_FREE_PAGES) << (PAGE_SHIFT - 10),
			global_node_page_state(NR_FILE_DIRTY) << (PAGE_SHIFT - 10),
			global_node_page_state(NR_WRITEBACK) << (PAGE_SHIFT - 10),
			nr_running(), nr_iowait());
	}
	return 0;
}

static int __init deen_hb_init(void)
{
	kthread_run(deen_hb_fn, NULL, "deen_hb");
	return 0;
}
late_initcall(deen_hb_init);
'''

p = K + 'drivers/misc/deen_hb.c'
if not os.path.exists(p) or open(p).read() != SRC:
    open(p, 'w').write(SRC)
    print('deen_hb: wrote drivers/misc/deen_hb.c')
mk = K + 'drivers/misc/Makefile'
s = open(mk).read()
if 'deen_hb.o' not in s:
    open(mk, 'w').write(s.rstrip('\n') + '\nobj-y += deen_hb.o\n')
    print('deen_hb: patched drivers/misc/Makefile')

# Android init.rc writes 0 to hung_task_timeout_secs on early-init, which parks khungtaskd forever.
# While hunting the boot hang, refuse 0 so the detector stays armed.
hp = K + 'kernel/hung_task.c'
h = open(hp).read()
old = """	if (ret || !write)
		goto out;

	wake_up_process(watchdog_task);"""
new = """	if (ret || !write)
		goto out;

	if (!sysctl_hung_task_timeout_secs)	/* deen: keep armed despite init.rc */
		sysctl_hung_task_timeout_secs = CONFIG_DEFAULT_HUNG_TASK_TIMEOUT;

	wake_up_process(watchdog_task);"""
if 'deen: keep armed' not in h:
    assert h.count(old) == 1
    open(hp, 'w').write(h.replace(old, new))
    print('deen_hb: patched kernel/hung_task.c')

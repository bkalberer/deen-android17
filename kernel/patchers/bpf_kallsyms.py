"""Android 17 netbpfload writes /proc/sys/net/core/bpf_jit_kallsyms (upstream 4.13) and exits on
failure. 4.9 has no JIT kallsyms support, so provide the sysctl as a stored, inert 0/1 knob
(same name, mode and range as upstream) so the loader can proceed."""
import os
p = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/net/core/sysctl_net_core.c')
s = open(p).read()
if 'bpf_jit_kallsyms' in s:
    print('bpf_kallsyms: already patched'); raise SystemExit
old = '''		.procname	= "bpf_jit_harden",
		.data		= &bpf_jit_harden,
		.maxlen		= sizeof(int),
		.mode		= 0600,
		.proc_handler	= proc_dointvec_minmax_bpf_restricted,
		.extra1		= &zero,
		.extra2		= &two,
	},
'''
assert s.count(old) == 1
new = old + '''	{
		/* deen: accepted for Android's netbpfload; 4.9 has no JIT kallsyms */
		.procname	= "bpf_jit_kallsyms",
		.data		= &deen_bpf_jit_kallsyms,
		.maxlen		= sizeof(int),
		.mode		= 0600,
		.proc_handler	= proc_dointvec_minmax_bpf_restricted,
		.extra1		= &zero,
		.extra2		= &one,
	},
'''
s = s.replace(old, new)
anchor = 'static struct ctl_table net_core_table[] = {'
assert s.count(anchor) == 1
s = s.replace(anchor, 'static int deen_bpf_jit_kallsyms;\n\n' + anchor)
open(p, 'w').write(s)
print('bpf_kallsyms: patched')

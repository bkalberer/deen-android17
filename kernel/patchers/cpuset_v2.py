"""Backport the cgroup v1 'cpuset_v2_mode' mount option (upstream 4.15, e1cba4b85daa) to deen 4.9.
Android's libprocessgroup mounts cpuset with "noprefix,cpuset_v2_mode"; 4.9 rejects the unknown
option with ENOENT. Android 16 shrugged that off, Android 17 treats it as fatal (SetupCgroups fails,
no process groups, apexd-bootstrap cannot start -> reboot to bootloader).
v2 mode: cpus_allowed/mems_allowed keep what userspace wrote; hotplug only changes effective_*."""
import os
K = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/')


def patch(rel, pairs):
    p = K + rel
    s = open(p).read()
    if 'CPUSET_V2_MODE' in s:
        print('cpuset_v2: %s already patched' % rel)
        return
    for old, new, cnt in pairs:
        assert s.count(old) == cnt, (rel, old, s.count(old))
        s = s.replace(old, new)
    open(p, 'w').write(s)
    print('cpuset_v2: patched', rel)


patch('include/linux/cgroup-defs.h', [(
    '	CGRP_ROOT_XATTR		= (1 << 2), /* supports extended attributes */\n',
    '	CGRP_ROOT_XATTR		= (1 << 2), /* supports extended attributes */\n'
    '	CGRP_ROOT_CPUSET_V2_MODE = (1 << 4), /* cpuset v2 behavior on v1 hierarchy */\n', 1)])

patch('kernel/cgroup.c', [(
    '''		if (!strcmp(token, "xattr")) {
			opts->flags |= CGRP_ROOT_XATTR;
			continue;
		}''', '''		if (!strcmp(token, "xattr")) {
			opts->flags |= CGRP_ROOT_XATTR;
			continue;
		}
		if (!strcmp(token, "cpuset_v2_mode")) {
			opts->flags |= CGRP_ROOT_CPUSET_V2_MODE;
			continue;
		}''', 1), (
    '''	if (root->flags & CGRP_ROOT_XATTR)
		seq_puts(seq, ",xattr");
''', '''	if (root->flags & CGRP_ROOT_XATTR)
		seq_puts(seq, ",xattr");
	if (root->flags & CGRP_ROOT_CPUSET_V2_MODE)
		seq_puts(seq, ",cpuset_v2_mode");
''', 1)])

# cpuset: the effective-mask / hotplug paths follow v2 rules when the flag is set
cs = K + 'kernel/cpuset.c'
s = open(cs).read()
if 'is_in_v2_mode' in s:
    print('cpuset_v2: kernel/cpuset.c already patched')
else:
    anchor = '/* On legacy hiearchy, we must be a subset of our parent cpuset. */'
    assert s.count(anchor) == 1
    # helper, placed before the first user (update_cpumasks_hier) -- right after struct cpuset helpers
    h_anchor = 'static inline bool is_cpuset_online(struct cpuset *cs)'
    assert s.count(h_anchor) == 1, 'helper anchor'
    s = s.replace(h_anchor, '''/* deen: cpuset_v2_mode backport (upstream 4.15) */
static inline bool is_in_v2_mode(void)
{
	return cgroup_subsys_on_dfl(cpuset_cgrp_subsys) ||
	       (cpuset_cgrp_subsys.root->flags & CGRP_ROOT_CPUSET_V2_MODE);
}

''' + h_anchor)
    n0 = s.count('cgroup_subsys_on_dfl(cpuset_cgrp_subsys)')
    # keep v1 semantics in validate_change() and cpuset_can_attach(), and in css_online/bind
    keep = [
        ('''	if (!cgroup_subsys_on_dfl(cpuset_cgrp_subsys) &&
	    !is_cpuset_subset(trial, par))''', 'KEEP1'),
        ('''	if (!cgroup_subsys_on_dfl(cpuset_cgrp_subsys) &&
	    (cpumask_empty(cs->cpus_allowed) || nodes_empty(cs->mems_allowed)))''', 'KEEP2'),
    ]
    for t, k in keep:
        assert s.count(t) == 1, k
        s = s.replace(t, k)
    reps = [
        ('''		if (cgroup_subsys_on_dfl(cpuset_cgrp_subsys) &&
		    cpumask_empty(new_cpus))''', '''		if (is_in_v2_mode() &&
		    cpumask_empty(new_cpus))'''),
        ('''		if (cgroup_subsys_on_dfl(cpuset_cgrp_subsys) &&
		    nodes_empty(*new_mems))''', '''		if (is_in_v2_mode() &&
		    nodes_empty(*new_mems))'''),
        ('''		WARN_ON(!cgroup_subsys_on_dfl(cpuset_cgrp_subsys) &&
			!cpumask_equal(cp->cpus_allowed, cp->effective_cpus));''',
         '''		WARN_ON(!is_in_v2_mode() &&
			!cpumask_equal(cp->cpus_allowed, cp->effective_cpus));'''),
        ('''		WARN_ON(!cgroup_subsys_on_dfl(cpuset_cgrp_subsys) &&
			!nodes_equal(cp->mems_allowed, cp->effective_mems));''',
         '''		WARN_ON(!is_in_v2_mode() &&
			!nodes_equal(cp->mems_allowed, cp->effective_mems));'''),
        ('''	if (cgroup_subsys_on_dfl(cpuset_cgrp_subsys))
		hotplug_update_tasks(cs, &new_cpus, &new_mems,''', '''	if (is_in_v2_mode())
		hotplug_update_tasks(cs, &new_cpus, &new_mems,'''),
        ('	bool on_dfl = cgroup_subsys_on_dfl(cpuset_cgrp_subsys);', '	bool on_dfl = is_in_v2_mode();'),
    ]
    for old, new in reps:
        if s.count(old) != 1:
            print('cpuset_v2: anchor not found:', old.splitlines()[0].strip(), '...', s.count(old))
            raise SystemExit(1)
        s = s.replace(old, new)
    for t, k in keep:
        s = s.replace(k, t)
    open(cs, 'w').write(s)
    print('cpuset_v2: patched kernel/cpuset.c; dfl checks left:', s.count('cgroup_subsys_on_dfl(cpuset_cgrp_subsys)'), 'of', n0)

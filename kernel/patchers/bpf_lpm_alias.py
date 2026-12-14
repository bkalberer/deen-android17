"""Accept BPF_MAP_TYPE_LPM_TRIE (upstream 4.11, enum value 11) on deen 4.9 as a plain hash map.
Android 17 netd.o declares local_net_access_map and local_net_uid_host_allowlist_map as LPM tries
(BPF_F_NO_PREALLOC, 1000 entries); without them system_server aborts ('Cannot open local_net_access
map'). Only userspace (system_server/netd) uses them on 4.9 - the 4.9 program variants don't - so
exact-match hash semantics are enough to boot. Needs bpf_lru_alias.py (enum values 9 and 10) first."""
import os
K = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/')


def patch(rel, pairs, marker):
    p = K + rel
    s = open(p).read()
    if marker in s:
        print('bpf_lpm_alias: %s already patched' % rel)
        return
    for old, new in pairs:
        assert s.count(old) == 1, (rel, old[:60], s.count(old))
        s = s.replace(old, new)
    open(p, 'w').write(s)
    print('bpf_lpm_alias: patched', rel)


patch('include/uapi/linux/bpf.h', [(
    '''	BPF_MAP_TYPE_LRU_PERCPU_HASH,
};''', '''	BPF_MAP_TYPE_LRU_PERCPU_HASH,
	BPF_MAP_TYPE_LPM_TRIE,
};''')], 'BPF_MAP_TYPE_LPM_TRIE')

patch('kernel/bpf/hashtab.c', [
    ('''	bpf_register_map_type(&htab_lru_type);
''', '''	bpf_register_map_type(&htab_lru_type);
	bpf_register_map_type(&htab_lpm_type);
'''),
    ('''static int __init register_htab_map(void)''', '''/* deen: LPM tries accepted as exact-match hash maps (userspace-only users on 4.9) */
static struct bpf_map_type_list htab_lpm_type __read_mostly = {
	.ops = &htab_ops,
	.type = BPF_MAP_TYPE_LPM_TRIE,
};

static int __init register_htab_map(void)'''),
], 'htab_lpm_type')

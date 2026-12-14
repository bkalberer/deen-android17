"""Accept BPF_MAP_TYPE_LRU_HASH (upstream 4.10; LRU_PERCPU only gets its enum value) on deen 4.9 as plain hash maps.
Android 17 netd.o declares two small LRU caches (local_net_note_op_cache_map,
loopback_access_cache_map, 100 entries each) and libbpf fails the whole object with EINVAL.
Without the LRU list the map behaves like a hash map: identical until it is full, then inserts
fail with E2BIG instead of evicting the oldest entry (acceptable for these caches)."""
import os
K = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/')


def patch(rel, pairs, marker):
    p = K + rel
    s = open(p).read()
    if marker in s:
        print('bpf_lru_alias: %s already patched' % rel)
        return
    for old, new in pairs:
        assert s.count(old) == 1, (rel, old[:60], s.count(old))
        s = s.replace(old, new)
    open(p, 'w').write(s)
    print('bpf_lru_alias: patched', rel)


patch('include/uapi/linux/bpf.h', [(
    '''	BPF_MAP_TYPE_CGROUP_ARRAY,
};''', '''	BPF_MAP_TYPE_CGROUP_ARRAY,
	BPF_MAP_TYPE_LRU_HASH,
	BPF_MAP_TYPE_LRU_PERCPU_HASH,
};''')], 'BPF_MAP_TYPE_LRU_HASH')

patch('kernel/bpf/hashtab.c', [
    ('''static int __init register_htab_map(void)
{
	bpf_register_map_type(&htab_type);
	bpf_register_map_type(&htab_percpu_type);''', '''/* deen: LRU hash types accepted as plain (non-evicting) hash maps */
static struct bpf_map_type_list htab_lru_type __read_mostly = {
	.ops = &htab_ops,
	.type = BPF_MAP_TYPE_LRU_HASH,
};

static int __init register_htab_map(void)
{
	bpf_register_map_type(&htab_type);
	bpf_register_map_type(&htab_percpu_type);
	bpf_register_map_type(&htab_lru_type);
'''),
], 'htab_lru_type')

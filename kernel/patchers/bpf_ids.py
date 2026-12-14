"""Backport the BPF object-ID API (upstream 4.13: dc4bb0e23561, f3f1c054c288, 34ad5580f8f9,
b16d9aa4c2b9, bd5f5f4ecb78, 1e2709769086; open_flags from 4.15 6e71b04a8224) to deen 4.9.
Android 17 netbpfload calls BPF_PROG_GET_NEXT_ID at startup and exits on EINVAL; libbpf_android
reads map key/value sizes via BPF_OBJ_GET_INFO_BY_FD.
Adds: prog/map ids (idr), PROG/MAP_GET_NEXT_ID, PROG/MAP_GET_FD_BY_ID, OBJ_GET_INFO_BY_FD
(prog info: type + id only, no tag/insn dump; map info: full 4.13 layout).
Locks are irqsave: bpf_prog_put()/bpf_map_put() run from softirq/RCU contexts."""
import os
K = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/')


def patch(rel, pairs, marker):
    p = K + rel
    s = open(p).read()
    if marker in s:
        print('bpf_ids: %s already patched' % rel)
        return
    for old, new in pairs:
        assert s.count(old) == 1, (rel, old[:60], s.count(old))
        s = s.replace(old, new)
    open(p, 'w').write(s)
    print('bpf_ids: patched', rel)


patch('include/uapi/linux/bpf.h', [
    ('''	BPF_PROG_ATTACH,
	BPF_PROG_DETACH,
};''', '''	BPF_PROG_ATTACH,
	BPF_PROG_DETACH,
	BPF_PROG_TEST_RUN,
	BPF_PROG_GET_NEXT_ID,
	BPF_MAP_GET_NEXT_ID,
	BPF_PROG_GET_FD_BY_ID,
	BPF_MAP_GET_FD_BY_ID,
	BPF_OBJ_GET_INFO_BY_FD,
};'''),
    ('''		__u32		attach_type;
		__u32		attach_flags;
	};
} __attribute__((aligned(8)));''', '''		__u32		attach_type;
		__u32		attach_flags;
	};

	struct { /* anonymous struct used by BPF_*_GET_*_ID (deen backport) */
		union {
			__u32		start_id;
			__u32		prog_id;
			__u32		map_id;
		};
		__u32		next_id;
		__u32		open_flags;
	};

	struct { /* anonymous struct used by BPF_OBJ_GET_INFO_BY_FD */
		__u32		bpf_fd;
		__u32		info_len;
		__aligned_u64	info;
	} info;
} __attribute__((aligned(8)));'''),
    ('''/* integer value in 'imm' field of BPF_CALL instruction selects which helper''',
     '''#ifndef BPF_TAG_SIZE
#define BPF_TAG_SIZE	8
#endif

struct bpf_prog_info {
	__u32 type;
	__u32 id;
	__u8  tag[BPF_TAG_SIZE];
	__u32 jited_prog_len;
	__u32 xlated_prog_len;
	__aligned_u64 jited_prog_insns;
	__aligned_u64 xlated_prog_insns;
} __attribute__((aligned(8)));

struct bpf_map_info {
	__u32 type;
	__u32 id;
	__u32 key_size;
	__u32 value_size;
	__u32 max_entries;
	__u32 map_flags;
} __attribute__((aligned(8)));

/* integer value in 'imm' field of BPF_CALL instruction selects which helper'''),
], 'BPF_OBJ_GET_INFO_BY_FD')

patch('include/linux/bpf.h', [
    ('''	u32 map_flags;
	u32 pages;
	bool unpriv_array;''', '''	u32 map_flags;
	u32 pages;
	u32 id;		/* deen: object id backport */
	bool unpriv_array;'''),
    ('''	atomic_t refcnt;
	u32 used_map_cnt;
	u32 max_ctx_offset;''', '''	atomic_t refcnt;
	u32 used_map_cnt;
	u32 max_ctx_offset;
	u32 id;		/* deen: object id backport */'''),
], 'object id backport')

SYS = 'kernel/bpf/syscall.c'
patch(SYS, [
    ('#include <linux/version.h>\n', '''#include <linux/version.h>
#include <linux/idr.h>
'''),
    ('''DEFINE_PER_CPU(int, bpf_prog_active);
''', '''DEFINE_PER_CPU(int, bpf_prog_active);

/* deen: BPF object ids (upstream 4.13) */
static DEFINE_IDR(prog_idr);
static DEFINE_SPINLOCK(prog_idr_lock);
static DEFINE_IDR(map_idr);
static DEFINE_SPINLOCK(map_idr_lock);

static int deen_check_uarg_tail_zero(void __user *uaddr, size_t expected_size,
				     size_t actual_size)
{
	unsigned char __user *addr, *end;
	unsigned char val;
	int err;

	if (unlikely(actual_size > PAGE_SIZE))
		return -E2BIG;
	if (unlikely(!access_ok(VERIFY_READ, uaddr, actual_size)))
		return -EFAULT;
	if (actual_size <= expected_size)
		return 0;
	addr = uaddr + expected_size;
	end = uaddr + actual_size;
	for (; addr < end; addr++) {
		err = get_user(val, addr);
		if (err)
			return err;
		if (val)
			return -E2BIG;
	}
	return 0;
}

static int bpf_map_alloc_id(struct bpf_map *map)
{
	unsigned long flags;
	int id;

	idr_preload(GFP_KERNEL);
	spin_lock_irqsave(&map_idr_lock, flags);
	id = idr_alloc_cyclic(&map_idr, map, 1, INT_MAX, GFP_ATOMIC);
	if (id > 0)
		map->id = id;
	spin_unlock_irqrestore(&map_idr_lock, flags);
	idr_preload_end();

	if (WARN_ON_ONCE(!id))
		return -ENOSPC;
	return id > 0 ? 0 : id;
}

static void bpf_map_free_id(struct bpf_map *map, bool do_idr_lock)
{
	unsigned long flags = 0;

	if (!map->id)
		return;
	if (do_idr_lock)
		spin_lock_irqsave(&map_idr_lock, flags);
	idr_remove(&map_idr, map->id);
	map->id = 0;
	if (do_idr_lock)
		spin_unlock_irqrestore(&map_idr_lock, flags);
}

static int bpf_prog_alloc_id(struct bpf_prog *prog)
{
	unsigned long flags;
	int id;

	idr_preload(GFP_KERNEL);
	spin_lock_irqsave(&prog_idr_lock, flags);
	id = idr_alloc_cyclic(&prog_idr, prog, 1, INT_MAX, GFP_ATOMIC);
	if (id > 0)
		prog->aux->id = id;
	spin_unlock_irqrestore(&prog_idr_lock, flags);
	idr_preload_end();

	if (WARN_ON_ONCE(!id))
		return -ENOSPC;
	return id > 0 ? 0 : id;
}

static void bpf_prog_free_id(struct bpf_prog *prog, bool do_idr_lock)
{
	unsigned long flags = 0;

	if (!prog->aux->id)
		return;
	if (do_idr_lock)
		spin_lock_irqsave(&prog_idr_lock, flags);
	idr_remove(&prog_idr, prog->aux->id);
	prog->aux->id = 0;
	if (do_idr_lock)
		spin_unlock_irqrestore(&prog_idr_lock, flags);
}
'''),
    # map put frees the id first
    ('''void bpf_map_put(struct bpf_map *map)
{
	if (atomic_dec_and_test(&map->refcnt)) {
		INIT_WORK(&map->work, bpf_map_free_deferred);
		schedule_work(&map->work);
	}
}''', '''static void __bpf_map_put(struct bpf_map *map, bool do_idr_lock)
{
	if (atomic_dec_and_test(&map->refcnt)) {
		/* bpf_map_free_id() must be called first */
		bpf_map_free_id(map, do_idr_lock);
		INIT_WORK(&map->work, bpf_map_free_deferred);
		schedule_work(&map->work);
	}
}

void bpf_map_put(struct bpf_map *map)
{
	__bpf_map_put(map, true);
}'''),
    # map_create: allocate id before the fd
    ('''	err = bpf_map_charge_memlock(map);
	if (err)
		goto free_map_sec;

	err = bpf_map_new_fd(map, f_flags);
	if (err < 0)
		/* failed to allocate fd */
		goto free_map;

	return err;
''', '''	err = bpf_map_charge_memlock(map);
	if (err)
		goto free_map_sec;

	err = bpf_map_alloc_id(map);
	if (err)
		goto free_map;

	err = bpf_map_new_fd(map, f_flags);
	if (err < 0) {
		/* failed to allocate fd; put frees id, memlock and map */
		bpf_map_put(map);
		return err;
	}

	return err;
'''),
    ('''void bpf_prog_put(struct bpf_prog *prog)
{
	if (atomic_dec_and_test(&prog->aux->refcnt))
		call_rcu(&prog->aux->rcu, __bpf_prog_put_rcu);
}''', '''static void __bpf_prog_put(struct bpf_prog *prog, bool do_idr_lock)
{
	if (atomic_dec_and_test(&prog->aux->refcnt)) {
		/* bpf_prog_free_id() must be called first */
		bpf_prog_free_id(prog, do_idr_lock);
		call_rcu(&prog->aux->rcu, __bpf_prog_put_rcu);
	}
}

void bpf_prog_put(struct bpf_prog *prog)
{
	__bpf_prog_put(prog, true);
}'''),
    ('''	prog = bpf_prog_select_runtime(prog, &err);
	if (err < 0)
		goto free_used_maps;

	err = bpf_prog_new_fd(prog);
	if (err < 0)
		/* failed to allocate fd */
		goto free_used_maps;

	return err;
''', '''	prog = bpf_prog_select_runtime(prog, &err);
	if (err < 0)
		goto free_used_maps;

	err = bpf_prog_alloc_id(prog);
	if (err)
		goto free_used_maps;

	err = bpf_prog_new_fd(prog);
	if (err < 0) {
		/* failed to allocate fd; put frees id, maps and prog via RCU */
		bpf_prog_put(prog);
		return err;
	}

	return err;
'''),
    # new commands, placed right before the syscall entry
    ('''SYSCALL_DEFINE3(bpf, int, cmd, union bpf_attr __user *, uattr, unsigned int, size)''',
     '''#define BPF_OBJ_GET_NEXT_ID_LAST_FIELD next_id

static int bpf_obj_get_next_id(const union bpf_attr *attr,
			       union bpf_attr __user *uattr,
			       struct idr *idr, spinlock_t *lock)
{
	u32 next_id = attr->start_id;
	unsigned long flags;
	int err = 0;

	if (CHECK_ATTR(BPF_OBJ_GET_NEXT_ID) || next_id >= INT_MAX)
		return -EINVAL;
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;

	next_id++;
	spin_lock_irqsave(lock, flags);
	if (!idr_get_next(idr, &next_id))
		err = -ENOENT;
	spin_unlock_irqrestore(lock, flags);

	if (!err)
		err = put_user(next_id, &uattr->next_id);
	return err;
}

static struct bpf_prog *bpf_prog_inc_not_zero(struct bpf_prog *prog)
{
	int refold;

	refold = __atomic_add_unless(&prog->aux->refcnt, 1, 0);
	if (refold >= BPF_MAX_REFCNT) {
		__bpf_prog_put(prog, false);
		return ERR_PTR(-EBUSY);
	}
	if (!refold)
		return ERR_PTR(-ENOENT);
	return prog;
}

static struct bpf_map *bpf_map_inc_not_zero(struct bpf_map *map, bool uref)
{
	int refold;

	refold = __atomic_add_unless(&map->refcnt, 1, 0);
	if (refold >= BPF_MAX_REFCNT) {
		__bpf_map_put(map, false);
		return ERR_PTR(-EBUSY);
	}
	if (!refold)
		return ERR_PTR(-ENOENT);
	if (uref)
		atomic_inc(&map->usercnt);
	return map;
}

#define BPF_PROG_GET_FD_BY_ID_LAST_FIELD prog_id

static int bpf_prog_get_fd_by_id(const union bpf_attr *attr)
{
	struct bpf_prog *prog;
	u32 id = attr->prog_id;
	unsigned long flags;
	int fd;

	if (CHECK_ATTR(BPF_PROG_GET_FD_BY_ID))
		return -EINVAL;
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;

	spin_lock_irqsave(&prog_idr_lock, flags);
	prog = idr_find(&prog_idr, id);
	if (prog)
		prog = bpf_prog_inc_not_zero(prog);
	else
		prog = ERR_PTR(-ENOENT);
	spin_unlock_irqrestore(&prog_idr_lock, flags);

	if (IS_ERR(prog))
		return PTR_ERR(prog);

	fd = bpf_prog_new_fd(prog);
	if (fd < 0)
		bpf_prog_put(prog);
	return fd;
}

#define BPF_MAP_GET_FD_BY_ID_LAST_FIELD open_flags

static int bpf_map_get_fd_by_id(const union bpf_attr *attr)
{
	struct bpf_map *map;
	u32 id = attr->map_id;
	unsigned long flags;
	int f_flags;
	int fd;

	if (CHECK_ATTR(BPF_MAP_GET_FD_BY_ID) ||
	    attr->open_flags & ~BPF_OBJ_FLAG_MASK)
		return -EINVAL;
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;

	f_flags = bpf_get_file_flag(attr->open_flags);
	if (f_flags < 0)
		return f_flags;

	spin_lock_irqsave(&map_idr_lock, flags);
	map = idr_find(&map_idr, id);
	if (map)
		map = bpf_map_inc_not_zero(map, true);
	else
		map = ERR_PTR(-ENOENT);
	spin_unlock_irqrestore(&map_idr_lock, flags);

	if (IS_ERR(map))
		return PTR_ERR(map);

	fd = bpf_map_new_fd(map, f_flags);
	if (fd < 0)
		bpf_map_put_with_uref(map);
	return fd;
}

static int bpf_prog_get_info_by_fd(struct bpf_prog *prog,
				   const union bpf_attr *attr,
				   union bpf_attr __user *uattr)
{
	struct bpf_prog_info __user *uinfo = u64_to_ptr(attr->info.info);
	struct bpf_prog_info info = {};
	u32 info_len = attr->info.info_len;
	int err;

	err = deen_check_uarg_tail_zero(uinfo, sizeof(info), info_len);
	if (err)
		return err;
	info_len = min_t(u32, sizeof(info), info_len);

	if (copy_from_user(&info, uinfo, info_len))
		return -EFAULT;

	info.type = prog->type;
	info.id = prog->aux->id;
	/* no prog tag or instruction dump on this kernel */
	memset(info.tag, 0, sizeof(info.tag));
	info.jited_prog_len = 0;
	info.xlated_prog_len = 0;

	if (copy_to_user(uinfo, &info, info_len) ||
	    put_user(info_len, &uattr->info.info_len))
		return -EFAULT;
	return 0;
}

static int bpf_map_get_info_by_fd(struct bpf_map *map,
				  const union bpf_attr *attr,
				  union bpf_attr __user *uattr)
{
	struct bpf_map_info __user *uinfo = u64_to_ptr(attr->info.info);
	struct bpf_map_info info = {};
	u32 info_len = attr->info.info_len;
	int err;

	err = deen_check_uarg_tail_zero(uinfo, sizeof(info), info_len);
	if (err)
		return err;
	info_len = min_t(u32, sizeof(info), info_len);

	info.type = map->map_type;
	info.id = map->id;
	info.key_size = map->key_size;
	info.value_size = map->value_size;
	info.max_entries = map->max_entries;
	info.map_flags = map->map_flags;

	if (copy_to_user(uinfo, &info, info_len) ||
	    put_user(info_len, &uattr->info.info_len))
		return -EFAULT;
	return 0;
}

#define BPF_OBJ_GET_INFO_BY_FD_LAST_FIELD info.info

static int bpf_obj_get_info_by_fd(const union bpf_attr *attr,
				  union bpf_attr __user *uattr)
{
	int ufd = attr->info.bpf_fd;
	struct fd f;
	int err;

	if (CHECK_ATTR(BPF_OBJ_GET_INFO_BY_FD))
		return -EINVAL;

	f = fdget(ufd);
	if (!f.file)
		return -EBADFD;

	if (f.file->f_op == &bpf_prog_fops)
		err = bpf_prog_get_info_by_fd(f.file->private_data, attr, uattr);
	else if (f.file->f_op == &bpf_map_fops)
		err = bpf_map_get_info_by_fd(f.file->private_data, attr, uattr);
	else
		err = -EINVAL;

	fdput(f);
	return err;
}

SYSCALL_DEFINE3(bpf, int, cmd, union bpf_attr __user *, uattr, unsigned int, size)'''),
    ('''#endif

	default:
		err = -EINVAL;
		break;
	}

	return err;
}''', '''#endif
	case BPF_PROG_GET_NEXT_ID:
		err = bpf_obj_get_next_id(&attr, uattr,
					  &prog_idr, &prog_idr_lock);
		break;
	case BPF_MAP_GET_NEXT_ID:
		err = bpf_obj_get_next_id(&attr, uattr,
					  &map_idr, &map_idr_lock);
		break;
	case BPF_PROG_GET_FD_BY_ID:
		err = bpf_prog_get_fd_by_id(&attr);
		break;
	case BPF_MAP_GET_FD_BY_ID:
		err = bpf_map_get_fd_by_id(&attr);
		break;
	case BPF_OBJ_GET_INFO_BY_FD:
		err = bpf_obj_get_info_by_fd(&attr, uattr);
		break;

	default:
		err = -EINVAL;
		break;
	}

	return err;
}'''),
], 'prog_idr')

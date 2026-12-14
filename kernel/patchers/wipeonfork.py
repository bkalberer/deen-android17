"""Backport MADV_WIPEONFORK / MADV_KEEPONFORK (upstream 4.14, d2cd9ede6e19) to the deen 4.9 tree.
Android 17 bionic madvise()s its arc4random state with MADV_WIPEONFORK and aborts on EINVAL, so
without this every process (init included) dies before main: exit 127, no log.
VM_WIPEONFORK uses 0x00800000 (free here; upstream's 0x02000000 is VM_ARCH_2 = x86 MPX in 4.9)."""
import os
K = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/')


def patch(rel, pairs):
    p = K + rel
    s = open(p).read()
    if 'WIPEONFORK' in s:
        print('wipeonfork: %s already patched' % rel)
        return
    for old, new in pairs:
        assert s.count(old) == 1, (rel, old)
        s = s.replace(old, new)
    open(p, 'w').write(s)
    print('wipeonfork: patched', rel)


patch('include/linux/mm.h', [(
    '#define VM_HUGETLB	0x00400000	/* Huge TLB Page VM */\n',
    '#define VM_HUGETLB	0x00400000	/* Huge TLB Page VM */\n'
    '#define VM_WIPEONFORK	0x00800000	/* Wipe VMA contents in child. */\n')])

patch('include/uapi/asm-generic/mman-common.h', [(
    '#define MADV_DODUMP	17		/* Clear the MADV_DONTDUMP flag */\n',
    '#define MADV_DODUMP	17		/* Clear the MADV_DONTDUMP flag */\n\n'
    '#define MADV_WIPEONFORK 18		/* Zero memory on fork, child only */\n'
    '#define MADV_KEEPONFORK 19		/* Undo MADV_WIPEONFORK */\n')])

patch('mm/madvise.c', [(
    '''		new_flags &= ~VM_DONTDUMP;
		break;
''', '''		new_flags &= ~VM_DONTDUMP;
		break;
	case MADV_WIPEONFORK:
		/* MADV_WIPEONFORK is only supported on anonymous memory. */
		if (vma->vm_file || vma->vm_flags & VM_SHARED) {
			error = -EINVAL;
			goto out;
		}
		new_flags |= VM_WIPEONFORK;
		break;
	case MADV_KEEPONFORK:
		new_flags &= ~VM_WIPEONFORK;
		break;
'''), (
    '''	case MADV_DONTDUMP:
	case MADV_DODUMP:
		return true;''', '''	case MADV_DONTDUMP:
	case MADV_DODUMP:
	case MADV_WIPEONFORK:
	case MADV_KEEPONFORK:
		return true;''')])

patch('kernel/fork.c', [(
    '''		if (anon_vma_fork(tmp, mpnt))
			goto fail_nomem_anon_vma_fork;''', '''		if (tmp->vm_flags & VM_WIPEONFORK) {
			/* VM_WIPEONFORK gets a clean slate in the child. */
			tmp->anon_vma = NULL;
			if (anon_vma_prepare(tmp))
				goto fail_nomem_anon_vma_fork;
		} else if (anon_vma_fork(tmp, mpnt))
			goto fail_nomem_anon_vma_fork;'''), (
    '''		retval = copy_page_range(mm, oldmm, mpnt);
''', '''		if (!(tmp->vm_flags & VM_WIPEONFORK))
			retval = copy_page_range(mm, oldmm, mpnt);
''')])

patch('fs/proc/task_mmu.c', [(
    '		[ilog2(VM_DONTDUMP)]	= "dd",\n',
    '		[ilog2(VM_DONTDUMP)]	= "dd",\n'
    '		[ilog2(VM_WIPEONFORK)]	= "wf",\n')])

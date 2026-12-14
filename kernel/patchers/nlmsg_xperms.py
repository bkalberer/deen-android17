"""Android 16+/17 policies carry netlink 'nlmsg' extended-permission rules (xperms.specified ==
AVTAB_XPERMS_NLMSG == 3, upstream 6.13). libsepol still writes them when compiling for policy
version 30, in the normal layout (specified, driver, 8 x u32). The Android 4.9 kernel's Android-M
compat hack treats any version-30 xperm whose specified byte is not 1/2 as an M-format item
(no driver byte), reads one byte short and misparses the rest of the avtab
("avtab: invalid type or class" -> init cannot load policy).
Fix: read NLMSG items in the normal layout and drop them (4.9 cannot enforce nlmsg xperms;
netlink checks fall back to the class permissions, as before)."""
import os
p = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/security/selinux/ss/avtab.c')
s = open(p).read()
if 'AVTAB_XPERMS_NLMSG' in s:
    print('nlmsg_xperms: already patched'); raise SystemExit
old = '''		if (avtab_android_m_compat ||
			    ((xperms.specified != AVTAB_XPERMS_IOCTLFUNCTION) &&
			    (xperms.specified != AVTAB_XPERMS_IOCTLDRIVER) &&
			    (vers == POLICYDB_VERSION_XPERMS_IOCTL))) {'''
new = '''		if (avtab_android_m_compat ||
			    ((xperms.specified != AVTAB_XPERMS_IOCTLFUNCTION) &&
			    (xperms.specified != AVTAB_XPERMS_IOCTLDRIVER) &&
			    (xperms.specified != AVTAB_XPERMS_NLMSG) &&
			    (vers == POLICYDB_VERSION_XPERMS_IOCTL))) {'''
assert s.count(old) == 1
s = s.replace(old, new)
old2 = '''		for (i = 0; i < ARRAY_SIZE(xperms.perms.p); i++)
			xperms.perms.p[i] = le32_to_cpu(buf32[i]);
		datum.u.xperms = &xperms;'''
new2 = '''		for (i = 0; i < ARRAY_SIZE(xperms.perms.p); i++)
			xperms.perms.p[i] = le32_to_cpu(buf32[i]);
		if (xperms.specified == AVTAB_XPERMS_NLMSG)
			return 0;	/* not enforceable on 4.9: skip */
		datum.u.xperms = &xperms;'''
assert s.count(old2) == 1
s = s.replace(old2, new2)
open(p, 'w').write(s)

h = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/security/selinux/ss/avtab.h')
t = open(h).read()
if 'AVTAB_XPERMS_NLMSG' not in t:
    a = '#define AVTAB_XPERMS_IOCTLDRIVER	0x02\n'
    assert t.count(a) == 1
    t = t.replace(a, a + '#define AVTAB_XPERMS_NLMSG		0x03	/* Android 16+ policies; dropped on read */\n')
    open(h, 'w').write(t)
print('nlmsg_xperms: patched')

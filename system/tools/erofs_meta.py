"""Read owner/mode/xattrs of every file in an EROFS image (paths from an extracted tree) and
write a debugfs command file that applies them to an ext4 image built from that tree.
usage: erofs_meta.py IMAGE EXTRACTED_ROOT DUMP_EROFS OUTDIR
OUTDIR gets cmds (debugfs -f) and x/<n> value files."""
import os, re, struct, subprocess, sys

img, root, dump, out = sys.argv[1:5]
os.makedirs(out + '/x', exist_ok=True)
d = open(img, 'rb').read()
sb = 1024
assert struct.unpack_from('<I', d, sb)[0] == 0xE0F5E1E2
bits = d[sb + 12]; BS = 1 << bits
meta, xblk = struct.unpack_from('<II', d, sb + 40)
PFX = {1: 'user.', 4: 'trusted.', 6: 'security.'}


def entry(off):
    nlen, idx, vsz = struct.unpack_from('<BBH', d, off)
    assert idx in PFX, 'xattr index %d' % idx
    name = PFX[idx] + d[off + 4:off + 4 + nlen].decode()
    val = d[off + 4 + nlen:off + 4 + nlen + vsz]
    return name, val, (4 + nlen + vsz + 3) & ~3


def xattrs(nid):
    io = meta * BS + nid * 32
    fmt, icount = struct.unpack_from('<HH', d, io)
    isz = 64 if fmt & 1 else 32
    res = []
    if not icount:
        return res
    xsz = 12 + (icount - 1) * 4
    h = io + isz
    shared = d[h + 4]
    p = h + 12
    for i in range(shared):
        sid = struct.unpack_from('<I', d, p)[0]; p += 4
        res.append(entry(xblk * BS + sid * 4)[:2])
    end = h + xsz
    while p < end:
        n, v, l = entry(p); res.append((n, v)); p += l
    return res


paths = ['/']
for dp, dn, fn in os.walk(root):
    rel = '/' + os.path.relpath(dp, root).replace('\\', '/')
    rel = '/' if rel == '/.' else rel
    for n in sorted(dn + fn):
        paths.append((rel.rstrip('/') + '/' + n))
cmds = []; k = 0; labels = {}
for p in paths:
    info = subprocess.run([dump, '--path=' + p, img], capture_output=True, text=True).stdout
    nid = int(re.search(r'NID: (\d+)', info).group(1))
    uid, gid, mode = re.search(r'Uid: (\d+)\s+Gid: (\d+)\s+Access: (\d+)/', info).groups()
    ext = p if p != '/' else '/'
    islnk = os.path.islink(root + p)
    cmds.append('sif "%s" uid %s' % (ext, uid))
    cmds.append('sif "%s" gid %s' % (ext, gid))
    if not islnk:
        typ = 0o040000 if os.path.isdir(root + p) else 0o100000
        cmds.append('sif "%s" mode 0%o' % (ext, typ | int(mode, 8)))
    for n, v in xattrs(nid):
        k += 1; f = '%s/x/%d' % (out, k)
        open(f, 'wb').write(v)
        cmds.append('ea_set -f %s "%s" %s' % (f, ext, n))
        if n == 'security.selinux':
            labels[v.rstrip(b'\0').decode()] = labels.get(v.rstrip(b'\0').decode(), 0) + 1
        elif n != 'security.selinux':
            print('xattr', p, n, v.hex())
open(out + '/cmds', 'w').write('\n'.join(cmds) + '\n')
print(len(paths), 'paths;', 'labels:', labels)

"""Rebuild an Android ext4 system image at a smaller size without root.
The stock GSI image has no free inodes, so resize2fs cannot drop its last block group; instead copy
every file into a fresh ext4 (more inodes, kernel-4.9-safe features) and restore owner, mode and
xattrs (SELinux labels, capabilities) inode by inode.
Usage: gsirebuild.py <src.img> <workdir> <out.img> <blocks>
Tools: e2fsprogs debugfs / mke2fs / e2fsck only."""
import os, re, subprocess, sys, shutil, hashlib

src, work, out, blocks = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
DEBUGFS, MKE2FS = 'debugfs', 'mke2fs'
os.makedirs(work, exist_ok=True)


def dfs(img, cmds, write=False):
    """run debugfs commands; return list of per-command outputs"""
    cf = os.path.join(work, 'cmds.txt')
    with open(cf, 'w') as f:
        f.write('\n'.join(cmds) + '\n')
    args = [DEBUGFS] + (['-w'] if write else []) + ['-f', cf, img]
    r = subprocess.run(args, capture_output=True)
    txt = r.stdout.decode('utf-8', 'surrogateescape')
    parts = re.split(r'^debugfs: .*$', txt, flags=re.M)
    return parts[1:], r.stderr.decode('utf-8', 'replace')


def q(p):
    assert '"' not in p and '\n' not in p, p
    return '"' + p + '"'


# 1. walk the source tree with ls -p (ino/mode/uid/gid/name)
entries = {'/': None}
dirs = ['/']
while dirs:
    outs, _ = dfs(src, ['ls -p ' + q(d) for d in dirs])
    nxt = []
    for d, o in zip(dirs, outs):
        for line in o.splitlines():
            m = re.match(r'^/(\d+)/(\d+)/(\d+)/(\d+)/([^/]*)/(\d*)/$', line)
            if not m or m[1] == '0' or m[5] == '':     # unused dirent slots (lost+found)
                continue
            ino, mode, uid, gid, name = int(m[1]), int(m[2], 8), int(m[3]), int(m[4]), m[5]
            if name in ('.', '..'):
                if d == '/' and name == '.':
                    entries['/'] = (ino, mode, uid, gid)
                continue
            p = (d.rstrip('/') + '/' + name)
            entries[p] = (ino, mode, uid, gid)
            if (mode & 0o170000) == 0o040000:
                nxt.append(p)
    dirs = nxt
print('entries', len(entries))
inos = {}
for p, e in entries.items():
    inos.setdefault(e[0], []).append(p)
hard = {i: ps for i, ps in inos.items() if len(ps) > 1}
print('inodes', len(inos), 'hardlinked inodes', len(hard))
assert not hard, list(hard.items())[:5]

# 2. xattrs: names via ea_list, raw values via ea_get -f
valdir = os.path.join(work, 'ea')
shutil.rmtree(valdir, ignore_errors=True); os.makedirs(valdir)
paths = sorted(entries)
outs, _ = dfs(src, ['ea_list ' + q(p) for p in paths])
need = []
for p, o in zip(paths, outs):
    for line in o.splitlines():
        m = re.match(r'^\s+(\S+) \(\d+\)', line)
        if m:
            need.append((p, m[1]))
print('xattrs', len(need))
gets = []
for k, (p, n) in enumerate(need):
    gets.append('ea_get -f %s %s %s' % (os.path.join(valdir, str(k)), q(p), n))
dfs(src, gets)
xattrs = {}
for k, (p, n) in enumerate(need):
    v = open(os.path.join(valdir, str(k)), 'rb').read()
    xattrs.setdefault(p, []).append((n, v))
names = {}
for lst in xattrs.values():
    for n, _ in lst:
        names[n] = names.get(n, 0) + 1
print('xattr names', names)

# 3. dump files
root = os.path.join(work, 'root')
shutil.rmtree(root, ignore_errors=True); os.makedirs(root)
top = [p for p in entries if p != '/' and p.count('/') == 1]
dfs(src, ['rdump %s %s' % (q(p), root) for p in top])
for dp, dn, fn in os.walk(root):
    for d in dn:
        fp = os.path.join(dp, d)
        if not os.path.islink(fp):
            os.chmod(fp, 0o755)
    for f in fn:
        fp = os.path.join(dp, f)
        if not os.path.islink(fp):
            os.chmod(fp, 0o644)
have = set()
for dp, dn, fn in os.walk(root):
    for x in dn + fn:
        have.add('/' + os.path.relpath(os.path.join(dp, x), root))
want = set(entries) - {'/'}
print('dumped', len(have), 'expected', len(want), 'missing', sorted(want - have)[:10], 'extra', sorted(have - want)[:10])
assert want == have

# 4. fresh filesystem (no journal / csum / 64bit / orphan_file: same family as the GSI, 4.9-safe)
if os.path.exists(out):
    os.remove(out)
r = subprocess.run([MKE2FS, '-q', '-t', 'ext4', '-b', '4096', '-I', '256', '-N', str(len(entries) + 512),
                    '-m', '0', '-L', '/', '-M', '/',
                    '-O', '^has_journal,^metadata_csum,^metadata_csum_seed,^64bit,^orphan_file,^resize_inode,^huge_file',
                    '-E', 'root_owner=0:0',
                    '-d', root, out, str(blocks)], capture_output=True, text=True)
print('mke2fs', r.returncode, r.stdout[-400:], r.stderr[-800:])
assert r.returncode == 0

# 5. restore metadata
cmds = []
for p in paths:
    ino, mode, uid, gid = entries[p]
    cmds += ['sif %s mode 0%o' % (q(p), mode), 'sif %s uid %d' % (q(p), uid), 'sif %s gid %d' % (q(p), gid)]
    for k, (pp, n) in enumerate(need):
        pass
for k, (p, n) in enumerate(need):
    cmds.append('ea_set -f %s %s %s' % (os.path.join(valdir, str(k)), q(p), n))
_, err = dfs(out, cmds, write=True)
bad = [l for l in err.splitlines() if l.strip() and 'debugfs 1.' not in l]
print('restore errors', len(bad), bad[:5])
print('done', out)

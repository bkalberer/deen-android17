"""Compare two ext4 images entry by entry: mode/uid/gid, xattrs (raw), file contents, symlink targets.
Usage: verify.py <a.img> <b.img> <workdir> [a_extracted_root]   (with the 4th, file contents are compared too)"""
import os, re, subprocess, sys, hashlib, shutil

A, B, work = sys.argv[1:4]
os.makedirs(work, exist_ok=True)


def dfs(img, cmds):
    cf = os.path.join(work, 'v.txt')
    open(cf, 'w').write('\n'.join(cmds) + '\n')
    t = subprocess.run(['debugfs', '-f', cf, img], capture_output=True).stdout.decode('utf-8', 'surrogateescape')
    return re.split(r'^debugfs: .*$', t, flags=re.M)[1:]


def walk(img):
    ent, dirs = {}, ['/']
    while dirs:
        nxt = []
        for d, o in zip(dirs, dfs(img, ['ls -p "%s"' % d for d in dirs])):
            for l in o.splitlines():
                m = re.match(r'^/(\d+)/(\d+)/(\d+)/(\d+)/([^/]*)/(\d*)/$', l)
                if not m or m[1] == '0' or m[5] in ('', '.', '..'):
                    continue
                p = d.rstrip('/') + '/' + m[5]
                ent[p] = (int(m[2], 8), int(m[3]), int(m[4]))
                if (int(m[2], 8) & 0o170000) == 0o040000:
                    nxt.append(p)
        dirs = nxt
    return ent


def xattrs(img, paths, tag):
    out = {}
    names = []
    for p, o in zip(paths, dfs(img, ['ea_list "%s"' % p for p in paths])):
        for l in o.splitlines():
            m = re.match(r'^\s+(\S+) \(\d+\)', l)
            if m:
                names.append((p, m[1]))
    d = os.path.join(work, 'ea_' + tag); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    dfs(img, ['ea_get -f %s/%d "%s" %s' % (d, k, p, n) for k, (p, n) in enumerate(names)])
    for k, (p, n) in enumerate(names):
        out[(p, n)] = open('%s/%d' % (d, k), 'rb').read()
    return out


ea, eb = walk(A), walk(B)
print('entries', len(ea), len(eb))
diff = [p for p in set(ea) | set(eb) if ea.get(p) != eb.get(p) and p != '/lost+found']
print('meta diffs', len(diff), [(p, ea.get(p), eb.get(p)) for p in sorted(diff)[:8]])
paths = sorted(ea)
xa, xb = xattrs(A, paths + ['/'], 'a'), xattrs(B, paths + ['/'], 'b')
xd = [k for k in set(xa) | set(xb) if xa.get(k) != xb.get(k)]
print('xattrs', len(xa), len(xb), 'diffs', len(xd), sorted(xd)[:8])

# contents: dump B and hash against A's dump
ra = sys.argv[4] if len(sys.argv) > 4 else None
if ra is None:
    print('content check skipped (no extracted tree of A given)')
    sys.exit(1 if diff or xd else 0)
rb = os.path.join(work, 'rootB'); shutil.rmtree(rb, ignore_errors=True); os.makedirs(rb)
top = [p for p in eb if p.count('/') == 1]
dfs(B, ['rdump "%s" %s' % (p, rb) for p in top])
bad = 0; n = 0
for dp, dn, fn in os.walk(ra):
    for f in fn + [x for x in dn if os.path.islink(os.path.join(dp, x))]:
        pa = os.path.join(dp, f); rel = os.path.relpath(pa, ra); pb = os.path.join(rb, rel)
        n += 1
        if os.path.islink(pa):
            ok = os.path.islink(pb) and os.readlink(pa) == os.readlink(pb)
        else:
            ok = os.path.isfile(pb) and hashlib.sha1(open(pa, 'rb').read()).digest() == hashlib.sha1(open(pb, 'rb').read()).digest()
        if not ok:
            bad += 1
            if bad < 6: print('content diff', rel)
print('content checked', n, 'bad', bad)
sys.exit(1 if bad or diff or xd else 0)

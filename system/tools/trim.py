#!/usr/bin/env python3
"""Delete paths (files or whole directories) from an ext4 image with debugfs, no mounting.
usage: trim.py IMAGE LISTFILE      (one absolute path per line; '#' comments; missing paths are skipped)"""
import subprocess, sys

img, lst = sys.argv[1], sys.argv[2]


def ls(d):
    out = subprocess.run(['debugfs', '-R', 'ls -p "%s"' % d, img], capture_output=True, text=True, errors='replace').stdout
    for l in out.splitlines():
        p = l.split('/')
        if len(p) >= 7 and p[5] not in ('', '.', '..'):
            yield p[5], int(p[2], 8), int(p[6] or 0)


def stat(path):
    out = subprocess.run(['debugfs', '-R', 'stat "%s"' % path, img], capture_output=True, text=True, errors='replace')
    if 'File not found' in out.stderr or 'Type:' not in out.stdout:
        return None
    return 'dir' if 'Type: directory' in out.stdout else 'file'


cmds, freed = [], 0


def rm(path):
    global freed
    if stat(path) == 'dir':
        for name, mode, size in ls(path):
            sub = path.rstrip('/') + '/' + name
            if mode & 0o170000 == 0o040000:
                rm(sub)
            else:
                cmds.append('rm "%s"' % sub); freed += size
        cmds.append('rmdir "%s"' % path)
    else:
        cmds.append('rm "%s"' % path)


for line in open(lst):
    p = line.split('#')[0].strip()
    if not p:
        continue
    if stat(p) is None:
        print('trim: not present, skipped:', p)
        continue
    before = freed
    if stat(p) == 'file':
        freed += next((s for n, m, s in ls(p.rsplit('/', 1)[0]) if n == p.rsplit('/', 1)[1]), 0)
    rm(p)
    print('trim: %-70s %6.1f MB' % (p, (freed - before) / 2**20))
open(img + '.trimcmds', 'w').write('\n'.join(cmds) + '\n')
r = subprocess.run(['debugfs', '-w', '-f', img + '.trimcmds', img], capture_output=True, text=True)
errs = [l for l in r.stderr.splitlines() if l and not l.startswith('debugfs')]
if errs:
    sys.exit('trim: debugfs errors:\n' + '\n'.join(errs[:20]))
print('trim: removed %.1f MB' % (freed / 2**20))

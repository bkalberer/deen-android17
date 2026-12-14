"""Extract netbpfload + tethering rc from the Tethering APEX of a system image. Usage: tether.py <img> <outdir>"""
import subprocess, sys, os, zipfile, io
img, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
t = subprocess.run(['debugfs', '-R', 'ls -p /system/apex', img], capture_output=True, text=True).stdout
names = [l.split('/')[5] for l in t.splitlines() if l.count('/') >= 6 and 'tethering' in l.split('/')[5]]
print('apex files:', names)
n = names[0]
p = os.path.join(out, n)
subprocess.run(['debugfs', '-R', 'dump /system/apex/%s %s' % (n, p), img], capture_output=True)
z = zipfile.ZipFile(p)
if n.endswith('.capex'):
    z = zipfile.ZipFile(io.BytesIO(z.read('original_apex')))
pay = os.path.join(out, 'payload.img')
open(pay, 'wb').write(z.read('apex_payload.img'))
for f in ['bin/netbpfload', 'etc/init/netbpfload.rc', 'etc/init/netbpfload.33rc', 'etc/init/netbpfload.35rc']:
    r = subprocess.run(['debugfs', '-R', 'dump /%s %s/%s' % (f, out, os.path.basename(f)), pay], capture_output=True, text=True)
t = subprocess.run(['debugfs', '-R', 'ls -p /etc/init', pay], capture_output=True, text=True).stdout
print('etc/init:', [l.split('/')[5] for l in t.splitlines() if l.count('/') >= 6 and l.split('/')[5] not in ('.', '..', '')])
os.remove(p)

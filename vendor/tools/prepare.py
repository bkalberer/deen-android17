#!/usr/bin/env python3
"""Build the vendor payload for the deen Android 17 installer from files YOU supply.

This repository ships no Motorola / Qualcomm / Google binaries. Every proprietary file the
installer writes is extracted from images you download yourself, patched by the scripts in this
repo, and then checked against the md5 that the file has on a working phone
(vendor/manifests/install.tsv). If any md5 differs, nothing is written to payload/.

Usage (Linux or WSL; needs python3, debugfs (e2fsprogs), simg2img (android-sdk-libsparse-utils), patch):

  vendor/tools/prepare.py \
      --stock-vendor  vendor_b_backup.img     # raw ext4 of the Pixel Experience 12.1 vendor (see docs/install.md)
      --river-vendor  river_vendor.img        # vendor image from TIMBR_RIVER_QPUS30.52-33-11 (Moto G7)
      --vndk30-apex   lineage-24.0-20261210-UNOFFICIAL-EXT4-arm64_buN4.img   # or the APEX itself
      --capri-dir     capri/                  # 3 audio HAL libs from the Moto G10 (capri) dump
      --out           build/payload

Images may be sparse or raw; sparse ones are converted with simg2img.
"""
import argparse, hashlib, io, os, shutil, struct, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
MANIFEST = os.path.join(REPO, 'vendor', 'manifests', 'install.tsv')
PATCHES = os.path.join(REPO, 'vendor', 'patches')
OVERLAY = os.path.join(REPO, 'vendor', 'overlay')
SYSTOOLS = os.path.join(REPO, 'system', 'tools')
PREBUILT = {
    'bin/hw/android.hardware.light-service.deen': 'vendor/hals/lights/prebuilt/android.hardware.light-service.deen',
    'lib/libgui_shimdn.so': 'vendor/hals/gui_shim/prebuilt/libgui_shimdn.so',
}


def die(msg):
    sys.exit('prepare: ERROR: ' + msg)


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        die('%s failed:\n%s%s' % (' '.join(cmd), r.stdout, r.stderr))
    return r.stdout


class Ext4:
    """Read-only access to an ext4 image through debugfs (no mounting, no root)."""

    def __init__(self, path, work, name):
        self.path, self.work, self.name = path, work, name
        with open(path, 'rb') as f:
            magic = struct.unpack('<I', f.read(4))[0]
        if magic == 0xed26ff3a:                       # android sparse
            raw = os.path.join(work, name + '.raw.img')
            print('  %s is sparse, converting' % name)
            run(['simg2img', path, raw])
            self.path = raw
        with open(self.path, 'rb') as f:
            head = f.read(16)
        if head[:4] == b'MOTO':
            # Motorola firmware puts a MOT_PIV header (128 KiB) in front of the ext4 filesystem.
            off = self.find_ext4(self.path)
            raw = os.path.join(work, name + '.ext4.img')
            print('  %s has a Motorola %s header, ext4 starts at %d' % (name, head[8:16].decode(errors='replace'), off))
            with open(self.path, 'rb') as i, open(raw, 'wb') as o:
                i.seek(off)
                for chunk in iter(lambda: i.read(1 << 20), b''):
                    o.write(chunk)
            if self.path != path:
                os.remove(self.path)
            self.path = raw

    @staticmethod
    def find_ext4(path):
        with open(path, 'rb') as f:
            for off in range(0, 1 << 20, 4096):
                f.seek(off + 0x438)
                if f.read(2) == b'\x53\xef':
                    return off
        die('%s: no ext4 filesystem in the first 1 MiB' % path)

    def dump(self, src, dst):
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        run(['debugfs', '-R', 'dump -p /%s %s' % (src.lstrip('/'), dst), self.path])
        if not os.path.exists(dst) or os.path.getsize(dst) == 0:
            die('could not read /%s from %s' % (src, self.path))
        return dst

    def get(self, src):
        """Dump /src once into the work dir; return the local path."""
        dst = os.path.join(self.work, 'x', self.name + '__' + src.strip('/').replace('/', '__'))
        return dst if os.path.exists(dst) else self.dump(src, dst)

    def ls(self, d):
        out = run(['debugfs', '-R', 'ls -p /%s' % d.strip('/'), self.path])
        return [l.split('/')[5] for l in out.splitlines() if l.count('/') >= 6 and l.split('/')[5] not in ('', '.', '..')]


def bin_replace(data, old, new, count=1):
    assert len(old) == len(new), (old, new)
    n = data.count(old)
    if n != count:
        die('expected %d x %r, found %d' % (count, old, n))
    return data.replace(old, new)


# ---- binary patches ---------------------------------------------------------------------------

def patch_keymaster(data):
    """QTI keymaster@3.0 reads ro.build.version.{release,security_patch} of the *system* (Android 17)
    and refuses to match the boot image header. Point it at vendor props set in build.prop."""
    data = bin_replace(data, b'\0ro.build.version.release\0', b'\0ro.vendor.km.release\0\0\0\0\0')
    return bin_replace(data, b'\0ro.build.version.security_patch\0', b'\0ro.vendor.km.security_patch\0\0\0\0\0')


def patch_fpnav(data):
    """Egis ET5 fingerprint HAL: let swipe-navigation run (notification shade gesture).
    0x12350 cbz w8 -> nop (idle task always runs do_navi); 0xbd04 'navi enabled' test -> mov w19,#1."""
    b = bytearray(data)
    want = [(0x12350, 0x34001068, 0xd503201f),
            (0xbd04, 0xb9409aa8, 0x52800033), (0xbd08, 0x7100011f, 0xd503201f), (0xbd0c, 0x1a9f07f3, 0xd503201f)]
    for off, old, new in want:
        cur = struct.unpack_from('<I', b, off)[0]
        if cur != old:
            die('libets_fp_et5.so: unexpected insn %#x at %#x' % (cur, off))
        struct.pack_into('<I', b, off, new)
    return bytes(b)


def patch_gpu_mapper(data):
    """river libmot_gpu_mapper.so needs libgui_vendor.so (absent here) -> our libgui_shimdn.so."""
    return bin_replace(data, b'libgui_vendor.so\0', b'libgui_shimdn.so\0')


def patch_helpe3(data):
    """Load the VNDK-v30 libmedia_helper under a private same-length name (v32 one is ABI-incompatible)."""
    return bin_replace(data, b'libmedia_helper.so\0', b'libmedia_helpe3.so\0')


# ---- main -------------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--stock-vendor', required=True)
    ap.add_argument('--river-vendor', required=True)
    ap.add_argument('--vndk30-apex', required=True)
    ap.add_argument('--capri-dir', required=True)
    ap.add_argument('--out', default=os.path.join(REPO, 'build', 'payload'))
    ap.add_argument('--keep-work', action='store_true')
    a = ap.parse_args()
    for t in ('debugfs', 'patch'):
        if not shutil.which(t):
            die('%s not found (install e2fsprogs / patch)' % t)

    work = tempfile.mkdtemp(prefix='deen-prep-')
    W = lambda *p: os.path.join(work, *p)
    print('work dir', work)
    stock = Ext4(a.stock_vendor, work, 'stock')
    river = Ext4(a.river_vendor, work, 'river')

    # VNDK v30 APEX -> payload image
    # --vndk30-apex: the APEX itself, or a GSI image that carries
    # /system/system_ext/apex/com.android.vndk.v30.apex (the untrimmed eyzner 20261210 GSI does)
    v30 = a.vndk30_apex
    if open(v30, 'rb').read(2) != b'PK':
        v30 = Ext4(v30, work, 'gsi').get('system/system_ext/apex/com.android.vndk.v30.apex')
    z = zipfile.ZipFile(v30)
    open(W('vndk30.img'), 'wb').write(z.read('apex_payload.img'))
    vndk30 = Ext4(W('vndk30.img'), work, 'vndk30')

    rows = [l.rstrip('\n').split('\t') for l in open(MANIFEST) if l.strip() and not l.startswith('#')]
    out = os.path.abspath(a.out)
    stage = out + '.tmp'
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    S = lambda p: os.path.join(stage, p)

    def put(path, data):
        os.makedirs(os.path.dirname(S(path)), exist_ok=True)
        open(S(path), 'wb').write(data)

    def rd(img, p):
        return open(img.get(p), 'rb').read()

    def pyhelper(script, *args):
        run([sys.executable, '-I', script] + list(args))

    for path, want, uid, gid, mode, ctx, recipe in rows:
        kind, _, arg = recipe.partition(':')
        if kind == 'river':
            put(path, rd(river, arg))
        elif kind == 'stock':
            put(path, rd(stock, arg))
        elif kind == 'stock+diff':
            put(path, rd(stock, path))
            diff = os.path.join(PATCHES, path.replace('/', '_') + '.diff')
            run(['patch', '--quiet', '-p1', '-d', stage, '-i', diff])
        elif kind == 'overlay':
            put(path, open(os.path.join(OVERLAY, path), 'rb').read())
        elif kind == 'prebuilt':
            put(path, open(os.path.join(REPO, PREBUILT[path]), 'rb').read())
        elif kind == 'stock+keymaster':
            put(path, patch_keymaster(rd(stock, arg)))
        elif kind == 'stock+fpnav':
            put(path, patch_fpnav(rd(stock, arg)))
        elif kind == 'river+gpumapper':
            put(path, patch_gpu_mapper(rd(river, arg)))
        elif kind == 'vndk30':
            put(path, rd(vndk30, arg))
        elif kind == 'vndk30+helpe3':
            put(path, patch_helpe3(rd(vndk30, arg)))
        elif kind in ('capri', 'capri+helpe3'):
            f = os.path.join(a.capri_dir, os.path.basename(arg))
            if not os.path.exists(f):
                die('missing %s (run vendor/tools/fetch_capri.sh)' % f)
            d = open(f, 'rb').read()
            put(path, patch_helpe3(d) if kind == 'capri+helpe3' else d)
        elif kind == 'conv-ov13855':
            os.makedirs(os.path.dirname(S(path)), exist_ok=True)
            pyhelper(os.path.join(HERE, 'conv.py'), stock.get('lib/libmmcamera_ov13855_f13855ab.so'),
                     river.get('lib/libmmcamera_mot_ov12a10.so'), S(path))
        elif kind == 'conv-gc2375':
            dg = stock.get('lib/libmmcamera_gc2375.so')
            os.makedirs(os.path.dirname(S(path)), exist_ok=True)
            pyhelper(os.path.join(HERE, 'conv.py'), dg, river.get('lib/libmmcamera_mot_ov12a10.so'), W('gc_stage1.so'))
            pyhelper(os.path.join(HERE, 'gcport.py'), dg, W('gc_stage1.so'), S(path))
        elif kind == 'conv-act':
            os.makedirs(os.path.dirname(S(path)), exist_ok=True)
            pyhelper(os.path.join(HERE, 'conv_act.py'), stock.get('lib/libactuator_dw9714a_truly.so'),
                     river.get('lib/libactuator_dw9763.so'), S(path), 'dw9714a_g7')
        else:
            die('unknown recipe %r for %s' % (recipe, path))

    bad = []
    for path, want, *_ , recipe in rows:
        got = md5(S(path))
        if got != want:
            bad.append('%s  got %s want %s  (%s)' % (path, got, want, recipe))
    if bad:
        print('\n'.join(bad))
        die('%d file(s) do not match. Check that your inputs are the exact builds named in docs/sources.md.\n'
            'Staging left in %s' % (len(bad), stage))
    shutil.copy(MANIFEST, S('install.tsv'))
    shutil.rmtree(out, ignore_errors=True)
    os.rename(stage, out)
    if not a.keep_work:
        shutil.rmtree(work)
    print('OK: %d files verified -> %s' % (len(rows), out))


if __name__ == '__main__':
    main()

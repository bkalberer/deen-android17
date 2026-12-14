"""Swap the kernel in a v1 Android boot image, keeping header/ramdisk/cmdline/os_version.
usage: repack.py SRC.img KERNEL OUT.img [EXTRA_CMDLINE]"""
import struct, sys, hashlib
src, kernel_path, out = sys.argv[1:4]
extra = sys.argv[4].encode() if len(sys.argv) > 4 else b''
NUL = bytes(1)
b = open(src, 'rb').read()
assert b[:8] == b'ANDROID!'
ks, ka, rs, ra, ss, sa, ta, ps = struct.unpack_from('<8I', b, 8)
hv = struct.unpack_from('<I', b, 40)[0]
assert hv == 1
pad = lambda n: (n + ps - 1) // ps * ps
ramdisk = b[ps + pad(ks): ps + pad(ks) + rs]
k = open(kernel_path, 'rb').read()
hdr = bytearray(b[:1648])
struct.pack_into('<I', hdr, 8, len(k))
if extra:  # mkbootimg: cmdline (512 @64) + extra_cmdline (1024 @608) are concatenated
    main = bytes(hdr[64:576]).split(NUL)[0]
    ex = bytes(hdr[608:1632]).split(NUL)[0]
    full = main + ex + b' ' + extra
    assert len(full) < 511 + 1023, 'cmdline too long'
    hdr[64:576] = full[:511].ljust(512, NUL)
    hdr[608:1632] = full[511:].ljust(1024, NUL)
# SHA1 id over kernel, ramdisk, second, recovery_dtbo (+sizes), like mkbootimg
h = hashlib.sha1()
for blob in (k, ramdisk, b''):
    h.update(blob); h.update(struct.pack('<I', len(blob)))
h.update(b''); h.update(struct.pack('<I', 0))
hdr[576:608] = h.digest().ljust(32, NUL)
img = bytes(hdr).ljust(ps, NUL) + k.ljust(pad(len(k)), NUL) + ramdisk.ljust(pad(len(ramdisk)), NUL)
img = img.ljust(max(len(b), len(img)), NUL)  # Moto LK rejects fastboot boot unless padded to partition size
open(out, 'wb').write(img)
print('kernel', len(k), 'ramdisk', len(ramdisk), 'image', len(img))

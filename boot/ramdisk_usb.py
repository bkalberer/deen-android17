"""Make a copy of a v1 boot image whose ramdisk's init.recovery.usb.rc also sets up
adb through USB configfs (the 4.9 kernel has no legacy /sys/class/android_usb).
That file exists when TWRP was installed into the boot image; otherwise the ramdisk is kept.
usage: ramdisk_usb.py SRC.img OUT.img"""
import struct, sys, gzip, hashlib
src, out = sys.argv[1:3]
NUL = bytes(1)

CONFIGFS_RC = b'''
# --- added for the 4.9 kernel: adb over USB configfs ---
on early-init
    mkdir /config 0770 root root

on fs
    mount configfs none /config
    mkdir /config/usb_gadget/g1 0770
    mkdir /config/usb_gadget/g1/strings/0x409 0770
    write /config/usb_gadget/g1/bcdUSB 0x0200
    write /config/usb_gadget/g1/idVendor 0x18d1
    write /config/usb_gadget/g1/idProduct 0xd001
    write /config/usb_gadget/g1/strings/0x409/serialnumber ${ro.serialno}
    write /config/usb_gadget/g1/strings/0x409/manufacturer ${ro.product.manufacturer}
    write /config/usb_gadget/g1/strings/0x409/product ${ro.product.model}
    mkdir /config/usb_gadget/g1/functions/ffs.adb
    mkdir /config/usb_gadget/g1/configs/b.1 0770
    mkdir /config/usb_gadget/g1/configs/b.1/strings/0x409 0770
    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration adb
    mkdir /dev/usb-ffs 0770 shell shell
    mkdir /dev/usb-ffs/adb 0770 shell shell
    mount functionfs adb /dev/usb-ffs/adb uid=2000,gid=2000
    setprop sys.usb.configfs 1

on property:sys.usb.ffs.ready=1 && property:sys.usb.configfs=1
    symlink /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f1
    write /config/usb_gadget/g1/UDC 7000000.dwc3
'''


def parse_newc(data):
    entries, off = [], 0
    while True:
        assert data[off:off + 6] == b'070701', 'not newc cpio at %d' % off
        fields = [int(data[off + 6 + i * 8: off + 14 + i * 8], 16) for i in range(13)]
        namesize, filesize = fields[11], fields[6]
        name = data[off + 110: off + 110 + namesize - 1]
        p = (off + 110 + namesize + 3) & ~3
        body = data[p: p + filesize]
        off = (p + filesize + 3) & ~3
        if name == b'TRAILER!!!':
            return entries
        entries.append([fields, name, body])


def write_newc(entries):
    out = bytearray()
    ino = 300000
    for fields, name, body in entries + [[[0] * 13, b'TRAILER!!!', b'']]:
        fields = list(fields)
        fields[6] = len(body)
        fields[11] = len(name) + 1
        if name == b'TRAILER!!!':
            fields[4] = 1  # nlink
        hdr = b'070701' + b''.join(b'%08X' % f for f in fields)
        out += hdr + name + NUL
        out += NUL * (-len(out) % 4)
        out += body
        out += NUL * (-len(out) % 4)
    out += NUL * (-len(out) % 512)
    return bytes(out)


b = open(src, 'rb').read()
ks, ka, rs, ra, ss, sa, ta, ps = struct.unpack_from('<8I', b, 8)
pad = lambda n: (n + ps - 1) // ps * ps
kernel = b[ps: ps + ks]
entries = parse_newc(gzip.decompress(b[ps + pad(ks): ps + pad(ks) + rs]))
hit = [e for e in entries if e[1] == b'init.recovery.usb.rc']
if len(hit) == 1:
    # TWRP installed into this boot image: give its recovery mode adb on 4.9
    if CONFIGFS_RC not in hit[0][2]:
        hit[0][2] = hit[0][2] + CONFIGFS_RC
else:
    # The ROM's own ramdisk (e.g. straight from the Pixel Experience zip). Normal boots never use
    # it (skip_initramfs); only recovery mode on this slot would, and that recovery gets no adb
    # on 4.9. Use TWRP on slot a for recovery work, as docs/install.md does.
    print('ramdisk_usb: no init.recovery.usb.rc (not a TWRP ramdisk): ramdisk left as it is')
ramdisk = gzip.compress(write_newc(entries), 9)

hdr = bytearray(b[:1648])
struct.pack_into('<I', hdr, 16, len(ramdisk))
h = hashlib.sha1()
for blob in (kernel, ramdisk, b''):
    h.update(blob); h.update(struct.pack('<I', len(blob)))
h.update(b''); h.update(struct.pack('<I', 0))
hdr[576:608] = h.digest().ljust(32, NUL)
img = bytes(hdr).ljust(ps, NUL) + kernel.ljust(pad(len(kernel)), NUL) + ramdisk.ljust(pad(len(ramdisk)), NUL)
assert len(img) <= len(b), 'image grew past partition size'
open(out, 'wb').write(img.ljust(len(b), NUL))
print('ramdisk', rs, '->', len(ramdisk), 'entries', len(entries))

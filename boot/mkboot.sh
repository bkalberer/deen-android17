#!/bin/sh
# Make boot.img for deen Android 17 from YOUR stock Pixel Experience 12.1 (aosp_deen) boot image and our kernel.
#   boot/mkboot.sh STOCK_BOOT.img build/kernel-out/Image.gz-dtb build/boot.img
# - ramdisk_usb.py adds USB configfs setup to the ramdisk (the 4.9 kernel has no android_usb)
# - repack.py swaps the kernel and appends the command line below; header os_version and
#   os_patch_level are kept, and must match ro.vendor.km.* in vendor build.prop (12 / 2022-06-01),
#   or keymaster refuses to start.
set -e
D=$(cd "$(dirname "$0")" && pwd)
STOCK=${1:?usage: mkboot.sh STOCK_BOOT.img Image.gz-dtb OUT.img}; K=${2:?kernel}; OUT=${3:?out}
CMDLINE="androidboot.selinux=permissive ramoops.mem_address=0xef000000 ramoops.mem_size=0xc0000 ramoops.record_size=0x3f800 ramoops.console_size=0x40000 ramoops.pmsg_size=0x40000 ramoops.ecc=0"
T=$(mktemp)
python3 -I "$D/ramdisk_usb.py" "$STOCK" "$T"
python3 -I "$D/repack.py" "$T" "$K" "$OUT" "$CMDLINE"
rm -f "$T"
ls -l "$OUT"

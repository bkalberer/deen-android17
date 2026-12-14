#!/bin/bash
# Rebuild the GSI's com.android.virt.apex with an ext4 payload.
# Android 17 ships it as EROFS, which the 4.9 kernel cannot mount, and framework.jar needs the
# framework-virtualization.jar inside it, so system_server dies without it.
# usage: mkvirt.sh SYSTEM.img WORKDIR      -> WORKDIR/virt_ext4.apex
# Needs: erofs-utils (fsck.erofs, dump.erofs), e2fsprogs, openssl, and AOSP avbtool.py
#        (AVBTOOL=/path/to/avbtool.py; from https://android.googlesource.com/platform/external/avb).
set -e
I=${1:?usage: mkvirt.sh SYSTEM.img WORKDIR}; V=${2:?WORKDIR}
I=$(realpath "$I"); V=$(realpath -m "$V")   # this script cds into V
T=$(cd "$(dirname "$0")" && pwd)
AVBTOOL=${AVBTOOL:?set AVBTOOL=/path/to/avbtool.py}
mkdir -p "$V"; cd "$V"
debugfs -R "dump /system/apex/com.android.virt.apex orig.apex" "$I" 2>/dev/null
[ -s orig.apex ] || { echo "no /system/apex/com.android.virt.apex in $I"; exit 1; }
rm -rf apex root meta; mkdir apex
python3 -I -c 'import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extract("apex_payload.img", sys.argv[2])' orig.apex apex
fsck.erofs --extract=root apex/apex_payload.img
python3 -I "$T/erofs_meta.py" apex/apex_payload.img root "$(command -v dump.erofs)" meta
KB=$(du -s --apparent-size --block-size=4096 root | cut -f1)
BLK=$(( KB * 110 / 100 + 1024 ))
rm -f p.img
mke2fs -q -t ext4 -O ^has_journal,^metadata_csum -b 4096 -m 0 -I 256 -N 128 -U 00000000-0000-0000-0000-000000000000 -d root p.img $BLK
debugfs -w -f meta/cmds p.img >/dev/null 2>meta/err
e2fsck -fy p.img >/dev/null 2>&1 || true; e2fsck -fn p.img | tail -1
resize2fs -M p.img 2>&1 | tail -1
[ -f key.pem ] || openssl genrsa -out key.pem 4096 2>/dev/null
python3 -I "$AVBTOOL" extract_public_key --key key.pem --output pubkey
python3 -I "$AVBTOOL" add_hashtree_footer --image p.img --algorithm SHA256_RSA4096 --key key.pem \
  --prop apex.key:com.android.virt --partition_size $(( ( $(stat -c%s p.img) * 102 / 100 + 1048576 ) / 4096 * 4096 )) \
  --do_not_generate_fec --hash_algorithm sha256
python3 -I "$T/apexzip.py" orig.apex p.img pubkey virt_ext4.apex
ls -l virt_ext4.apex

#!/bin/bash
# Turn the stock LineageOS 24 microG GSI into a system image that boots on deen.
# usage: system/patch-gsi.sh GSI.img OUT.img [WORKDIR]
# Tested with eyzner LineageOS 24.0 20261210 EXT4 (lineage-24.0-20261210-UNOFFICIAL-EXT4-arm64_buN4.img).
#   0. trim (trim-microg.txt: unused VNDK snapshots, GApps, non-Qualcomm IMS) and rebuild at
#      2.5 GiB if the GSI is bigger than deen's system partition
#   1. /init -> /system/bin/deen_init1 (first-stage init; deen boots legacy system-as-root without a ramdisk)
#   2. bpfloader: ringbuf program marked non-critical (no BPF ringbuf before kernel 5.8)
#   3. libui: let GraphicBufferMapper use vendor's HIDL mapper 2.1
#   4. com.android.virt.apex: EROFS payload -> ext4 (4.9 has no EROFS)
# Needs: e2fsprogs, python3, and for step 4 everything listed in tools/mkvirt.sh.
# Needs about 6 GB free next to OUT.img for its work folder (removed afterwards).
# The image keeps its size; flash it with: fastboot flash system_b OUT.img
set -e
SRC=${1:?usage: patch-gsi.sh GSI.img OUT.img [WORKDIR]}; I=${2:?OUT.img}; W=$3
# The work folder needs about 6 GB. Not /tmp: on WSL and many distros that is a small RAM disk.
SRC=$(realpath "$SRC"); I=$(realpath -m "$I")
if [ -z "$W" ]; then mkdir -p "$(dirname "$I")"; W=$(mktemp -d "$(dirname "$I")/patch-gsi-work.XXXXXX"); trap 'rm -rf "$W"' EXIT; fi
W=$(realpath -m "$W")
R=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W"
[ -x "$R/deen_init1/deen_init1" ] || sh "$R/deen_init1/build.sh"
TRIM=${TRIM-$R/trim-microg.txt}      # TRIM= (empty) to keep everything
RAW=$W/gsi.raw.img
if [ "$(od -An -tx4 -j0 -N4 "$SRC" | tr -d ' ')" = "ed26ff3a" ]; then simg2img "$SRC" "$RAW"; else cp --sparse=always "$SRC" "$RAW"; fi
if [ -n "$TRIM" ]; then echo "== 0a. trim ($TRIM)"; python3 -I "$R/tools/trim.py" "$RAW" "$TRIM"; fi
PART=2684354560      # deen system_a / system_b size (2.5 GiB)
if [ "$(stat -c%s "$RAW")" -gt $PART ]; then
  echo "== 0b. image is larger than system_X ($PART bytes): rebuilding at that size"
  python3 -I "$R/tools/gsirebuild.py" "$RAW" "$W/rebuild" "$I" $((PART / 4096))
  python3 -I "$R/tools/verify.py" "$RAW" "$I" "$W/verify" "$W/rebuild/root"
  rm -rf "$W/rebuild/root" "$W/verify/rootB"
else
  mv "$RAW" "$I"
fi
rm -f "$RAW" "$RAW.trimcmds"

echo "== 1. deen_init1"
debugfs -R "ea_get -f $W/init_label /system/bin/init security.selinux" "$I" 2>/dev/null
debugfs -R "ea_get -f $W/root_init_label /init security.selinux" "$I" 2>/dev/null
cat > "$W/cmds" <<EOC
cd /system/bin
write $R/deen_init1/deen_init1 deen_init1
sif /system/bin/deen_init1 mode 0100750
sif /system/bin/deen_init1 uid 0
sif /system/bin/deen_init1 gid 2000
ea_set -f $W/init_label /system/bin/deen_init1 security.selinux
cd /
rm /init
symlink /init /system/bin/deen_init1
sif /init uid 0
sif /init gid 0
ea_set -f $W/root_init_label /init security.selinux
EOC
debugfs -w -f "$W/cmds" "$I" >/dev/null
debugfs -R "dump /system/bin/deen_init1 $W/check" "$I" 2>/dev/null; cmp "$W/check" "$R/deen_init1/deen_init1"

echo "== 2. bpfloader";  bash "$R/tools/blpatch.sh" "$I"
echo "== 3. libui";      python3 -I "$R/tools/uipatch.py" "$I"
echo "== 4. virt apex"
bash "$R/tools/mkvirt.sh" "$I" "$W/virt"
debugfs -R "ea_get -f $W/apexlabel /system/apex/com.android.adbd.capex security.selinux" "$I" 2>/dev/null
cat > "$W/apexcmds" <<EOC
cd /system/apex
rm com.android.virt.apex
write $W/virt/virt_ext4.apex com.android.virt.apex
sif com.android.virt.apex mode 0100644
sif com.android.virt.apex uid 0
sif com.android.virt.apex gid 0
ea_set -f $W/apexlabel com.android.virt.apex security.selinux
EOC
debugfs -w -f "$W/apexcmds" "$I" >/dev/null
debugfs -R "dump /system/apex/com.android.virt.apex $W/check.apex" "$I" 2>/dev/null; cmp "$W/check.apex" "$W/virt/virt_ext4.apex"
e2fsck -fn "$I" >/dev/null && echo "fsck clean"
echo "OK -> $I"

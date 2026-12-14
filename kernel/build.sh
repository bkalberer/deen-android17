#!/bin/bash
# Build the deen Android 17 kernel (Linux 4.9, from LineageOS android_kernel_motorola_sdm632).
#
#   kernel/build.sh [SRC_DIR] [OUT_DIR]
#
# SRC_DIR defaults to ./build/kernel-src (cloned and patched on first run).
# Output: OUT_DIR/Image.gz-dtb  (kernel + appended deen DTB, ready for boot/mkboot.sh)
#
# Toolchain (tested): Android clang 12.0.7 (r416183b1) with ld.lld, GNU make 4.3, dtc, and
# binutils aarch64-linux-gnu- / arm-linux-gnueabi- prefixes on PATH. Set CLANG_DIR to the clang
# bin directory. Newer make (4.4) and GNU-incompatible coreutils (uutils) break this old tree:
# put GNU make 4.3 / GNU coreutils first on PATH if your distro ships the others.
set -e
R=$(cd "$(dirname "$0")/.." && pwd)
SRC=${1:-$R/build/kernel-src}
OUT=${2:-$R/build/kernel-out}
BASE=$(cat "$R/kernel/BASE_COMMIT" | awk '{print $1}')
[ -n "$CLANG_DIR" ] && export PATH=$CLANG_DIR:$PATH
# The kernel banner (/proc/version, Settings > About) records who built it, where, and the local
# time zone. Keep your user name and host name out of kernels you share.
export KBUILD_BUILD_USER=${KBUILD_BUILD_USER:-deen} KBUILD_BUILD_HOST=${KBUILD_BUILD_HOST:-android17} TZ=UTC

if [ ! -d "$SRC/.git" ]; then
  git clone https://github.com/LineageOS/android_kernel_motorola_sdm632 "$SRC"
  git -C "$SRC" checkout -q "$BASE"
  git -C "$SRC" checkout -q -b deen-android17
  git -C "$SRC" apply --whitespace=nowarn "$R/kernel/deen-android17.patch"
  git -C "$SRC" add -A && git -C "$SRC" -c user.name=deen -c user.email=deen@localhost commit -qm "deen Android 17 port"
fi

mkdir -p "$OUT"
cp "$R/kernel/deen_defconfig" "$OUT/.config"
M="make -j$(nproc) -C $SRC O=$OUT ARCH=arm64 CC=clang LD=ld.lld AR=llvm-ar NM=llvm-nm OBJCOPY=llvm-objcopy \
   OBJDUMP=llvm-objdump STRIP=llvm-strip CLANG_TRIPLE=aarch64-linux-gnu- CROSS_COMPILE=aarch64-linux-gnu- \
   CROSS_COMPILE_ARM32=arm-linux-gnueabi- LLVM_IAS=1 LLVM=1 DTC_EXT=$(command -v dtc)"
$M olddefconfig >/dev/null
$M Image.gz > "$OUT/build.log" 2>&1 || { grep -E -B5 -A5 "error:|Error [0-9]" "$OUT/build.log" | head -60; exit 1; }
$M qcom/msm8953-deen-min.dtb >/dev/null
# Moto LK needs free space in the appended DTB (and model="deen", no qcom,msm-name: set in the dts)
dtc -q -I dtb -O dtb -a 8 -p 4096 -o "$OUT/deen.dtb" "$OUT/arch/arm64/boot/dts/qcom/msm8953-deen-min.dtb"
cat "$OUT/arch/arm64/boot/Image.gz" "$OUT/deen.dtb" > "$OUT/Image.gz-dtb"
ls -l "$OUT/Image.gz-dtb"

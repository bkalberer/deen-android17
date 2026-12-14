#!/bin/sh
# Build the AIDL lights HAL (arm64 PIE, no NDK needed).
# Needs clang + ld.lld (CLANG_DIR=/path/to/clang/bin) and a sysroot/ directory next to this file
# with libbinder_ndk.so, liblog.so and libc.so pulled from the phone (/system/lib64), used only
# for linking:
#   mkdir -p sysroot && for l in libbinder_ndk liblog libc; do adb pull /system/lib64/$l.so sysroot/; done
set -e
D=$(cd "$(dirname "$0")" && pwd)
T=${CLANG_DIR:+$CLANG_DIR/}
cd "$D"
${T}clang --target=aarch64-linux-android31 -O2 -fPIE -fno-stack-protector -ffreestanding -nostdinc -nostdlib \
  -fuse-ld=lld -pie -Wl,--dynamic-linker=/system/bin/linker64 -Wl,-z,max-page-size=4096 \
  -Wl,--hash-style=both -Wl,-z,noexecstack -Wl,--no-undefined \
  -Wall -Wno-unused-function -o android.hardware.light-service.deen lights.c \
  -Lsysroot -lbinder_ndk -llog -lc
ls -l android.hardware.light-service.deen

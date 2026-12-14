#!/bin/sh
# Build deen_init1 (static, freestanding aarch64). Needs clang + ld.lld (any recent LLVM; the
# Android clang used for the kernel works: CLANG=/path/to/clang/bin/clang).
set -e
D=$(cd "$(dirname "$0")" && pwd)
CLANG=${CLANG:-${CLANG_DIR:+$CLANG_DIR/}clang}   # CLANG_DIR as in docs/install.md
$CLANG --target=aarch64-linux-gnu -O2 -Wall -Wextra -ffreestanding -fno-builtin -fno-stack-protector -fno-pic -fno-asynchronous-unwind-tables \
  -nostdlib -static -no-pie -fuse-ld=lld -Wl,--build-id=none -Wl,-z,max-page-size=4096 -o "$D/deen_init1" "$D/deen_init1.c"
ls -la "$D/deen_init1"

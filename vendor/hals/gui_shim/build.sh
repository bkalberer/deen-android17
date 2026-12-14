#!/bin/sh
# Build libgui_shimdn.so (32-bit): the symbols river's libmot_gpu_mapper expects from libgui_vendor.
# Needs clang + ld.lld (CLANG_DIR=/path/to/clang/bin) and a 32-bit libgui_vendor.so to resolve
# symbols at link time:
#   vendor/hals/gui_shim/build.sh path/to/libgui_vendor.so
# prebuilt/libgui_shimdn.so was linked against a libgui_vendor.so with md5
# 4536261bcc58d7d766e4104349960250. River's own /vendor/lib/libgui_vendor.so is a different build
# and is untested here. A rebuilt shim won't match the md5 in vendor/manifests/install.tsv, so
# update that line (or keep using the prebuilt).
set -e
D=$(cd "$(dirname "$0")" && pwd)
GV=${1:?usage: build.sh river_libgui_vendor.so}
T=${CLANG_DIR:+$CLANG_DIR/}
${T}clang --target=armv7a-linux-androideabi29 -fPIC -O2 -c "$D/gui_shim.c" -o "$D/gui_shim.o"
${T}ld.lld -shared -soname libgui_shimdn.so --hash-style=both -z noexecstack --allow-shlib-undefined \
  "$D/gui_shim.o" "$GV" -o "$D/libgui_shimdn.so"
rm -f "$D/gui_shim.o"
ls -l "$D/libgui_shimdn.so"

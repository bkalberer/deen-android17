#!/bin/sh
# Download the three Moto G10 (capri) audio HAL v6.0 libraries used on deen.
# Source: the public firmware dump at dumps.tadiphone.dev (capri, Android 11 build below).
# prepare.py verifies the result by md5, so a changed upstream file is caught there.
set -e
OUT=${1:-capri}
B=msi-user-11-RRBS31.Q1-3-58-16-f94c93-release-keys
U=https://dumps.tadiphone.dev/dumps/motorola/capri/plain/vendor
mkdir -p "$OUT"
for f in lib/hw/android.hardware.audio@6.0-impl.so \
         lib/hw/android.hardware.audio.effect@6.0-impl.so \
         lib/android.hardware.audio.common@6.0-util.so; do
  echo "fetch $f"
  curl -fsSL -o "$OUT/$(basename "$f")" "$U/$f?h=$B"
done
ls -l "$OUT"

#!/bin/sh
# Pack the TWRP zip from a payload made by vendor/tools/prepare.py.
#   installer/make-zip.sh build/payload [build/boot.img] [out.zip]
# The zip contains proprietary files extracted from YOUR downloads: keep it for your own phone,
# do not publish it.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
PAY=$(cd "${1:?usage: make-zip.sh <payload-dir> [boot.img] [out.zip]}" && pwd)
BOOT=${2:-}
OUT=$(realpath -m "${3:-deen-android17-vendor.zip}")
[ -f "$PAY/install.tsv" ] || { echo "no install.tsv in $PAY (run prepare.py first)"; exit 1; }
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
cp -r "$HERE/META-INF" "$T/"
cp -r "$PAY" "$T/payload"
[ -n "$BOOT" ] && cp "$BOOT" "$T/boot.img"
rm -f "$OUT"
(cd "$T" && zip -qr9 "$OUT" META-INF payload $( [ -n "$BOOT" ] && echo boot.img ))
ls -l "$OUT"

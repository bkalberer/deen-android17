#!/bin/bash
# Make the Android 17 platform bpfloader treat bpfRingbufProg.bpf (needs BPF ringbuf, kernel 5.8)
# as non-critical. Its FILE_ARR entry is at file offset 0x14fc0 of /system/bin/bpfloader (72-byte
# stride; +0 path pointer, +0x40 'critical'). The pointer is checked to really point at that path.
set -e
I=${1:?usage: blpatch.sh SYSTEM.img}
T=$(mktemp -d)
debugfs -R "dump /system/bin/bpfloader $T/bl" "$I" 2>/dev/null
python3 -I - "$T/bl" <<'P'
import struct, sys
b = open(sys.argv[1], 'rb').read()
p = struct.unpack_from('<Q', b, 0x14fc0)[0]
want = b'/system/etc/bpf/bpfRingbufProg.bpf'
assert b[p:p + len(want)] == want, 'bpfloader layout differs from the tested builds (entry @0x14fc0 -> %#x)' % p
print('entry @0x14fc0 -> %s, critical=%d' % (want.decode(), b[0x15000]))
P
blk=$(debugfs -R "bmap /system/bin/bpfloader 21" "$I" 2>/dev/null)
off=$((blk * 4096))
cur=$(dd if="$I" bs=1 skip=$off count=1 2>/dev/null | od -An -tx1 | tr -d ' ')
if [ "$cur" = "01" ]; then printf '\x00' | dd of="$I" bs=1 seek=$off count=1 conv=notrunc 2>/dev/null; echo "critical 01 -> 00 at image byte $off"
else echo "critical byte is $cur, nothing to do"; fi
rm -rf "$T"

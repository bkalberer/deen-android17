"""Let Android 17 libnetd_updatable.so (Tethering APEX 370399999) initialise on deen's 4.9 kernel.
libnetd_updatable_init: 'if (isAtLeastU && kver < 4.14) { log "U+ platform with kernel version
< 4.14.0 is unsupported"; abort-path }' -> cmp w19, #0x40dffff; b.ls err. NOP the b.ls.
Usage: nu_patch.py <in> <out>"""
import struct, sys, hashlib

src, dst = sys.argv[1], sys.argv[2]
b = bytearray(open(src, 'rb').read())
print('in sha256', hashlib.sha256(b).hexdigest())
assert hashlib.sha256(b).hexdigest() == '1559da0fa2df2adc2ea050bcf0ea689312065b00adf83f179cd252568836066c'
ins = lambda a: struct.unpack_from('<I', b, a)[0]
a = 0x8dc0
assert ins(0x8db8) == 0x514142e8      # sub w8, w23, #80, lsl #12
assert ins(0x8dbc) == 0x6b08027f      # cmp w19, w8
assert ins(a) == 0x54003489           # b.ls 0x9450 (error path)
struct.pack_into('<I', b, a, 0xd503201f)
print('patched %#x: b.ls (U+ needs 4.14) -> nop' % a)
# V+ (4.19) and 25Q2+ (5.4) gates: 'lsr/cmp kver; b.hi ok; ldrb isAtLeastX; tbz ok; error...'
# -> make each 'b.hi ok' unconditional.
for a, t in ((0x921c, 0x932c), (0x9334, 0x96b8)):
    i = ins(a)
    assert (i & 0xff00001f) == 0x54000008, hex(i)          # b.hi
    imm = (i >> 5) & 0x7ffff
    assert a + imm * 4 == t, hex(a + imm * 4)
    struct.pack_into('<I', b, a, 0x14000000 | ((t - a) // 4 & 0x3ffffff))
    print('patched %#x: b.hi -> b %#x' % (a, t))
# attachProgramToCgroup(path, cgroupFd, type) @0xbc7c: programs skipped by netbpfload on 4.9
# (egress_stats/ingress_stats need 4.19, cgroupsock/bind/connect...) must not abort netd.
#   0xbd20 tbnz w8,#31,<'Failed to get program from'>  -> tbnz w8,#31,ok
#   0xbd74 cbz  w22,ok  (attach succeeded)              -> b ok   (attach failure non-fatal)
OK = 0xc04c
assert ins(0xbd20) == 0x37f80e28 and ins(0xbd74) == 0x340016d6
assert ins(OK) == 0x6f00e400 and ins(OK + 4) == 0xf900129f   # status = ok
# the shared epilogue restores errno via x19, which is set by 'bl __errno; mov x19, x0' at 0xbd6c;
# so the missing-program branch goes there and then through the (now unconditional) b ok.
ERRNO = 0xbd6c
assert ins(ERRNO + 4) == 0xaa0003f3          # mov x19, x0
off = (ERRNO - 0xbd20) // 4
struct.pack_into('<I', b, 0xbd20, 0x37f80000 | ((off & 0x3fff) << 5) | 8)   # tbnz w8, #31, 0xbd6c
struct.pack_into('<I', b, 0xbd74, 0x14000000 | ((OK - 0xbd74) // 4 & 0x3ffffff))
print('patched attachProgramToCgroup: missing program / attach failure -> ok')
open(dst, 'wb').write(b)
print('out sha256', hashlib.sha256(b).hexdigest())

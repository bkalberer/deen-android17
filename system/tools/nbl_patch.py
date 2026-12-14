"""Make Android 17 netbpfload (Tethering APEX 370399999) accept deen's 4.9 kernel.
The startup gate refuses kernels older than each release's minimum (U 4.14, V 4.19, 25Q2 5.4,
25Q4 5.10, 26Q4 5.15). Each check is 'cmp kver; b.hi <next>; load isAtLeastX; tbz -> next; log;
return N'. Turn every 'b.hi <next>' into 'b <next>' (the isAtLeastV flag in w9 is loaded before its
branch, so the code after the gate still sees it). Per-program kernel ranges still decide what loads.
Usage: nbl_patch.py <in> <out>"""
import struct, sys, hashlib

src, dst = sys.argv[1], sys.argv[2]
b = bytearray(open(src, 'rb').read())
print('in sha256', hashlib.sha256(b).hexdigest())

# .text vaddr == file offset in this binary (checked below via a known instruction)
def insn(a): return struct.unpack_from('<I', b, a)[0]

def bcond_target(a):
    i = insn(a)
    assert (i & 0xff000010) == 0x54000000, hex(i)
    imm19 = (i >> 5) & 0x7ffff
    if imm19 & 0x40000: imm19 -= 1 << 19
    return a + imm19 * 4, i & 0xf

def make_b(a, t):
    off = (t - a) // 4
    return 0x14000000 | (off & 0x3ffffff)

# (address, expected target, expected cond: 8 = hi)
sites = [(0xa134, 0xa2b8), (0xa2c4, 0xa2ec), (0xa2f8, 0xa324), (0xa328, 0xa34c), (0xa350, 0xa380)]
for a, t in sites:
    if insn(a) == make_b(a, t):
        print('%#x already patched' % a); continue
    tgt, cond = bcond_target(a)
    assert tgt == t and cond == 8, (hex(a), hex(tgt), cond)
    struct.pack_into('<I', b, a, make_b(a, t))
    print('patched %#x: b.hi -> b %#x' % (a, t))
# sanity: the U-check log call still sits behind the first patched branch
assert insn(0xa154) & 0xfc000000 == 0x94000000   # bl __android_log_print
# ElfObject::ElfObject: 'file %s is on device %llu, while we are on device %llu' -> abort.
# The patched loader is bind-mounted from vendor, so st_dev differs from the APEX .o files.
# 'cmp x4, x5; b.ne log_abort' -> nop
a = 0x97cc
if insn(a) == 0xd503201f:
    print('%#x already patched' % a)
else:
  tgt, cond = bcond_target(a)
  assert tgt == 0x9c0c and cond == 1 and insn(0x97c8) == 0xeb05009f, (hex(tgt), cond)
  struct.pack_into('<I', b, a, 0xd503201f)
  print('patched %#x: b.ne (st_dev check) -> nop' % a)
# LPM_TRIE maps (type 11): 'if (kver < 4.14/4.13+ && type == 11) skip "unsupported map type"'.
# deen's kernel accepts LPM_TRIE as a hash map (wsl/bpf_lpm_alias.py), so never skip:
# 'cmp w4, <ver>; b.hi create' -> 'b create'.
for a, t, chk in ((0xf55c, 0xf5b4, 0xf560), (0x11194, 0x111c4, 0x11198)):
    if insn(a) == make_b(a, t):
        print('%#x already patched' % a); continue
    tgt, cond = bcond_target(a)
    assert tgt == t and cond == 8 and (insn(chk) & 0xfffffc1f) == 0x71002c1f, (hex(a), hex(tgt), cond, hex(insn(chk)))
    struct.pack_into('<I', b, a, make_b(a, t))
    print('patched %#x: LPM_TRIE kernel gate b.hi -> b %#x' % (a, t))
open(dst, 'wb').write(b)
print('out sha256', hashlib.sha256(b).hexdigest())

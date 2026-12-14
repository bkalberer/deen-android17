#!/usr/bin/env python3
"""Find where AArch64 code at known file offsets in OLD moved to in NEW (another build of the same
source). Each address is matched by the instruction window around it, with PC-relative and
page-offset immediates masked out, so code that only shifted is found even though its branch,
adrp and literal fields changed. A window must match exactly once.
usage: mapaddr.py OLD NEW ADDR_HEX [ADDR_HEX ...]   (file offsets)
prints: OLD_ADDR NEW_ADDR  (or 'NOTFOUND'/'AMBIGUOUS n')"""
import struct, sys


def mask(i):
    if i & 0x7c000000 == 0x14000000: return i & 0xfc000000          # b / bl
    if i & 0xff000010 == 0x54000000: return i & 0xff00001f          # b.cond
    if i & 0x7e000000 == 0x34000000: return i & 0xff00001f          # cbz / cbnz
    if i & 0x7e000000 == 0x36000000: return i & 0xfff8001f          # tbz / tbnz
    if i & 0x1f000000 == 0x10000000: return i & 0x9f00001f          # adr / adrp
    if i & 0x3b000000 == 0x18000000: return i & 0xff00001f          # ldr literal
    if i & 0x7f800000 == 0x11000000: return i & 0xffc003ff          # add/sub imm (adrp low bits)
    if i & 0x3b000000 == 0x39000000: return i & 0xffc003ff          # ldr/str unsigned offset
    return i


def words(path):
    d = open(path, 'rb').read()
    n = len(d) // 4
    return [mask(w) for w in struct.unpack_from('<%dI' % n, d)]


def find(o, n, addr, before=12, after=12):
    i = addr // 4
    lo, hi = max(0, i - before), min(len(o), i + after)
    pat = o[lo:hi]
    first = pat[0]
    hits = [j for j in range(len(n) - len(pat)) if n[j] == first and n[j:j + len(pat)] == pat]
    return [(h + (i - lo)) * 4 for h in hits]


if __name__ == '__main__':
    o, n = words(sys.argv[1]), words(sys.argv[2])
    for a in sys.argv[3:]:
        a = int(a, 16)
        r = None
        for b, f in ((12, 12), (8, 8), (16, 16), (24, 24), (4, 12), (12, 4)):
            h = find(o, n, a, b, f)
            if len(h) == 1:
                r = '%#x' % h[0]; break
            if len(h) > 1:
                r = 'AMBIGUOUS %d' % len(h)
        print('%#x %s' % (a, r or 'NOTFOUND'))

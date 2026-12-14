"""Transplant deen gc2375 exposure code into a conv.py output (river ov12a10 template).
Usage: gcport.py deen_gc2375.so stage1.so out.so
- calc  (deen 0x1020..0x1080, incl. literal floats) -> 0x2014 (template calc slot, same entry 0x2015)
- fill  (deen 0x1080..0x13cc, incl. literal pool)   -> 0x22f4 (over the template's unused C++
  unwinder; a C sensor lib never unwinds), dynsym oxygen_ov12a_sunny_fill_exposure_array -> 0x22f5
- fill's __android_log_print blx -> nops; its struct base pointer (literal 0x13c8, ldr r5 / add r5,pc
  at 0x11a2) re-aimed at river struct + 0x5ddc so [r5,#480/#484] hit the moved exp-reg fields."""
import struct, sys

deen_p, in_p, out_p = sys.argv[1:4]
D = open(deen_p, 'rb').read()
T = bytearray(open(in_p, 'rb').read())

CALC_D, CALC_E, CALC_R = 0x1020, 0x1080, 0x2014
FILL_D, FILL_E, FILL_R = 0x1080, 0x13cc, 0x22f4
assert (CALC_D - CALC_R) % 4 == 0 and (FILL_D - FILL_R) % 4 == 0
assert CALC_R + (CALC_E - CALC_D) <= 0x20e4
assert FILL_R + (FILL_E - FILL_D) <= 0x2ca0          # stays inside unwinder code region
T[CALC_R:CALC_R + CALC_E - CALC_D] = D[CALC_D:CALC_E]
T[FILL_R:FILL_R + FILL_E - FILL_D] = D[FILL_D:FILL_E]
mv = lambda a: a - FILL_D + FILL_R

# nop the log call
assert D[0x1098:0x109c] == bytes.fromhex('00f00aea')
T[mv(0x1098):mv(0x109c)] = bytes.fromhex('00bf00bf')
# struct pointer
assert D[0x11a2:0x11a4] == bytes.fromhex('7d44')       # add r5, pc
assert (struct.unpack_from('<I', D, 0x13c8)[0] + 0x11a6) == 0x2008
new_r5 = 0x4008 + 0x5ddc
struct.pack_into('<I', T, mv(0x13c8), new_r5 - (mv(0x11a2) + 4))
# sanity: the two fields the code reads hold gc2375's exposure/gain reg addrs
assert struct.unpack_from('<H', T, new_r5 + 480)[0] == struct.unpack_from('<H', D, 0x2008 + 480)[0]
assert struct.unpack_from('<H', T, new_r5 + 484)[0] == struct.unpack_from('<H', D, 0x2008 + 484)[0]

# dynsym: move the fill symbol
e_shoff, = struct.unpack_from('<I', T, 0x20)
e_shentsize, e_shnum = struct.unpack_from('<HH', T, 0x2e)
secs = [struct.unpack_from('<10I', T, e_shoff + i * e_shentsize) for i in range(e_shnum)]
dynsym = [s for s in secs if s[1] == 11][0]
dynstr = secs[dynsym[6]]
hit = 0
for i in range(dynsym[5] // 16):
    o = dynsym[4] + i * 16
    nm, val = struct.unpack_from('<II', T, o)
    name = T[dynstr[4] + nm:T.index(b'\0', dynstr[4] + nm)]
    if name == b'oxygen_ov12a_sunny_fill_exposure_array':
        assert val == 0x20e5
        struct.pack_into('<I', T, o + 4, FILL_R + 1); hit += 1
    if name == b'oxygen_ov12a_sunny_calculate_exposure':
        assert val == CALC_R + 1; hit += 1
assert hit == 2
open(out_p, 'wb').write(T)
print('wrote', out_p)

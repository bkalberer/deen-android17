"""Convert deen's 3.18-era libactuator_dw9714a_truly.so data into the G7/river layout, using
river's libactuator_dw9763.so as the binary template. Usage: conv_act.py deen.so tmpl.so out.so name
Layout (offsets from .data start; deen .data @0x2000, river @0x4000):
  0x004..0x160 header (module name, actuator name, i2c params)       same
  0x160        init setting count                                      same
  0x164        init settings: deen 7 words/entry, river 6 (drop last)
  tuning (ringing scenarios, initial code, regions, damping): deen 0x1bb4.. -> river 0x17f8..
  river 0x1c1c (0x7000 in every river actuator) kept from template"""
import struct, sys

deen_p, tmpl_p, out_p, name = sys.argv[1:5]
D = open(deen_p, 'rb').read()
T = bytearray(open(tmpl_p, 'rb').read())
DB, RB = 0x2000, 0x4000
d = D[DB:DB + 0x1fe8]
r = bytearray(0x1c20)
r[0:4] = T[RB:RB + 4]                 # R_ARM_RELATIVE slot
r[0x1c1c:0x1c20] = T[RB + 0x1c1c:RB + 0x1c20]
mapped = bytearray(len(d)); mapped[0:4] = b'\1' * 4


def cp(ds, de, rs):
    r[rs:rs + de - ds] = d[ds:de]
    mapped[ds:de] = b'\1' * (de - ds)


cp(0x004, 0x164, 0x004)
n = struct.unpack_from('<I', d, 0x160)[0]
assert 0 < n < 40, n
for i in range(n):
    e = struct.unpack_from('<7I', d, 0x164 + i * 28)
    assert e[6] == 0, e
    struct.pack_into('<6I', r, 0x164 + i * 24, *e[:6])
    mapped[0x164 + i * 28:0x164 + (i + 1) * 28] = b'\1' * 28
cp(0x1bb4, 0x1fd8, 0x17f8)
# actuator name field (0x44, 64 bytes)
r[0x44:0x84] = name.encode().ljust(64, b'\0')
lost = [hex(i) for i in range(0, len(d), 4) if not mapped[i] and d[i:i + 4] != bytes(4)]
print('init entries', n, 'unmapped:', lost)
assert not lost
T[RB:RB + 0x1c20] = r
open(out_p, 'wb').write(T)
print('wrote', out_p)

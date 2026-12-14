"""Convert deen's 3.18-era ov13855 sensor_lib_t (libmmcamera_ov13855_f13855ab.so) into the
G7/river 4.9-era layout, using river's libmmcamera_mot_ov12a10.so as the binary template
(its code: sensor_open_lib, calculate_exposure, fill_exposure_array; ov12a10 and ov13855 share
the OV gain format and exposure/gain/frame-length register layout).

Layout map (struct offsets) was derived by aligning deen vs river s5k4h7 and ov13855 vs ov12a10:
see the segment table below. Usage: conv.py deen.so template.so out.so"""
import struct, sys

deen_p, tmpl_p, out_p = sys.argv[1:4]
D = open(deen_p, 'rb').read()
T = bytearray(open(tmpl_p, 'rb').read())
DB, DS = 0x2008, 0x8aa28          # deen struct file offset / size
RB, RS = 0x4008, 0xc4e28          # river struct file offset / size
KEEP = (0xaf5f4, 0xaf5f8)         # river exposure fn-pointer slots (R_ARM_ABS32): keep template bytes

d = D[DB:DB + DS]
r = bytearray(RS)
for k in KEEP:
    r[k:k + 4] = T[RB + k:RB + k + 4]
mapped = bytearray(DS)            # which deen bytes were carried over


def cp(ds, de, rs):
    assert rs + (de - ds) <= RS
    r[rs:rs + de - ds] = d[ds:de]
    for i in range(ds, de):
        mapped[i] = 1


# name + slave info (addr, freq, addr_type, id reg/id)
cp(0x000, 0x034, 0x000)
# id mask + power-up / power-down arrays (12 x 16B each + sizes)
cp(0x034, 0x1c4, 0x034 + 0x5dcc)
# sensor property / output reg addrs / exp-gain info (river inserts 0x10 before)
cp(0x1cc, 0x214, 0x1cc + 0x5ddc)
# aec info ... start/stop/groupon/groupoff/embedded/frame-sync arrays (river inserts 0x20 before)
cp(0x22c, 0x2118, 0x22c + 0x5dfc)
# test pattern + effect info ... up to init settings (river inserts one 0x330 reg array before)
cp(0x2118, 0x3dfc, 0x2118 + 0x612c)
# init_settings_array and res_settings_array: 14 reg arrays each; deen 2048 regs, river 3000
for base_d, base_r, size_d, size_r in ((0x3dfc, 0x9f28, 0x3bedc, 0x5c088),
                                       (0x3bee0, 0x5c08c, 0x73fc0, 0xae1ec)):
    for k in range(14):
        ds, rs = base_d + k * 0x4010, base_r + k * 0x5dd0
        cp(ds, ds + 0x4000, rs)                    # reg_setting_a[]
        cp(ds + 0x4000, ds + 0x4010, rs + 0x5dc0)  # size, addr_type, data_type, delay
    cp(size_d, size_d + 4, size_r)                 # number of arrays
mapped[0x73fc4:0x73fc8] = b'\1' * 4                # alignment padding in deen
# out_info_array: 14 entries, deen 0x40 bytes, river 0x60 (adds u64 data_rate at +0x58)
for i in range(14):
    ds, rs = 0x73fc8 + i * 0x40, 0xae1f0 + i * 0x60
    cp(ds, ds + 0x40, rs)
    r[rs + 0x38:rs + 0x40] = bytes(8)              # is_pdaf_supported = 0 (no PDAF stack)
    x = struct.unpack_from('<H', r, rs)[0]
    if x:
        op = struct.unpack_from('<I', r, rs + 0xc)[0]
        struct.pack_into('<Q', r, rs + 0x58, op * 10)   # data_rate = op_pixel_clk * RAW10
        if struct.unpack_from('<f', r, rs + 0x34)[0] == 0.0:
            struct.pack_into('<f', r, rs + 0x34, 1.0)  # scale_factor
# out size, csi params, csid lut, crop params, ..., exposure table (fn ptrs kept from template)
cp(0x74348, 0x7520c, 0x74348 + 0x3a3e8)
mapped[0x7520c:0x75214] = b'\1' * 8
cp(0x75214, 0x75280, 0x75214 + 0x3a3e8)
# adc readout time, noise coeffs, pdaf config, ... (river inserts 0x10 after the fn table)
cp(0x75280, 0x8a9c4, 0x75280 + 0x3a3f8)
cp(0x8a9c4, 0x8aa28, 0x8a9c4 + 0x3a3fc)

lost = [i for i in range(0, DS, 4) if not mapped[i] and d[i:i + 4] != bytes(4)]
print('unmapped nonzero deen words:', ['%x' % i for i in lost])
assert not lost
for k in KEEP:
    assert r[k:k + 4] == T[RB + k:RB + k + 4]
T[RB:RB + RS] = r

# fill_exposure_array: skip ov12a10-only 0x3826/0x3827 writes by starting groupoff at idx+7
pat = bytes.fromhex('04f10902')       # add.w r2, r4, #9
i = T.find(pat, 0x2000, 0x2400)
assert i == 0x2286 and T.count(pat, 0x2000, 0x2400) == 1, hex(i)
T[i:i + 4] = bytes.fromhex('04f10702')  # add.w r2, r4, #7
open(out_p, 'wb').write(T)
print('wrote', out_p, len(T))

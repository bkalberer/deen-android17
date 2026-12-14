#!/usr/bin/env python3
"""libui: some Android 17 builds skip the HIDL Gralloc3/2 mappers when the device API level is > 35,
but deen's vendor only has mapper 2.1. Finds every 'bl android_get_device_api_level; cmp w0, #35;
b.gt' in /system/lib64/libui.so and NOPs the b.gt (in place in the image, via imgpatch.py).
Builds that already ignore the API level (eyzner 20261210) have none: nothing is changed.
usage: uipatch.py SYSTEM.img"""
import os, struct, subprocess, sys, tempfile
img = sys.argv[1]
d = tempfile.mkdtemp()
f = os.path.join(d, 'libui.so')
subprocess.run(['debugfs', '-R', 'dump /system/lib64/libui.so %s' % f, img], capture_output=True)
b = open(f, 'rb').read()
w = struct.unpack_from('<%dI' % (len(b) // 4), b)
sites = [(i + 1) * 4 for i in range(1, len(w) - 1)
         if w[i] == 0x71008c1f and (w[i + 1] & 0xff00001f) == 0x5400000c and (w[i - 1] & 0xfc000000) == 0x94000000]
if not sites:
    print('uipatch: no API>35 gralloc checks in this libui, nothing to do')
for s in sites:
    subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'imgpatch.py'),
                    img, '/system/lib64/libui.so', '%x' % s, b[s:s + 4].hex(), '1f2003d5'], check=True)
    print('uipatch: %#x b.gt -> nop' % s)

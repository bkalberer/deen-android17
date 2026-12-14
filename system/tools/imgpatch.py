"""In-place byte patch of a file inside an ext4 image (no resize, same blocks).
usage: imgpatch.py IMAGE /path/in/image OFFSET_HEX OLD_HEX NEW_HEX
Finds the physical block with debugfs bmap, checks OLD bytes, writes NEW into the image and prints
the absolute byte offset so the same write can be done on the device partition."""
import subprocess, sys
img, path, off, old, new = sys.argv[1], sys.argv[2], int(sys.argv[3], 16), bytes.fromhex(sys.argv[4]), bytes.fromhex(sys.argv[5])
assert len(old) == len(new)
BS = 4096
assert (off % BS) + len(old) <= BS, 'patch crosses a block boundary'
out = subprocess.run(['debugfs', '-R', 'bmap %s %d' % (path, off // BS), img],
                     capture_output=True, text=True).stdout.strip()
pblk = int(out.split()[-1])
abs_off = pblk * BS + off % BS
with open(img, 'r+b') as f:
    f.seek(abs_off); cur = f.read(len(old))
    if cur == new:
        print('already patched')
    else:
        assert cur == old, 'unexpected bytes %s' % cur.hex()
        f.seek(abs_off); f.write(new); print('patched')
print('DEVOFF=%d NEW=%s' % (abs_off, new.hex()))

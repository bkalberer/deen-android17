"""Rebuild an APEX zip with a new apex_payload.img / apex_pubkey, keeping the other entries and
the original APK signing block (system-partition APEX certs are read without digest checks).
usage: apexzip.py ORIG.apex NEW_PAYLOAD NEW_PUBKEY OUT.apex"""
import struct, sys, zipfile

orig, payload, pubkey, outp = sys.argv[1:5]
zin = zipfile.ZipFile(orig)
raw = open(orig, 'rb').read()
eocd = raw.rfind(b'PK\x05\x06')
cd_size, cd_off = struct.unpack_from('<II', raw, eocd + 12)
sig_block = b''
if raw[cd_off - 16:cd_off] == b'APK Sig Block 42':
    bsz = struct.unpack_from('<Q', raw, cd_off - 24)[0]
    sig_block = raw[cd_off - bsz - 8:cd_off]
print('signing block', len(sig_block))

with zipfile.ZipFile(outp, 'w') as z:
    for info in zin.infolist():
        if info.filename == 'apex_payload.img':
            data = open(payload, 'rb').read()
        elif info.filename == 'apex_pubkey':
            data = open(pubkey, 'rb').read()
        else:
            data = zin.read(info)
        zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        zi.compress_type = info.compress_type
        zi.external_attr = info.external_attr
        if info.compress_type == zipfile.ZIP_STORED:
            # 4 KiB-align stored data (apexd loop-mounts the payload in place)
            hdr = 30 + len(info.filename.encode())
            pos = z.fp.tell() + hdr + 6
            pad = (-pos) % 4096
            zi.extra = struct.pack('<HH', 0xD935, pad + 2) + struct.pack('<H', 4096) + b'\0' * pad
        z.writestr(zi, data)

new = open(outp, 'rb').read()
eocd = new.rfind(b'PK\x05\x06')
cd_size, cd_off = struct.unpack_from('<II', new, eocd + 12)
new = bytearray(new[:cd_off] + sig_block + new[cd_off:])
struct.pack_into('<I', new, eocd + len(sig_block) + 16, cd_off + len(sig_block))
open(outp, 'wb').write(new)
z = zipfile.ZipFile(outp)
for i in z.infolist():
    print(i.filename, i.compress_type, i.header_offset, i.file_size)
p = z.getinfo('apex_payload.img')
data_off = p.header_offset + 30 + len(p.filename) + len(new[p.header_offset + 30 + len(p.filename):][:0])
ln, le = struct.unpack_from('<HH', new, p.header_offset + 26)
print('payload data offset', p.header_offset + 30 + ln + le, 'aligned', (p.header_offset + 30 + ln + le) % 4096 == 0)
assert z.testzip() is None

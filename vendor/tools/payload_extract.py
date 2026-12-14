#!/usr/bin/env python3
"""Extract partition images from a full A/B OTA (payload.bin, or the ROM zip that contains it).

Usage: payload_extract.py ROM.zip|payload.bin              (lists partitions)
       payload_extract.py ROM.zip|payload.bin OUTDIR partition ...

Only full OTAs are supported (REPLACE, REPLACE_BZ, REPLACE_XZ, ZERO), which is what a ROM zip is.
No third-party modules: the manifest's protobuf is decoded by hand. Every image is checked
against the sha256 the manifest records for it.
"""
import bz2, hashlib, lzma, os, struct, sys, zipfile


def varint(b, i):
    v = s = 0
    while True:
        c = b[i]; i += 1
        v |= (c & 0x7f) << s; s += 7
        if c < 0x80:
            return v, i


def fields(b):
    """protobuf message -> list of (field number, value); value is int or bytes"""
    i, out = 0, []
    while i < len(b):
        key, i = varint(b, i)
        f, t = key >> 3, key & 7
        if t == 0:
            v, i = varint(b, i)
        elif t == 2:
            n, i = varint(b, i); v = b[i:i + n]; i += n
        elif t == 1:
            v = b[i:i + 8]; i += 8
        elif t == 5:
            v = b[i:i + 4]; i += 4
        else:
            raise ValueError('wire type %d' % t)
        out.append((f, v))
    return out


def first(fl, n, d=None):
    return next((v for f, v in fl if f == n), d)


def open_payload(path):
    if zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        info = z.getinfo('payload.bin')
        if info.compress_type != zipfile.ZIP_STORED:
            sys.exit('payload.bin is compressed inside the zip; unzip it first')
        fh = open(path, 'rb')
        fh.seek(info.header_offset)
        h = fh.read(30)
        base = info.header_offset + 30 + struct.unpack('<H', h[26:28])[0] + struct.unpack('<H', h[28:30])[0]
        return fh, base
    return open(path, 'rb'), 0


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    fh, base = open_payload(sys.argv[1]); out = sys.argv[2] if len(sys.argv) > 2 else '.'; want = sys.argv[3:]
    fh.seek(base)
    magic, ver, msize = struct.unpack('>4sQQ', fh.read(20))
    if magic != b'CrAU' or ver != 2:
        sys.exit('not a payload.bin (v2)')
    sigsize = struct.unpack('>I', fh.read(4))[0]
    man = fields(fh.read(msize))
    data = base + 24 + msize + sigsize
    bs = first(man, 3, 4096)
    parts = []
    for f, v in man:
        if f != 13:
            continue
        p = fields(v)
        info = fields(first(p, 7, b''))
        parts.append((first(p, 1).decode(), first(info, 1), first(info, 2), [fields(o) for f2, o in p if f2 == 8]))
    if not want:
        for name, size, _, ops in parts:
            print('%-20s %12d bytes  %d ops' % (name, size, len(ops)))
        return
    os.makedirs(out, exist_ok=True)
    for name, size, sha, ops in parts:
        if name not in want:
            continue
        dst = os.path.join(out, name + '.img')
        with open(dst, 'wb') as o:
            o.truncate(size)
            for op in ops:
                t = first(op, 1, 0)
                off, ln = first(op, 2, 0), first(op, 3, 0)
                ext = [fields(e) for f2, e in op if f2 == 6]
                if t == 6:                      # ZERO
                    blob = None
                else:
                    fh.seek(data + off); blob = fh.read(ln)
                    if t == 1:
                        blob = bz2.decompress(blob)
                    elif t == 8:
                        blob = lzma.decompress(blob)
                    elif t != 0:
                        sys.exit('%s: operation type %d is not a full-OTA operation' % (name, t))
                pos = 0
                for e in ext:
                    start, n = first(e, 1, 0), first(e, 2, 0)
                    o.seek(start * bs)
                    if blob is None:
                        o.write(b'\0' * (n * bs))
                    else:
                        o.write(blob[pos:pos + n * bs]); pos += n * bs
        h = hashlib.sha256()
        with open(dst, 'rb') as i:
            for chunk in iter(lambda: i.read(1 << 20), b''):
                h.update(chunk)
        ok = sha is None or h.digest() == sha
        print('%-12s %s  %s' % (name, 'OK' if ok else 'HASH MISMATCH', dst))
        if not ok:
            sys.exit(1)
    missing = set(want) - {p[0] for p in parts}
    if missing:
        sys.exit('not in payload: ' + ' '.join(sorted(missing)))


if __name__ == '__main__':
    main()

"""SD card images for Dolphin: FAT32, with files in the top folder."""
import struct


def short(name):
    """The old 8.3 name, which is all that boot files need."""
    base, _, ext = name.upper().rpartition('.')
    if not 0 < len(base) <= 8 or len(ext) > 3 or not (base + ext).replace('_', '').replace('-', '').isalnum(): raise SystemExit(f'{name}: only names of up to 8 letters with an ending of up to 3')
    return base.ljust(8).encode() + ext.ljust(3).encode()


def make(f, size=256, files=None):
    if not 64 <= size <= 2048: raise SystemExit('Between 64 and 2048 MB, please')
    total = size * 2048; per = 1 if size <= 256 else 8; fat = (total // per * 4 + 511) // 512; unit = per * 512
    boot = bytearray(512); boot[:11] = b'\xeb\x58\x90GCDEV   '; boot[510:] = b'\x55\xaa'
    struct.pack_into('<HBHBHHBHHHII', boot, 11, 512, per, 32, 2, 0, 0, 0xf8, 0, 63, 255, 0, total); struct.pack_into('<IHHIHH', boot, 36, fat, 0, 0, 2, 1, 6)
    boot[64:67] = b'\x80\0\x29'; boot[67:71] = b'gcdv'; boot[71:90] = b'GCDEV      FAT32   '
    info = bytearray(512); info[:4] = b'RRaA'; info[484:488] = b'rrAa'; struct.pack_into('<II', info, 488, 0xffffffff, 0xffffffff); info[510:] = b'\x55\xaa'
    chain = [0x0ffffff8, 0x0fffffff, 0x0fffffff]; folder = b''; data = []
    for name, b in (files or {}).items():
        n = -(-len(b) // unit); first = len(chain) if n else 0; chain += [*range(first + 1, first + n), 0x0fffffff] if n else []; data.append((first, b))
        folder += short(name) + struct.pack('<BBBHHHHHHHI', 0x20, 0, 0, 0, 0x5b21, 0x5b21, first >> 16, 0, 0x5b21, first & 0xffff, len(b))
    if len(folder) > unit: raise SystemExit('Too many files for this simple card')
    if len(chain) * per > total - 32 - 2 * fat: raise SystemExit('The files do not fit')
    table = struct.pack(f'<{len(chain)}I', *chain); start = 32 + 2 * fat
    with open(f, 'xb') as o:
        o.truncate(total * 512)
        for at, d in ((0, boot), (1, info), (6, boot), (7, info), (32, table), (32 + fat, table), (start, folder), *((start + (c - 2) * per, b) for c, b in data)):
            if d: o.seek(at * 512); o.write(d)

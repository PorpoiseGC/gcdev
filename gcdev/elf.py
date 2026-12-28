"""Big-endian ELF32: data symbols, settings, a stripped copy, and turning addresses into names."""
import bisect, re, struct
from pathlib import Path

ARGS_MARK = b'GCDEV_ARGS\0'


class Elf:
    def __init__(self, path):
        self.path = Path(path); b = self.bytes = self.path.read_bytes()
        if b[:6] != b'\x7fELF\x01\x02': raise SystemExit(f'{path} is not a GameCube ELF')
        shoff, = struct.unpack_from('>I', b, 32); size, count = struct.unpack_from('>HH', b, 46)
        sec = [struct.unpack_from('>10I', b, shoff + i * size) for i in range(count)]
        self.data, funcs = {}, {}
        for s in sec:
            if s[1] != 2: continue
            strings = sec[s[6]][4]
            for off in range(s[4], s[4] + s[5], 16):
                name, value, length, info = struct.unpack_from('>IIIB', b, off); at = strings + name
                n = b[at:b.index(b'\0', at)].decode(errors='replace')
                if info & 15 == 1: self.data[n] = (value, length)
                elif info & 15 == 2 or (info & 15 == 0 and value and n and not n.startswith(('.', '$')) and struct.unpack_from('>H', b, off + 14)[0] in range(1, 0xff00) and sec[struct.unpack_from('>H', b, off + 14)[0]][2] & 4):
                    if value not in funcs or length: funcs[value] = (n, length)
        self.starts = sorted(funcs); self.funcs = funcs
        self.sections = [(s[3], s[3] + s[5], s[4]) for s in sec if s[3] and s[1] == 1]
        self.text = [(s[3], s[3] + s[5]) for s in sec if s[2] & 4]

    def address(self, name):
        """`yaw`, or `player+8` for a field or array element."""
        base, _, off = name.partition('+')
        if base not in self.data: raise SystemExit(f'No variable called {base} in {self.path.name}. It must be global or static, and the compiler must have kept it in memory.')
        return self.data[base][0] + int(off or '0', 0)

    def function(self, pc):
        if not any(a <= pc < b for a, b in self.text): return None
        i = bisect.bisect_right(self.starts, pc) - 1
        return re.sub(r'\.(isra|constprop|part|cold)\.?\d*|\.lto_priv\.\d+', '', self.funcs[self.starts[i]][0]) if i >= 0 else None   # names the compiler gives its own variants

    def callers(self, name):
        """Functions that call `name` directly."""
        at = {a for a, (n, _) in self.funcs.items() if n == name}; out = set()
        for lo, hi, off in self.sections:
            if not self.function(lo) and not any(lo <= a < hi for a, _ in self.text): continue
            for i, (w,) in enumerate(struct.iter_unpack('>I', self.bytes[off:off + (hi - lo & ~3)])):
                if w >> 26 == 18 and w & 3 == 1:                                                      # bl
                    d = w & 0x3fffffc; d -= (d & 0x2000000) << 1
                    if lo + i * 4 + d in at: out.add(self.function(lo + i * 4))
        return out

    def read(self, address, n):
        at = next((o + address - a for a, b, o in self.sections if a <= address < b), None); return None if at is None else self.bytes[at:at + n]

    def with_args(self, args):
        """The program with settings written into the runtime's buffer, without debug sections. None if it was built without gcdev."""
        b = bytearray(self.bytes); at = b.find(ARGS_MARK)
        if at < 0: return None
        text = ';'.join(f'{k}={v}' for k, v in args.items()).encode()
        if len(text) > 255: raise SystemExit('Too many settings for the program (255 bytes at most)')
        b[at:at + 256] = text.ljust(256, b'\0')
        return bytes(b)

    @staticmethod
    def loadable(b):
        """Drop everything the loader does not need, so less has to cross the network."""
        phoff, = struct.unpack_from('>I', b, 28); size, count = struct.unpack_from('>HH', b, 42)
        end = max([phoff + size * count] + [o + n for t, o, _, _, n in (struct.unpack_from('>5I', b, phoff + i * size) for i in range(count)) if t == 1])
        out = bytearray(b[:end]); struct.pack_into('>I', out, 32, 0); struct.pack_into('>HH', out, 48, 0, 0)
        return bytes(out)

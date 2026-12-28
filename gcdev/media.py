"""Pictures and video."""
import struct, subprocess, zlib

FONT = '/System/Library/Fonts/Supplemental/Arial.ttf'


def png(path, w, h, rgb):
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    rows = b''.join(b'\0' + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows, 6)) + chunk(b'IEND', b''))


def yuyv_png(data, w, h, path):
    """The console's framebuffer holds two pixels in four bytes: Y0 Cb Y1 Cr."""
    clamp = [0] * 512 + list(range(256)) + [255] * 768; out = bytearray(w * h * 3); o = 0
    for i in range(0, w * h * 2, 4):
        y0, cb, y1, cr = data[i:i + 4]; cb -= 128; cr -= 128
        r, g, b = (409 * cr) >> 8, -((100 * cb + 208 * cr) >> 8), (516 * cb) >> 8
        for y in (y0, y1):
            y = (298 * (y - 16)) >> 8; out[o] = clamp[y + r + 512]; out[o + 1] = clamp[y + g + 512]; out[o + 2] = clamp[y + b + 512]; o += 3
    png(path, w, h, bytes(out))


def video(files, times, t0, wall, steps, out, tmp, prefix=''):
    """Real-time video from frame files; each step's title is laid under the span it covers."""
    first = times[files[0]]; ends = [times[f] for f in files[1:]] + [max(t0 + wall, times[files[-1]] + .1)]
    (tmp / 'frames.txt').write_text(''.join(f"file '{f}'\nduration {max(e - times[f], .001):.4f}\n" for f, e in zip(files, ends)) + f"file '{files[-1]}'\n")
    caps, last, chain = [], 'p', '[0:v]scale=640:480,setsar=1,fps=30,pad=640:524:0:0:0x0f1115[p]'
    at = lambda s: max(0, t0 + s['at'] - first)
    for i, s in enumerate(steps):
        cap = tmp / f'cap{i}.png'; text = f"{prefix}{s['n']}. {s['title']}".replace('\\', '\\\\').replace('%', '%%')
        subprocess.run(['magick', '-size', '640x44', 'xc:#0f1115', '-font', FONT, '-pointsize', '17', '-fill', 'white', '-gravity', 'West', '-annotate', '+12+0', text, cap], check=True)
        end = at(steps[i + 1]) if i + 1 < len(steps) else 1e6
        caps += ['-i', cap]; chain += f";[{last}][{i + 1}:v]overlay=0:H-h:enable='gte(t,{at(s):.3f})*lt(t,{end:.3f})'[v{i}]"; last = f'v{i}'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', tmp / 'frames.txt', *caps, '-filter_complex', chain, '-map', f'[{last}]', '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], check=True)


def read_console(path, font):
    """Text of a libogc console screen, matched against the program's own 8x16 font (4096 bytes). Works for any program, since the font is linked in with the crash screen."""
    raw = subprocess.run(['magick', path, '-resize', '640x480!', '-colorspace', 'Gray', '-depth', '8', 'gray:-'], stdout=subprocess.PIPE, check=True).stdout
    rows = [int(''.join('1' if v > 127 else '0' for v in raw[y * 640:(y + 1) * 640]), 2) for y in range(480)]
    glyphs = {font[c * 16:c * 16 + 16]: chr(c) for c in range(126, 31, -1)}; blank = bytes(16)
    def cell(x, y): s = 632 - x; return bytes((r >> s) & 255 for r in rows[y:y + 16])
    def score(o): return sum(c != blank and c in glyphs for y in range(o[1], 465, 16) for c in (cell(x, y) for x in range(o[0], 633, 8)))
    ox, oy = max(((x, y) for x in range(8) for y in range(16)), key=score)
    if score((ox, oy)) < 40: return ''
    def nearest(c):
        if c in glyphs: return glyphs[c]
        n = int.from_bytes(c); d, ch = min(((int.from_bytes(g) ^ n).bit_count(), ch) for g, ch in glyphs.items()); return ch if d <= 10 else '?'
    return '\n'.join(''.join(nearest(cell(x, y)) for x in range(ox, 633, 8)).rstrip() for y in range(oy, 465, 16)).strip()


def difference(a, b, out, ignore=()):
    """Share of pixels that differ visibly, and a picture of where."""
    cover = [x for r in ignore for x in ('-draw', f'rectangle {r[0]},{r[1]} {r[0] + r[2] - 1},{r[1] + r[3] - 1}')]; side = lambda f: ['(', str(f), '-fill', 'black', *cover, ')']
    size = [subprocess.run(['magick', 'identify', '-format', '%w %h', f], stdout=subprocess.PIPE, text=True, check=True).stdout.split() for f in (a, b)]
    if size[0] != size[1]: return 1.0
    r = subprocess.run(['magick', *side(a), *side(b), '-metric', 'AE', '-fuzz', '2%', '-compare', '-format', '%[distortion]', '-write', 'info:', str(out)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if r.returncode or not r.stdout: raise RuntimeError(r.stderr)
    v = float(r.stdout); return v if v <= 1 and '.' in r.stdout else v / (int(size[0][0]) * int(size[0][1]))


def colors(f): return int(subprocess.run(['magick', 'identify', '-format', '%k', str(f)], stdout=subprocess.PIPE, text=True, check=True).stdout)

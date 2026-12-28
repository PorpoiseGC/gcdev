"""Pictures, sound and video."""
import array, bisect, os, struct, subprocess, time, wave, zlib

FONT = next((f for f in ('/System/Library/Fonts/Supplemental/Arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf') if os.path.exists(f)), 'Arial')      # a Mac's, or Linux's for GitHub's checks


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


class Sound:
    """What a program played, from the files that Dolphin writes. It is also the clock of the film: Dolphin runs a little faster and slower all the time, and so do its pictures, but the console plays an exact number of samples in a second."""
    PAUSE = .5            # seconds without a new sample: the program stopped its sound, so the Mac's clock counts
    HEAD = 44             # bytes before the samples in a WAV file

    def __init__(self, folder): self.folder, self.grew, self.open = folder, {}, True

    def watch(self):
        """Notes when each file grows. Runs beside the program, until `open` is false."""
        while self.open: self.look(time.time()); time.sleep(.004)

    def look(self, now):
        for f in self.folder.glob('*dspdump*.wav') if self.folder.exists() else ():      # Dolphin starts a new file when the program changes the rate
            size = max(0, f.stat().st_size - self.HEAD) // 4; g = self.grew.setdefault(f, [])
            if size and (not g or size > g[-1][1]): g.append((now, size))

    def finish(self, out, end):
        """Writes the sound of the whole film, which ends at `end`. Returns the file, or None if the program was silent, and a function that turns the Mac's time into the film's."""
        self.open = False; pieces, clock = [], []
        for f, g in sorted(self.grew.items(), key=lambda x: x[1][0][0] if x[1] else 0):
            rate = struct.unpack_from('<I', f.read_bytes()[:self.HEAD], 24)[0]; begun = 0
            for now, size in g:
                long = (size - begun) / rate; before, there = clock[-1] if clock else (now, now); quiet = not clock or now - before > max(self.PAUSE, 2 * long)
                there += now - before if quiet else long; clock.append((now, there)); pieces.append((there - long, rate, f, begun, size)); begun = size
        if not pieces: return None, lambda t: t
        macs = [c[0] for c in clock]

        def film(t):
            i = bisect.bisect_right(macs, t)
            if i in (0, len(clock)): m, f = clock[min(i, len(clock) - 1)]; return t + f - m
            (m, f), (n, g) = clock[i - 1:i + 1]; return f + (g - f) * (t - m) / max(n - m, 1e-9)

        return self.write(pieces, out, film(end)), film

    def write(self, pieces, out, end):
        """One WAV file that starts at the time self.first."""
        rate = max(p[1] for p in pieces); self.first = pieces[0][0]; all_of_it = bytearray(4 * max(1, round((end - self.first) * rate))); bodies = {}
        runs = []                                                                         # pieces that follow each other without a gap are copied as one, so no sample is lost to rounding
        for at, r, f, a, b in pieces:
            if runs and runs[-1][2] == f and runs[-1][4] == a and abs(runs[-1][0] + (a - runs[-1][3]) / r - at) < .001: runs[-1][4] = b
            else: runs.append([at, r, f, a, b])
        for at, r, f, a, b in runs:
            body = bodies.setdefault(f, f.read_bytes()[self.HEAD:])[4 * a:4 * b]
            if r != rate: both = array.array('I', body); body = array.array('I', (both[int(i * r / rate)] for i in range(int(len(both) * rate / r)))).tobytes()
            to = 4 * round((at - self.first) * rate); body = body[:max(0, len(all_of_it) - to)]; all_of_it[to:to + len(body)] = body
        if not any(all_of_it): return None
        with wave.open(str(out), 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate); w.writeframes(bytes(all_of_it))
        return out


def video(files, times, t0, wall, steps, out, tmp, prefix='', sound=None):
    """Real-time video from frame files; each step's title is laid under the span it covers. With a `Sound`, the film has what the program played, and follows its clock."""
    heard, film = sound.finish(tmp / 'sound.wav', max(t0 + wall, times[files[-1]] + .1)) if sound else (None, lambda t: t)
    times = {f: film(times[f]) for f in files}; steps = [s | {'at': film(t0 + s['at']) - film(t0)} for s in steps]; wall = film(t0 + wall) - film(t0); t0 = film(t0)
    first = times[files[0]]; ends = [times[f] for f in files[1:]] + [max(t0 + wall, times[files[-1]] + .1)]
    (tmp / 'frames.txt').write_text(''.join(f"file '{f}'\nduration {max(e - times[f], .001):.4f}\n" for f, e in zip(files, ends)) + f"file '{files[-1]}'\n")
    caps, last, chain = [], 'p', '[0:v]scale=640:480,setsar=1,fps=30,pad=640:524:0:0:0x0f1115[p]'
    at = lambda s: max(0, t0 + s['at'] - first)
    for i, s in enumerate(steps):
        cap = tmp / f'cap{i}.png'; text = f"{prefix}{s['n']}. {s['title']}".replace('\\', '\\\\').replace('%', '%%')
        subprocess.run(['magick', '-size', '640x44', 'xc:#0f1115', '-font', FONT, '-pointsize', '17', '-fill', 'white', '-gravity', 'West', '-annotate', '+12+0', text, cap], check=True)
        end = at(steps[i + 1]) if i + 1 < len(steps) else 1e6
        caps += ['-i', cap]; chain += f";[{last}][{i + 1}:v]overlay=0:H-h:enable='gte(t,{at(s):.3f})*lt(t,{end:.3f})'[v{i}]"; last = f'v{i}'
    audio = []
    if heard:
        late = sound.first - first; n = 1 + len(steps); caps += ['-i', heard]                  # the program may play before its first picture, or after it
        chain += f";[{n}:a]" + (f'adelay={late * 1000:.0f}:all=1' if late > 0 else f'atrim=start={-late:.4f},asetpts=PTS-STARTPTS') + ',aresample=48000[a]'; audio = ['-map', '[a]', '-c:a', 'aac', '-b:a', '160k']
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', tmp / 'frames.txt', *caps, '-filter_complex', chain, '-map', f'[{last}]', *audio, '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], check=True)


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

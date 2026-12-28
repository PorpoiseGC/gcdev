"""The files people download: a disc image, a memory card file, an SD card zip and a banner."""
import struct, subprocess, zipfile, zlib
from .project import HOME, sh

REGIONS = {'NTSC-J': (0, 'J'), 'NTSC-U': (1, 'E'), 'PAL': (2, 'P')}
up = lambda n, a: (n + a - 1) // a * a


def rgb5a3(png, w, h):
    """The GameCube's own pixel format, in tiles of 4 by 4."""
    raw = subprocess.run(['magick', png, '-background', 'black', '-alpha', 'remove', '-resize', f'{w}x{h}!', '-depth', '8', 'rgb:-'], stdout=subprocess.PIPE, check=True).stdout; out = bytearray()
    for ty in range(0, h, 4):
        for tx in range(0, w, 4):
            for y in range(ty, ty + 4):
                for x in range(tx, tx + 4): r, g, b = raw[(y * w + x) * 3:][:3]; out += struct.pack('>H', 0x8000 | r >> 3 << 10 | g >> 3 << 5 | b >> 3)
    return bytes(out)


def make_picture(to, title, w, h):
    """The title on a dark ground. The name chooses the colour, so ten programs in a loader do not look alike."""
    from .media import FONT
    subprocess.run(['magick', '-size', f'{w}x{h}', f'xc:hsl({zlib.crc32(title.encode()) % 360},45%,22%)', '(', '-size', f'{w - 8}x{h - 8}', '-background', 'none', '-fill', 'white', '-font', FONT, '-gravity', 'center', f'caption:{title}', ')', '-gravity', 'center', '-composite', to], check=True)


def banner(png, title, author, description):
    text = lambda s, n: s.encode('latin-1', 'replace')[:n - 1].ljust(n, b'\0')
    return b'BNR1' + bytes(28) + rgb5a3(png, 96, 32) + text(title, 32) + text(author, 32) + text(title, 64) + text(author, 64) + text(description, 128)


def sections(dol):
    """[(offset in file, address, size)] of a DOL that is safe to load."""
    if len(dol) < 256: raise SystemExit('Not a DOL')
    v = struct.unpack('>54I', dol[:216]); s = [(v[i], v[18 + i], v[36 + i]) for i in range(18) if v[36 + i]]
    for off, at, size in s:
        if off + size > len(dol) or off % 4 or at % 32: raise SystemExit(f'Bad section at 0x{at:08x}: discs need sections aligned to 32 bytes')
    return s


def disc(project, dol, bnr, title, region, serial):
    """A disc image: header, apploader, program, file list, banner. Small, since only the used part is kept."""
    top = max(a + n for _, a, n in sections(dol))
    if top > 0x81200000: raise SystemExit(f'The program reaches 0x{top:08x}, over the disc loader at 0x81200000. Too big for this kind of disc image.')
    work = project.out / 'disc'; work.mkdir(parents=True, exist_ok=True); d = HOME / 'gcdev/disc'
    r = project.run(f"PATH=$PATH:/opt/devkitpro/devkitPPC/bin; powerpc-eabi-gcc -Os -mcpu=750 -meabi -mno-sdata -msoft-float -ffreestanding -fno-builtin -nostdlib -Wall -T '{d}/apploader.ld' '{d}/apploader.c' -o '{work}/apploader.elf' && powerpc-eabi-objcopy -O binary --set-section-flags .all=alloc,load,contents '{work}/apploader.elf' '{work}/apploader.bin'")
    if r.returncode: raise SystemExit(r.stdout)
    app = (work / 'apploader.bin').read_bytes(); app = app.ljust(up(len(app), 32), b'\0'); code, letter = REGIONS[region]
    app = b'2026/12/27'.ljust(16, b'\0') + struct.pack('>IIII', 0x81200000, len(app), 0, 0) + app
    dol_at = up(0x2440 + len(app), 0x800); fst_at = up(dol_at + len(dol), 0x800); fst = struct.pack('>III', 1 << 24, 0, 2) + struct.pack('>III', 0, 0, len(bnr)) + b'opening.bnr\0'; bnr_at = up(fst_at + len(fst), 0x800)
    fst = fst[:16] + struct.pack('>I', bnr_at) + fst[20:]; img = bytearray(up(bnr_at + len(bnr), 0x8000))
    def put(at, b): img[at:at + len(b)] = b
    put(0, (serial[:3] + letter + '00').encode()); put(0x1c, struct.pack('>I', 0xc2339f3d)); put(0x20, title.encode('ascii', 'replace')[:0x3df]); put(0x420, struct.pack('>IIII', dol_at, fst_at, len(fst), len(fst)))
    put(0x440, struct.pack('>IIIIIIIII', 0, 0x01800000, 0, 0, 0, 0, code, 1, 0)); put(0x2440, app); put(dol_at, dol); put(fst_at, fst); put(bnr_at, bnr); return bytes(img)


def card_file(dol, icon_png, title, when, name='boot.dol'):
    """A memory card save holding the program, which save-game exploits start. The save's text and icon sit between the program's header and its first section, so the DOL's offsets move along."""
    gap = 0x40 + 32 * 32 * 2; first = min(o for o, _, _ in sections(dol))
    if first < 0x100: raise SystemExit('The first section overlaps the header')
    head = bytearray(dol[:0x100])
    for i in range(18):
        if struct.unpack_from('>I', head, 144 + i * 4)[0]: struct.pack_into('>I', head, i * 4, struct.unpack_from('>I', head, i * 4)[0] + gap)
    text = lambda s: s.encode('ascii', 'replace')[:31].ljust(32, b'\0')
    data = bytes(head) + text(title) + text('Homebrew program') + rgb5a3(icon_png, 32, 32) + dol[0x100:]; blocks = up(len(data), 8192) // 8192; data = data.ljust(blocks * 8192, b'\0')
    entry = b'DOLX00\xff\0' + name.encode().ljust(32, b'\0') + struct.pack('>IIHHBBHHHI', when, 0x140, 2, 2, 4, 0, 0, blocks, 0xffff, 0x100); return entry + data, blocks


def sd_zip(to, slug, files):
    """Laid out like the SD card, so unpacking it onto one is the whole installation. Fixed dates make the same input give the same file."""
    with zipfile.ZipFile(to, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files: i = zipfile.ZipInfo(f'apps/{slug}/{name}', (2026, 1, 1, 0, 0, 0)); i.compress_type = zipfile.ZIP_DEFLATED; i.external_attr = 0o644 << 16; z.writestr(i, data)

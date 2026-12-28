"""Tests that need no emulator: python3 -m unittest discover tests. The rest is covered by `gcdev test` in examples/selftest."""
import array, socket, struct, subprocess, sys, tempfile, threading, time, unittest, wave, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from gcdev import hw, media, pack, perf, release
from gcdev.elf import Elf
from gcdev.project import DEFAULTS, Project


class Protocol(unittest.TestCase):
    def test_wiiload_packet(self):
        s = socket.create_server(('127.0.0.1', 0)); got = {}
        def serve():
            c, _ = s.accept()
            with c, c.makefile('rb') as f: got['all'] = f.read()
        t = threading.Thread(target=serve); t.start(); program = bytes(range(256)) * 40
        hw.send('127.0.0.1', program, 'game.elf', ['one'], port=s.getsockname()[1]); t.join(5); s.close(); b = got['all']
        magic, version, args, packed, size = struct.unpack('>4sHHII', b[:16])
        self.assertEqual((magic, version, size), (b'HAXX', 5, len(program))); self.assertEqual(zlib.decompress(b[16:16 + packed]), program); self.assertEqual(b[16 + packed:], b'game.elf\0one\0'); self.assertEqual(args, 13)


class Profile(unittest.TestCase):
    def test_clock_wrap(self):
        text = '@gc perf begin 1000 2 0\n@gc name 1 logic\n@gc e fffffff0B1,0 10E1,0\n@gc perf end\n'; d = perf.parse(text)
        self.assertEqual([e[0] for e in d['events']], [0, 32]); self.assertEqual(d['names'], {1: 'logic'})

    def test_sample_without_a_caller(self):
        class Names:
            def function(self, a): return {0x80003100: 'draw', 0x8000320c: 'main'}.get(a)
        text = '@gc perf begin 1000 0 0\n@gc s 80003100\n@gc s 80003100 00000000 80003210\n@gc perf end\n'; s, _, _, folded, _ = perf.analyse(perf.parse(text), Names(), False)
        self.assertEqual(s['samples'], 2); self.assertEqual(folded, {'draw': 1, 'main;draw': 1})

    def test_nothing_recorded(self): self.assertIsNone(perf.parse('hello'))

    def test_budget_ignores_times_from_dolphin(self):
        s = {'timing_is_real': False, 'frame_ms': {'p99': 99, 'max': 99}, 'long_frames': 5, 'overdraw': 4, 'cpu': {'logic': {'p99_ms': 9}}, 'gpu': {}, 'counts': {'draws': {'max': 3}}}; budget = {'frame_ms_p99': 17, 'cpu.logic': 1, 'overdraw': 3, 'draws': 3}
        self.assertEqual({b['limit']: b['ok'] for b in perf.judge(s, budget)}, {'frame_ms_p99': None, 'cpu.logic': None, 'overdraw': False, 'draws': True})
        self.assertEqual([b['ok'] for b in perf.judge(s | {'timing_is_real': True}, budget)], [False, False, False, True])


class Pictures(unittest.TestCase):
    def test_console_text_is_read_back(self):
        glyph = lambda c: bytes((c * 37 + i * 11 + (c >> 2) * i) & 255 for i in range(16)) if c != 32 else bytes(16)
        font = b''.join(glyph(c) for c in range(256)); want = 'SRR0 80003abc LR 80001234 Exception (DSI) occurred! and more text'; px = bytearray(640 * 480 * 3)
        for n, ch in enumerate(want):
            for y in range(16):
                for x in range(8):
                    if glyph(ord(ch))[y] >> (7 - x) & 1: at = ((100 + y) * 640 + 16 + n * 8 + x) * 3; px[at:at + 3] = b'\xff\xff\xff'
        with tempfile.TemporaryDirectory() as t: p = Path(t) / 'a.png'; media.png(p, 640, 480, bytes(px)); self.assertIn(want, media.read_console(p, font))


@unittest.skipUnless((ROOT / 'examples/selftest/selftest-dev.elf').exists(), 'build examples/selftest first')
class Program(unittest.TestCase):
    def setUp(self): self.e = Elf(ROOT / 'examples/selftest/selftest-dev.elf')
    def test_variables_and_functions(self):
        a = self.e.address('presses'); self.assertEqual(self.e.address('presses+4'), a + 4); self.assertRaises(SystemExit, self.e.address, 'nonsense')
        at = next(a for a, (n, _) in self.e.funcs.items() if n == 'busy_three'); self.assertEqual(self.e.function(at + 8), 'busy_three'); self.assertIsNone(self.e.function(4))
    def test_compiler_suffixes_are_dropped(self): self.assertFalse([1 for a in self.e.funcs if '.isra' in (self.e.function(a) or '')])
    def test_settings_go_in(self):
        b = self.e.with_args({'scene': 'load'}); self.assertEqual(len(b), len(self.e.bytes)); self.assertIn(b'scene=load\0', b); self.assertRaises(SystemExit, self.e.with_args, {'x': 'y' * 300})
    def test_loadable_keeps_the_program(self): b = Elf.loadable(self.e.bytes); self.assertLess(len(b), len(self.e.bytes) / 2); self.assertEqual(b[:28], self.e.bytes[:28])
    def test_who_calls(self): self.assertIn('c_default_exceptionhandler', self.e.callers('CON_Init'))


class Docs(unittest.TestCase):
    def test_every_setting_is_documented(self):
        text = (ROOT / 'docs/projects.md').read_text(); self.assertEqual([k for k in DEFAULTS if f'`{k}`' not in text], [])



def small_dol():
    """Two sections, as elf2dol would write them."""
    h = bytearray(256)
    for i, off, at, n in ((0, 0x100, 0x80003100, 64), (7, 0x140, 0x80003200, 32)): struct.pack_into('>I', h, i * 4, off); struct.pack_into('>I', h, 72 + i * 4, at); struct.pack_into('>I', h, 144 + i * 4, n)
    struct.pack_into('>I', h, 0xE0, 0x80003100); return bytes(h) + bytes(range(96))


class Release(unittest.TestCase):
    def setUp(self): self.t = tempfile.TemporaryDirectory(); self.d = Path(self.t.name); self.addCleanup(self.t.cleanup)

    def test_card_file_holds_the_program(self):
        icon = self.d / 'i.png'; pack.make_picture(icon, 'T', 32, 32); dol = small_dol(); card, blocks = pack.card_file(dol, icon, 'Test', 0)
        self.assertEqual((len(card) - 64) / 8192, blocks); self.assertTrue(release.same_program(card, dol))
        for at in (64 + 0x940, 64 + 0xE3): bad = bytearray(card); bad[at] ^= 1; self.assertFalse(release.same_program(bytes(bad), dol), hex(at))

    def test_banner_and_pixels(self):
        f = self.d / 'b.png'; subprocess.run(['magick', '-size', '96x32', 'xc:red', f], check=True); b = pack.banner(f, 'A' * 99, 'Me', 'What')
        self.assertEqual((len(b), b[0x20:0x22]), (0x1960, b'\xfc\x00')); self.assertEqual(b[0x1820:0x1840], b'A' * 31 + b'\0')

    def test_bad_program_is_refused(self):
        d = bytearray(small_dol()); struct.pack_into('>I', d, 72, 0x80003104)
        with self.assertRaises(SystemExit): pack.sections(bytes(d))
        with self.assertRaises(SystemExit): pack.sections(small_dol()[:300])

    def test_every_problem_is_listed(self):
        (self.d / 'gcdev.toml').write_text('name = "Bad Name"\n[release]\ntitle = "x"\n'); subprocess.run('git init -q && git add -A && git -c user.name=t -c user.email=t@localhost commit -qm x && touch new', shell=True, cwd=self.d, check=True)
        p = Project(self.d); found = ' '.join(release.problems(p, p.c['release'], 'one'))
        for w in ('not a version', 'uncommitted', '`license`', '`elf`', '`category`', 'LICENSE file', 'Bad Name'): self.assertIn(w, found)


class Approved(unittest.TestCase):
    def test_difference(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); subprocess.run(['magick', '-size', '100x100', 'xc:black', t / 'a.png'], check=True); subprocess.run(['magick', t / 'a.png', '-fill', 'white', '-draw', 'rectangle 10,10 19,19', t / 'b.png'], check=True); go = lambda a, b, **k: media.difference(t / a, t / b, t / 'd.png', **k)
            self.assertEqual(go('a.png', 'a.png'), 0); self.assertAlmostEqual(go('a.png', 'b.png'), .01, 4); self.assertEqual(go('a.png', 'b.png', ignore=[(10, 10, 10, 10)]), 0); self.assertAlmostEqual(go('a.png', 'b.png', ignore=[(10, 10, 5, 10)]), .005, 4)


class Template(unittest.TestCase):
    def test_new_project_is_complete(self):
        with tempfile.TemporaryDirectory() as t:
            subprocess.run([ROOT / 'bin/gcdev', 'new', f'{t}/Star Field'], check=True, stdout=subprocess.PIPE); d = Path(t) / 'Star Field'; self.assertEqual(Project(d).name, 'star-field'); self.assertTrue((d / '.gitignore').exists())
            for f in d.rglob('*'):
                if f.is_file() and '.git/' not in str(f) and f.suffix != '.png': self.assertNotRegex(f.read_text(), '@[A-Z]+@', f)
            self.assertNotEqual(subprocess.run([ROOT / 'bin/gcdev', 'new', d], stderr=subprocess.PIPE).returncode, 0)


class Card(unittest.TestCase):
    def test_a_file_can_be_read_back(self):
        from gcdev import card
        data = bytes(range(256)) * 40 + b'end'
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'c.img'; card.make(f, 64, {'ipl.dol': data, 'empty.txt': b''}); b = f.read_bytes()
        per, start = b[13], struct.unpack_from('<H', b, 14)[0]; fat = struct.unpack_from('<I', b, 36)[0]; at = lambda c: (start + 2 * fat + (c - 2) * per) * 512
        e = b[at(2):][:32]; self.assertEqual(e[:11], b'IPL     DOL'); c = struct.unpack_from('<H', e, 26)[0]; got = b''
        while c < 0x0ffffff8: got += b[at(c):][:per * 512]; c = struct.unpack_from('<I', b, start * 512 + 4 * c)[0]
        self.assertEqual(got[:struct.unpack_from('<I', e, 28)[0]], data)
    def test_a_long_name_is_refused(self):
        from gcdev import card
        with self.assertRaises(SystemExit): card.short('much-too-long.dol')


class Films(unittest.TestCase):
    def play(self, t, rows, name='dspdump0.wav', rate=1000, level=1000):
        """Lets a sound file grow: `rows` has the Mac's time and the samples so far."""
        self.sound = getattr(self, 'sound', None) or media.Sound(Path(t)); f = Path(t) / name
        for now, n in rows: f.write_bytes(b'RIFF' + bytes(20) + struct.pack('<I', rate) + bytes(16) + struct.pack('<hh', level, level) * n); self.sound.look(now)

    def test_a_slow_dolphin_still_makes_a_film_at_full_speed(self):
        with tempfile.TemporaryDirectory() as t:
            self.play(t, [(100 + i * .2, i * 100) for i in range(1, 21)])                      # 2 seconds of sound took 4
            out, film = self.sound.finish(Path(t) / 'out.wav', 104)
            self.assertAlmostEqual(film(104) - film(102), 1, 2)
            with wave.open(str(out)) as w: self.assertEqual(w.getframerate(), 1000); self.assertEqual(array.array('h', w.readframes(9999)), array.array('h', [1000] * 4000))   # nothing lost, nothing between

    def test_a_pause_in_the_sound_is_as_long_as_it_was(self):
        with tempfile.TemporaryDirectory() as t:
            self.play(t, [(10.1, 100), (10.2, 200), (13.2, 300)]); out, film = self.sound.finish(Path(t) / 'out.wav', 13.2)
            self.assertAlmostEqual(film(13.2) - film(10.2), 3, 3)
            with wave.open(str(out)) as w: a = array.array('h', w.readframes(9999))[::2]
            self.assertEqual((len(a), a[199], a[200], a[3099], a[3100]), (3200, 1000, 0, 0, 1000))

    def test_silence_makes_a_film_without_sound(self):
        with tempfile.TemporaryDirectory() as t: self.play(t, [(1, 100), (1.1, 200)], level=0); self.assertIsNone(self.sound.finish(Path(t) / 'out.wav', 1.1)[0])
        with tempfile.TemporaryDirectory() as t: out, film = media.Sound(Path(t)).finish(Path(t) / 'out.wav', 5); self.assertIsNone(out); self.assertEqual(film(3), 3)


class PrivateNetwork(unittest.TestCase):
    """Plays the console's side with hand-made frames, and loses some on purpose."""
    def setUp(self):
        from gcdev import lan
        self.L = lan; self.d = tempfile.TemporaryDirectory(dir='/tmp'); self.lan = lan.Lan(Path(self.d.name) / 'l'); self.wire = socket.socket(socket.AF_UNIX); self.wire.connect(self.lan.path); self.wire.settimeout(3); self.f = self.wire.makefile('rb')
    def tearDown(self): self.f.close(); self.wire.close(); self.lan.close(); self.d.cleanup()
    def put(self, flags, seq, ack, sport, dport, data=b'', dst=None):
        L = self.L; h = struct.pack('>HHIIBBHHH', sport, dport, seq & 0xffffffff, ack & 0xffffffff, 0x50, flags, 8192, 0, 0) + data; f = L.MAC + b'\x02conso' + b'\x08\0' + L.packet(6, L.THEM, dst or L.US, h); self.wire.sendall(struct.pack('<H', len(f)) + f)
    def get(self):
        n = struct.unpack('<H', self.f.read(2))[0]; b = self.f.read(n)[14:]; total = struct.unpack('>H', b[2:4])[0]; t = b[20:total]; pseudo = b[12:20] + struct.pack('>BBH', 0, 6, len(t)); self.assertEqual(self.L.checksum(pseudo + t), 0, 'bad checksum')
        sp, dp, seq, ack, off, flags = struct.unpack('>HHIIBB', t[:14]); return sp, dp, seq, ack, flags, t[(off >> 4) * 4:]
    def test_a_program_reaches_the_console_although_a_frame_is_lost(self):
        L = self.L; time.sleep(.1); s = socket.create_connection(('127.0.0.1', self.lan.port)); s.sendall(b'x' * 3000); s.shutdown(socket.SHUT_WR)
        self.get(); sp, dp, seq, _, flags, _ = self.get()                                          # the first knock is ignored, the second is answered
        self.assertEqual((dp, flags), (4299, L.SYN)); self.put(L.SYN | L.ACK, 100, seq + 1, 4299, sp); want = seq + 1; got = b''; lost = False
        while True:
            _, _, q, _, flags, data = self.get()
            if data and not lost and len(got): lost = True; continue
            if q == want & 0xffffffff:
                got += data; want += len(data)
                if flags & L.FIN: want += 1
                self.put(L.ACK, 101, want, 4299, sp)
                if flags & L.FIN: break
        self.assertTrue(lost); self.assertEqual(got, b'x' * 3000); s.close()
    def test_the_console_reaches_this_mac_and_nothing_else(self):
        L = self.L; srv = socket.create_server(('127.0.0.1', 0)); port = srv.getsockname()[1]
        self.put(L.SYN, 500, 0, 1000, port); _, _, seq, ack, flags, _ = self.get(); self.assertEqual((ack, flags), (501, L.SYN | L.ACK)); c, _ = srv.accept(); c.settimeout(3)
        self.put(L.ACK, 501, seq + 1, 1000, port); self.put(L.ACK | L.PSH, 501, seq + 1, 1000, port, b'hello'); self.assertEqual(c.recv(9), b'hello'); self.assertEqual(self.get()[3], 506)
        self.put(L.SYN, 9, 0, 1001, port, dst='1.1.1.1'); self.assertTrue(self.get()[4] & L.RST); c.close(); srv.close()


if __name__ == '__main__': unittest.main()

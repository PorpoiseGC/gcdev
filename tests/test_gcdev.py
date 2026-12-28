"""Tests that need no emulator: python3 -m unittest discover tests. The rest is covered by `gcdev test` in examples/selftest."""
import socket, struct, subprocess, sys, tempfile, threading, unittest, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from gcdev import hw, media, perf
from gcdev.elf import Elf
from gcdev.project import DEFAULTS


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


if __name__ == '__main__': unittest.main()

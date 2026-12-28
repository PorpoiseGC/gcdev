"""Names in WATCH. Looking a field up in a real program is covered by the flows of the template."""
import sys, types, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gcdev.project import Project


class Fields(unittest.TestCase):
    def look(self, names, answer='', ran=None):
        p = object.__new__(Project); p.run = lambda c: (ran.append(c) if ran is not None else None, types.SimpleNamespace(stdout=answer))[1]
        return p.addresses(types.SimpleNamespace(path='game.elf', address=lambda n: {'yaw': 16, 'player+8': 40}[n]), names)

    def test_plain_names_need_no_debugger(self): ran = []; self.assertEqual(self.look(['yaw', 'player+8'], ran=ran), {'yaw': 16, 'player+8': 40}); self.assertEqual(ran, [])
    def test_fields(self): self.assertEqual(self.look(['app.cam.yaw', 'yaw', 'p[1].x'], 'warning: something\n@256 4\n@512 4\n'), {'yaw': 16, 'app.cam.yaw': 256, 'p[1].x': 512})
    def test_wrong_size(self):
        with self.assertRaisesRegex(SystemExit, 'app.flag is 1 bytes'): self.look(['app.flag'], '@256 1\n')
    def test_no_such_field(self):
        with self.assertRaisesRegex(SystemExit, 'app.nope: There is no member'): self.look(['app.nope'], 'There is no member named nope.\n')
    def test_nothing_else_reaches_the_shell(self):
        for bad in ("app.x'; ls", 'app.x + 1', 'app.f()', '*p.x'):
            with self.subTest(bad), self.assertRaisesRegex(SystemExit, 'not a field'): self.look([bad])


if __name__ == '__main__': unittest.main()

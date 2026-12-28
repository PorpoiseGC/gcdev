"""A project's gcdev.toml, and building it in a container that stays running."""
import hashlib, os, re, shutil, subprocess, sys, tomllib
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
DEFAULTS = {'checklist': [], 'prepare': '', 'release': {}, 'build': 'make GCDEV=1', 'release_build': 'make', 'source': '.', 'elf': '', 'image': 'gcdev:1', 'backend': 'headless', 'sd': '', 'flows': 'flows', 'watch': ['source', 'lib', 'flows', 'Makefile'], 'test': {}, 'budget': {}, 'dolphin': {}, 'unit': '', 'region': 'NTSC-U'}


def sh(cmd, **k): return subprocess.run([str(c) for c in cmd], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **k)


class Project:
    def __init__(self, start='.', source=None, root=None):
        here = Path(start).resolve()
        self.dir = next((d for d in (here, *here.parents) if (d / 'gcdev.toml').exists()), None)
        if not self.dir: raise SystemExit(f'No gcdev.toml in {here} or above it. See docs/projects.md.')
        self.c = DEFAULTS | tomllib.loads((self.dir / 'gcdev.toml').read_text())
        self.name = self.c.get('name', self.dir.name)
        self.out = self.dir / '.gcdev'
        self.src = Path(source) if source else self.path(self.c['source'])                              # may be someone else's repo, which then stays untouched apart from its own build output
        self.root = root

    def path(self, p): return (self.dir / os.path.expandvars(os.path.expanduser(p))).resolve()
    @property
    def elf(self): return (self.src / os.path.expanduser(self.c['elf'])).resolve()

    def container(self):
        """One container per project and image. Everything is mounted at its own path, so make's dependency files and compiler errors stay valid."""
        top = sh(['git', '-C', self.src, 'rev-parse', '--show-toplevel']); root = self.root or (Path(top.stdout.strip()) if top.returncode == 0 else self.src)
        name = 'gcdev-' + hashlib.sha1(f'{root}|{self.c["image"]}'.encode()).hexdigest()[:10]
        state = sh(['docker', 'inspect', '-f', '{{.State.Running}}', name])
        if state.returncode or state.stdout.strip() != 'true':
            if state.returncode == 0: sh(['docker', 'rm', '-f', name])
            mounts = {root, HOME}; vols = [x for m in mounts for x in ('-v', f'{m}:{m}')]
            if self.c['image'] == 'gcdev:1' and sh(['docker', 'image', 'inspect', 'gcdev:1']).returncode: self.must(['docker', 'build', '-t', 'gcdev:1', HOME / 'docker'])
            self.must(['docker', 'run', '-d', '--init', '--name', name, '--label', 'gcdev=1', *vols, self.c['image'], 'sleep', 'infinity'])
        return name

    def must(self, cmd):
        r = sh(cmd)
        if r.returncode: raise SystemExit(f'{" ".join(map(str, cmd))}\n{r.stdout}')
        return r.stdout

    def run(self, command, where=None):
        go = lambda: sh(['docker', 'exec', '-w', where or self.src, self.container(), 'sh', '-c', command]); r = go()
        if r.returncode and r.stdout.startswith('OCI runtime exec failed'): sh(['docker', 'rm', '-f', self.container()]); r = go()   # the folder was deleted and made again, and the container still holds the old one
        return r

    def build(self, command=None, quiet=False, fresh=False):
        """Returns (ok, output). A build only counts if the program is there afterwards. `fresh` is for a new checkout, which may need files made first."""
        if fresh and self.c['prepare']:
            r = self.run(self.c['prepare'])
            if r.returncode: print(r.stdout[-4000:], file=sys.stderr); return False, r.stdout
        r = self.run(command or self.c['build'])
        lines = [l for l in r.stdout.splitlines() if ': warning:' in l or ': error:' in l or 'Error ' in l or 'undefined reference' in l]
        ok = r.returncode == 0 and (command or self.elf.exists())
        if not ok: print(r.stdout[-4000:], file=sys.stderr)
        elif not quiet:
            for l in lines: print('  ' + l)
        return bool(ok), r.stdout

    def flows(self): return {p.stem: p for p in sorted(self.path(self.c['flows']).glob('*.py'))}

    def addresses(self, elf, names):
        """{name: address} for variables a flow watches: `yaw`, `player+8`, or a field such as `app.camera.yaw` or `player[1].x`, which the debug information places."""
        plain = [n for n in names if not re.search(r'[.\[]', n)]; fields = [n for n in names if n not in plain]; out = {n: elf.address(n) for n in plain}
        if not fields: return out
        for n in fields:
            if not re.fullmatch(r'[A-Za-z_]\w*(\.[A-Za-z_]\w*|\[\d+\])+', n): raise SystemExit(f'{n} is not a field a flow can watch. Write it like app.camera.yaw or player[1].x')
        r = self.run("PATH=$PATH:/opt/devkitpro/devkitPPC/bin powerpc-eabi-gdb -nx -batch " + ' '.join(f"-ex 'printf \"@%u %u\\n\", (unsigned)&{n}, (unsigned)sizeof({n})'" for n in fields) + f" '{elf.path}' 2>&1"); lines = [l for l in r.stdout.splitlines() if l.startswith('@') or not l.startswith('warning')]
        if len(lines) != len(fields): raise SystemExit(f'Could not look up {", ".join(fields)}:\n{r.stdout[-1000:]}')
        for n, l in zip(fields, lines):
            if not l.startswith('@'): raise SystemExit(f'{n}: {l}')
            at, size = map(int, l[1:].split())
            if size != 4: raise SystemExit(f'{n} is {size} bytes. A flow can only watch 32-bit variables: int32_t, u32 or float.')
            out[n] = at
        return out

    def addr2line(self, elf, addrs):
        """[(function, file:line)] for each address, innermost first where code was inlined."""
        if not addrs: return []
        r = self.run(f"PATH=$PATH:/opt/devkitpro/devkitPPC/bin powerpc-eabi-addr2line -pfiaCe '{elf}' " + ' '.join(f'0x{a:08x}' for a in addrs)); out = []
        for l in r.stdout.splitlines():
            l = l.strip()
            if l.startswith('0x'): out.append(l.split(': ', 1)[1])
            elif l.startswith('(inlined by)'): out[-1] += ', inlined into ' + l[13:].split(' at ')[0]
        if len(out) != len(addrs) or any(o.startswith('??') for o in out):                             # no line information, or the file is outside what the container can see
            from .elf import Elf; e = Elf(elf); out = [f'{e.function(a)} at 0x{a:08x} (no line information)' for a in addrs]
        return [re.sub(r' \(discriminator \d+\)', '', o).replace(str(self.src) + '/', '') for o in out]

"""From a commit to files other people can use, then proof that those exact files start. It never publishes anything."""
import datetime, hashlib, json, re, shutil, struct, subprocess, tempfile, zipfile
from contextlib import contextmanager
from pathlib import Path
from . import pack
from .project import Project, sh

LICENSES = ['/opt/devkitpro/libogc2/libogc2_license.txt', '/opt/devkitpro/licenses/devkitPPC/COPYING.NEWLIB', '/opt/devkitpro/licenses/devkitPPC/COPYING.RUNTIME']      # what every program contains: libogc2, the C library and the compiler's own helpers
CATEGORIES = ('games', 'emulators', 'utilities', 'demos', 'media')


@contextmanager
def checkout(p, ref, label):
    """The project at a commit, in a temporary worktree with its submodules. Nothing uncommitted can get in."""
    top = Path(sh(['git', '-C', p.src, 'rev-parse', '--show-toplevel']).stdout.strip()); home = top / '.gcdev-worktrees'; tree = home / f'{label}-{hashlib.sha1(str((p.dir, ref)).encode()).hexdigest()[:6]}'
    if tree.exists(): sh(['git', '-C', top, 'worktree', 'remove', '--force', tree])
    r = sh(['git', '-C', top, 'worktree', 'add', '--detach', tree, ref])
    if r.returncode: raise SystemExit(r.stdout)
    try: submodules(top, tree); yield Project(p.dir, source=tree / p.src.relative_to(top), root=top)
    finally:
        sh(['git', '-C', top, 'worktree', 'remove', '--force', tree])
        if home.exists() and not any(home.iterdir()): home.rmdir()


def submodules(top, tree):
    """A new worktree has none of its submodules. Take them from the copies already here, so nothing is downloaded."""
    if not (tree / '.gitmodules').exists(): return
    for l in sh(['git', 'config', '-f', tree / '.gitmodules', '--get-regexp', r'\.path$']).stdout.splitlines():
        key, path = l.split(' ', 1); name = key[len('submodule.'):-len('.path')]
        if not (top / path / '.git').exists(): continue
        r = sh(['git', '-C', tree, '-c', 'protocol.file.allow=always', '-c', f'submodule.{name}.url={top / path}', 'submodule', 'update', '--init', '--', path])
        if r.returncode: raise SystemExit(f'The submodule {path} is not available here at the commit this version needs.\n{r.stdout}')


def problems(p, r, version):
    """Everything that would make a release wrong, all at once."""
    out = []; git = lambda *a: sh(['git', '-C', p.src, *a])
    if not re.fullmatch(r'\d+\.\d+(\.\d+)?(-[a-z0-9.]+)?', version): out.append(f'{version} is not a version such as 1.0.0')
    if git('rev-parse', 'HEAD').returncode: return out + ['The project has no commit yet']
    if git('status', '--porcelain').stdout.strip(): out.append('There are uncommitted changes, so the release would not match any commit')
    for k in ('title', 'author', 'description', 'license', 'elf'):
        if not r.get(k): out.append(f'`{k}` is missing in the [release] section of gcdev.toml')
    if len(r.get('description', '')) > 160: out.append('`description` is over 160 characters')
    if r.get('description', '').startswith('Say in one line'): out.append('`description` is still the text from the template')
    if r.get('category') not in CATEGORIES: out.append(f"`category` must be one of {', '.join(CATEGORIES)}")
    if not any(p.src.glob('LICENSE*')): out.append('There is no LICENSE file')
    if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', p.name): out.append(f'The name {p.name} may only have lower case letters, digits and single dashes')
    return out


def manifest(p, r):
    """A draft for the Dolphin Depot catalogue."""
    zips = f'{p.name}-*-sd.zip'
    return {'name': r['title'], 'author': r['author'], 'description_short': r['description'], 'category': r['category'], 'license': {'spdx': r['license']},
            'source': {'type': 'github_release', 'repository': r['repository'], 'asset_pattern': zips}, 'treatments': [{'treatment': 'archive.extract', 'arguments': [zips, '.']}, {'treatment': 'contents.move', 'arguments': ['apps/', 'apps/']}]}


def check_manifest(m, schema):
    code = 'import json,sys,jsonschema\ns,m=[json.load(open(f)) for f in sys.argv[1:]]\nfor e in jsonschema.Draft202012Validator(s).iter_errors(m): print("/".join(map(str,e.path)),e.message)'
    with tempfile.NamedTemporaryFile('w', suffix='.json') as f: json.dump(m, f); f.flush(); r = subprocess.run(['uv', 'run', '-q', '--no-project', '--with', 'jsonschema', 'python', '-c', code, str(schema), f.name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode or r.stdout.strip(): raise SystemExit(f'The Depot manifest is not valid:\n{r.stdout}')


def same_program(card, dol):
    """Read the card file the way a loader does, and compare every section with the original."""
    data = card[64:]; a, b = pack.sections(data), pack.sections(dol)
    return struct.unpack_from('>I', data, 0xE0) == struct.unpack_from('>I', dol, 0xE0) and [(at, data[o:o + n]) for o, at, n in a] == [(at, dol[o:o + n]) for o, at, n in b]


def on_disc(iso, dol, bnr):
    """The disc holds exactly this program and banner, found through its own header and file list."""
    at, fst, size = struct.unpack_from('>III', iso, 0x420); n = struct.unpack_from('>I', iso, fst + 8)[0]; off, length = struct.unpack_from('>II', iso, fst + 16)
    return n == 2 and iso[fst + 24:fst + size] == b'opening.bnr\0' and iso[at:at + len(dol)] == dol and iso[off:off + length] == bnr


def build(p, version):
    """Returns (folder, elf, {kind: file})."""
    r = p.c['release']; bad = problems(p, r, version)
    if bad: raise SystemExit('Not ready to release:\n' + '\n'.join(f'  - {b}' for b in bad))
    out = p.dir / 'dist' / version; shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True); name = f'{p.name}-{version}'; art = p.out / 'disc'; art.mkdir(parents=True, exist_ok=True)
    with checkout(p, 'HEAD', 'release') as q:
        if not q.build(f"VERSION={version} {p.c['release_build']}", quiet=True, fresh=True)[0]: raise SystemExit('The release does not build from a clean checkout')
        elf = q.src / r['elf']
        if not elf.exists() or not elf.with_suffix('.dol').exists(): raise SystemExit(f"The release build made no {r['elf']} with a .dol beside it")
        shutil.copy(elf, out / f'{name}.elf'); dol = elf.with_suffix('.dol').read_bytes(); licence = next(q.src.glob('LICENSE*')).read_bytes()
        pics = {}
        for kind, w, h in (('banner', 96, 32), ('icon', 32, 32)):
            pics[kind] = q.src / r[kind] if r.get(kind) else art / f'{kind}.png'
            if not r.get(kind): pack.make_picture(pics[kind], r['title'] if kind == 'banner' else r['title'][0], w, h)
        bnr = pack.banner(pics['banner'], r['title'], r['author'], r['description']); when = int(sh(['git', '-C', q.src, 'log', '-1', '--format=%ct']).stdout)
        notices = ''.join(f'==== {n} ====\n\n{x.stdout}\n' for n in LICENSES + r.get('notices', []) for x in [q.run(f"cat '{n}'")] if x.returncode == 0 or missing(n)).encode()
        iso = pack.disc(p, dol, bnr, r['title'], p.c['region'], r.get('serial', 'Z' + (re.sub('[^A-Z]', '', p.name.upper()) + 'XX')[:2]))
    if not on_disc(iso, dol, bnr): raise SystemExit('The disc image does not hold the same program')
    card, blocks = pack.card_file(dol, pics['icon'], r['title'], when - 946684800)
    if not same_program(card, dol): raise SystemExit('The memory card file does not hold the same program')
    f = {'dol': out / f'{name}.dol', 'disc': out / f'{name}.iso', 'card': out / f'{name}.gci', 'sd': out / f'{name}-sd.zip'}
    f['dol'].write_bytes(dol); f['disc'].write_bytes(iso); f['card'].write_bytes(card); (out / 'THIRD-PARTY.txt').write_bytes(notices); (out / 'LICENSE').write_bytes(licence)
    pack.sd_zip(f['sd'], p.name, [('default.dol', dol), ('opening.bnr', bnr), ('LICENSE', licence), ('THIRD-PARTY.txt', notices)]); return out, out / f'{name}.elf', f, blocks


def missing(n): raise SystemExit(f'The licence text {n} is not in the build image')


def unpacked(f, to):
    """What someone who downloads the files would have."""
    with zipfile.ZipFile(f['sd']) as z: z.extractall(to)
    return {'program file': f['dol'], 'program from the SD card zip': next(Path(to).glob('apps/*/default.dol')), 'disc image': f['disc']}


def sums(out): (out / 'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(x.read_bytes()).hexdigest()}  {x.name}\n' for x in sorted(out.iterdir()) if x.is_file() and x.name not in ('SHA256SUMS', 'NOTES.md', 'depot-manifest.json')))


def notes(p, out, version, blocks, checks, console):
    r = p.c['release']; n = f'{p.name}-{version}'
    (out / 'NOTES.md').write_text(f"""# {r['title']} {version}

{r['description']}

| File | For |
|---|---|
| `{n}-sd.zip` | an SD card: unpack it onto the card, then start it from Swiss under `apps/{p.name}` |
| `{n}.dol` | any loader that takes a program file |
| `{n}.iso` | a disc drive replacement, or Dolphin |
| `{n}.gci` | a memory card ({blocks} blocks), for save game exploits that start `boot.dol` |

Built from `{sh(['git', '-C', p.src, 'rev-parse', '--short', 'HEAD']).stdout.strip()}`. Started in Dolphin: {', '.join(checks)}. {'Also tested on a real GameCube.' if console else 'Not tested on a real GameCube.'}
""")

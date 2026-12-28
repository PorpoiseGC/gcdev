"""Is everything here? And the one-time build of a Dolphin without windows."""
import json, os, shutil, socket, subprocess
from pathlib import Path
from .project import HOME, sh
from .session import APPS, SUPPORT

FLAGS = '-G Ninja -DCMAKE_BUILD_TYPE=Release -DENABLE_QT=OFF -DENABLE_NOGUI=ON -DENABLE_VULKAN=OFF -DENABLE_AUTOUPDATE=OFF -DENABLE_ANALYTICS=OFF -DENABLE_TESTS=OFF -DUSE_DISCORD_PRESENCE=OFF'.split()
SETTINGS = SUPPORT / 'settings.json'


def dolphin_build(): f = APPS['headless'].parent.parent / 'Resources/built-from.txt'; return f.read_text().split()[-1] if f.exists() else 'unknown'


def settings(): return json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
def remember(**k): SUPPORT.mkdir(parents=True, exist_ok=True); SETTINGS.write_text(json.dumps(settings() | k, indent=1))


def build_dolphin(source, build=None):
    """Builds a private copy of the last commit with the patches from patches/dolphin, so the source folder is never touched, then packs a small app bundle: on a Mac, Dolphin only finds its data files inside one."""
    source = Path(source).expanduser().resolve(); build = Path(build or SUPPORT / 'dolphin-build').expanduser()
    if not (source / 'Data/Sys').exists(): raise SystemExit(f'{source} is not a Dolphin source folder')
    if not (source / '.git').is_dir(): raise SystemExit(f'{source} must be a full clone, not a linked worktree')
    commit = sh(['git', '-C', source, 'rev-parse', '--short', 'HEAD']).stdout.strip(); build.mkdir(parents=True, exist_ok=True); copy = build / 'source'; shutil.rmtree(copy, ignore_errors=True); patches = sorted((HOME / 'patches/dolphin').glob('*.patch'))
    for cmd in (['cp', '-Rcp', source, copy], ['git', '-C', copy, 'checkout', '-qf', 'HEAD'], *(['git', '-C', copy, 'apply', p] for p in patches)):
        r = sh(cmd)
        if r.returncode: raise SystemExit(f"{' '.join(map(str, cmd))}: {r.stdout}{r.stderr}")
    source = copy
    for cmd in (['cmake', '-S', source, '-B', build, *FLAGS], ['ninja', '-C', build, '-j', str(max(2, os.cpu_count() * 2 // 3)), 'dolphin-nogui']):
        print('+ ' + ' '.join(map(str, cmd))); r = sh(cmd)
        if r.returncode: raise SystemExit(r.stdout[-3000:])
    done = SUPPORT / 'Dolphin.app'; new = SUPPORT / 'Dolphin.new'; shutil.rmtree(new, ignore_errors=True); app = new / 'Contents'; (app / 'MacOS').mkdir(parents=True); (app / 'Resources').mkdir()
    shutil.copy(build / 'Binaries/dolphin-emu-nogui', app / 'MacOS'); shutil.copytree(source / 'Data/Sys', app / 'Resources/Sys')
    (app / 'Info.plist').write_text('<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict><key>CFBundleExecutable</key><string>dolphin-emu-nogui</string><key>CFBundleIdentifier</key><string>local.gcdev.dolphin</string><key>LSUIElement</key><true/></dict></plist>')
    version = commit + (f'+{len(patches)}' if patches else ''); (app / 'Resources/built-from.txt').write_text(f'{version}\n'); shutil.rmtree(done, ignore_errors=True); new.rename(done); print(f'Windowless Dolphin ready, from {commit}' + (f" with {', '.join(p.stem for p in patches)}" if patches else ''))


def doctor(console=False):
    ok = True
    def say(good, name, detail, needed=True):
        nonlocal ok; ok &= good or not needed; print(f"{'ok ' if good else 'NO ' if needed else ' - '} {name}: {detail}")
    d = sh(['docker', 'info', '-f', '{{.ServerVersion}}']) if shutil.which('docker') else None
    say(bool(d and d.returncode == 0), 'Docker', d.stdout.strip()[:60] if d and d.returncode == 0 else 'not running')
    if d and d.returncode == 0: i = sh(['docker', 'image', 'inspect', 'gcdev:1']).returncode == 0; say(i, 'Compiler image', 'gcdev:1' if i else 'built on first use', False)
    b = APPS['headless']; say(b.exists(), 'Windowless Dolphin', (b.parent.parent / 'Resources/built-from.txt').read_text().strip() if b.exists() else 'run `gcdev setup-dolphin PATH-TO-SOURCE` (about 3 minutes)')
    say(APPS['stock'].exists(), 'Stock Dolphin', 'installed' if APPS['stock'].exists() else 'optional, for a final check', False)
    for t in ('ffmpeg', 'magick'): say(bool(shutil.which(t)), t, shutil.which(t) or 'brew install ' + {'magick': 'imagemagick'}.get(t, t))
    host = settings().get('console')
    if not host: say(False, 'Console', 'not set; `gcdev hw set ADDRESS`', console)
    else:
        try: socket.create_connection((host, 4299), timeout=2).close(); say(True, 'Console', f'Swiss answers at {host}', console)
        except OSError as e: say(False, 'Console', f'{host} does not answer ({e})', console)
    return ok

"""gcdev: build, run, test, profile and record GameCube programs."""
import argparse, json, os, shutil, signal, struct, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import doctor, hw, perf, session
from .project import HOME, Project, sh


def load(path):
    ns = {'__file__': str(path)}; exec(compile(path.read_text(), str(path), 'exec'), ns)
    if 'flow' not in ns: raise SystemExit(f'{path} has no flow(gc) function')
    return ns


def make(p, elf, a, label, out=None, args=None, watch=(), sd=None, quiet=False, settings=None):
    extra = dict(x.split('=', 1) for x in a.arg); k = dict(label=label, out=out, args=p.c.get('args', {}) | (args or {}) | extra, watch=watch, quiet=quiet, video=not getattr(a, 'no_video', False))
    sd = sd or p.c['sd']
    if a.console: return session.Console(p, elf, host=doctor.settings().get('console'), rehearse=a.rehearse, sd=p.path(sd) if sd else None, **k)
    return session.Dolphin(p, elf, backend=a.backend or p.c['backend'], speed=getattr(a, 'speed', '1.0'), sd=p.path(sd) if sd else None, settings=p.c['dolphin'] | (settings or {}) | dict(x.split('=', 1) for x in a.set), **k)


def say(r):
    print(f"{'PASS' if r['pass'] else 'FAIL'} {r['label']} ({r['seconds']}s)" + (f": {r['error']}" if r['error'] else ''))
    if r['crash']: print('  ' + '\n  '.join([r['crash']['summary']] + [f'  {i + 1}. {t}' for i, t in enumerate(r['crash'].get('trace', []))]))
    return r['pass']


def run_flow(p, a, name, path, elf=None, out=None, quiet=False, label=None):
    ns = load(path); s = make(p, elf or p.elf, a, label or name, out, ns.get('ARGS'), ns.get('WATCH', ()), ns.get('SD'), quiet, ns.get('DOLPHIN')); return s.run(ns['flow'])


def finish(p, results, kind):
    good = all(r['pass'] for r in results); p.out.mkdir(exist_ok=True)
    (p.out / 'last.json').write_text(json.dumps({'kind': kind, 'pass': good, 'results': results}, indent=1))
    print(f"\n{sum(r['pass'] for r in results)} of {len(results)} passed. Details: {p.out / 'last.json'}"); return 0 if good else 1


def cmd_flow(a):
    p = Project(); flows = p.flows(); names = a.names or list(flows)
    for n in names:
        if n not in flows: raise SystemExit(f"No flow called {n}. There are: {', '.join(flows) or 'none'}")
    if not a.no_build and not p.build()[0]: return 1
    many = len(names) > 1; go = lambda n: run_flow(p, a, n, flows[n], quiet=many)
    with ThreadPoolExecutor(1 if a.console else a.jobs) as ex: rs = []; [(rs.append(r), say(r)) for r in ex.map(go, names)]
    return finish(p, rs, 'flow')


def cmd_test(a):
    """Unit tests on this Mac, then every self-test and flow, in parallel."""
    p = Project(); t = time.time()
    if p.c['unit']:
        r = sh(['sh', '-c', p.c['unit']], cwd=p.dir); print(f"{'PASS' if r.returncode == 0 else 'FAIL'} unit tests on the Mac ({time.time() - t:.1f}s)")
        if r.returncode: print(r.stdout[-3000:]); return 1
    if not a.no_build and not p.build()[0]: return 1
    jobs = [(n, None, c) for n, c in p.c['test'].items()] + [(n, f, None) for n, f in p.flows().items()]
    if a.names: jobs = [j for j in jobs if j[0] in a.names]
    if not jobs: raise SystemExit('Nothing to run. Add a [test.NAME] section to gcdev.toml, or a flow.')
    def go(j):
        n, f, c = j
        if f: return run_flow(p, a, n, f, quiet=True)
        return make(p, p.path(c.get('elf', p.c['elf'])), a, n, args=c.get('args'), sd=c.get('sd'), quiet=True, settings=c.get('dolphin')).run(lambda gc: gc.self_test(c.get('timeout', 60)))
    with ThreadPoolExecutor(1 if a.console else a.jobs) as ex: rs = []; [(rs.append(r), say(r)) for r in ex.map(go, jobs)]
    return finish(p, rs, 'test')


def cmd_perf(a):
    p = Project(); budget = p.c['budget'].get(a.scene, {}) if a.scene else p.c['budget'].get('default', {})
    if not a.no_build and not p.build()[0]: return 1
    label = 'perf-' + (a.scene or 'default') + ('-console' if a.console else ''); args = {'perf': a.frames, 'warmup': a.warmup, 'hz': a.hz} | ({'scene': a.scene} if a.scene else {})
    if a.flow: ns = load(p.flows()[a.flow]); drive = ns['flow']; watch = ns.get('WATCH', ()); args = ns.get('ARGS', {}) | args
    else: drive, watch = None, ()
    s = make(p, p.elf, a, label, args=args, watch=watch)
    def flow(gc):
        gc.step(f'Record {a.frames} frames')
        if drive: drive(gc)
        gc.wait_log('@gc perf (end|nomem)', a.frames / 20 + 60)
    r = s.run(flow); say(r); f = Path(r['folder']); base = p.out / f'{label}-baseline.json'
    v = perf.write(s.text, s.elf, f, a.console and not a.rehearse, budget, label)
    if not v: print('No profile came back. Does the program call gc_frame() every frame?'); return 1
    print('\n' + (f / 'perf.md').read_text())
    if base.exists():
        old = json.loads(base.read_text()); print('Against the saved baseline:')
        rows = [(f'{w} {k}', old[w].get(k, {}).get('avg_ms'), x['avg_ms'], 'ms') for w in ('cpu', 'gpu') for k, x in v[w].items()] if a.console else []
        rows += [(k, old['counts'].get(k, {}).get('avg'), x['avg'], '') for k, x in v['counts'].items()]
        for k, o, n, u in rows:
            if o and abs(n - o) / o >= .02: print(f"  {k}: {o}{u} -> {n}{u} ({(n - o) / o:+.0%})")
    if a.save: shutil.copy(f / 'perf.json', base); print(f'Saved as the baseline: {base}')
    print(f"Timeline: {f / 'timeline.json'} (open at ui.perfetto.dev)\nFlame graph: {f / 'flame.svg'}")
    return 0 if r['pass'] and all(b['ok'] is not False for b in v['budget']) else 1


def cmd_limits(a):
    """Measure what the console can do. In Dolphin this only checks that each test draws what it should."""
    p = Project(HOME / 'limits')
    if not a.no_build and not p.build()[0]: return 1
    s = make(p, p.elf, a, 'limits'); r = s.run(lambda gc: gc.self_test(60)); say(r); real = a.console and not a.rehearse
    rows = [l[10:].split('|') for l in s.text.splitlines() if l.startswith('@gc bench ')]; scale = {'pixels': (1e6, 'million pixels/s'), 'triangles': (1e6, 'million triangles/s'), 'bytes': (1 << 20, 'MB/s'), 'reads': (1e6, 'million reads/s'), 'results': (1e6, 'million results/s')}
    out = [f"# What the console can do\n\nMeasured {time.strftime('%Y-%m-%d')} {s.where}." + ('' if real else ' **These times mean nothing: Dolphin does not model them.**'), '', '| Group | Test | Best | Typical | Which means |', '|---|---|---|---|---|']; data = []
    for g, n, amount, unit, best, mid in rows:
        k, u = scale[unit]; rate = lambda t: int(amount) / max(int(t), 1) * 40.5e6 / k; data.append({'group': g, 'test': n, 'best': rate(best), 'typical': rate(mid), 'unit': u})
        per = {'pixels': (307200, 'full screens per 60 Hz frame'), 'triangles': (1000, 'thousand triangles per 60 Hz frame')}.get(unit)
        out.append(f"| {g} | {n} | {rate(best):.4g} {u} | {rate(mid):.4g} | {f'{rate(best) * k / 59.94 / per[0]:.3g} {per[1]}' if per else ''} |")
    f = p.out / ('limits-console' if real else 'limits-dolphin'); f.with_suffix('.md').write_text('\n'.join(out) + '\n'); f.with_suffix('.json').write_text(json.dumps(data, indent=1)); print('\n'.join(out) + '\n' if real else f"{len(rows)} tests ran and {r['checks']['passed']} checks of what they drew passed. The speeds need the console: `gcdev limits --console`."); print(f"Saved: {f.with_suffix('.md')}"); return 0 if r['pass'] else 1


def cmd_dev(a):
    """Rebuild and relaunch when a file is saved."""
    p = Project(); roots = [p.path(w) for w in p.c['watch']]
    def stamp(): return {str(f): f.stat().st_mtime_ns for r in roots if r.exists() for f in ([r] if r.is_file() else r.rglob('*')) if f.is_file() and '/build' not in str(f)}
    old, proc, shown = None, None, 0; end = time.time() + a.seconds if a.seconds else None; signal.signal(signal.SIGINT, signal.default_int_handler); signal.signal(signal.SIGTERM, signal.default_int_handler)   # background jobs start with Ctrl-C ignored
    print('Watching. Ctrl-C stops.')
    try:
        while not end or time.time() < end:
            new = stamp()
            if new != old:
                old = new; t = time.time(); ok, _ = p.build(); print(f"\n[{time.strftime('%H:%M:%S')}] {'built' if ok else 'BUILD FAILED'} in {time.time() - t:.1f}s")
                if ok and a.test: subprocess.run([sys.executable, HOME / 'bin/gcdev', 'test', '--no-build'], cwd=p.dir)
                elif ok:
                    if proc: proc.stop(); proc.report(None, 0)
                    if not a.console and not a.backend: a.backend = 'stock'
                    proc = make(p, p.elf, a, 'dev'); proc.want_video = False; proc.start(); shown = 0
            if proc:
                proc.pump(); lines = proc.text[shown:]; shown = len(proc.text)
                for l in lines.splitlines():
                    if not l.startswith('@gc v'): print('  ' + l)
                if proc.crash:
                    time.sleep(.3); proc.pump(); proc.stop(); say(proc.report('the program crashed', 0)); proc = None
                elif not proc.alive(): print('  (program ended)'); proc.stop(); proc.report(None, 0); proc = None
            time.sleep(.2)
    except KeyboardInterrupt: print()
    finally:
        if proc: proc.stop(); proc.report(None, 0)
    return 0


def cmd_compare(a):
    """The same flow on two commits, side by side. Uncommitted work is 'now'."""
    p = Project(); flow = p.flows()[a.flow]; top = Path(sh(['git', '-C', p.src, 'rev-parse', '--show-toplevel']).stdout.strip()); rel = p.src.relative_to(top); out = p.out / 'compare' / a.flow; shutil.rmtree(out, ignore_errors=True); rs = []
    for label, ref in (('before', a.before), ('after', a.after)):
        q, tree = p, None
        if ref != 'now':
            tree = top / '.gcdev-worktrees' / f'{label}-{os.getpid()}'; r = sh(['git', '-C', top, 'worktree', 'add', '--detach', tree, ref])
            if r.returncode: raise SystemExit(r.stdout)
            q = Project(p.dir, source=tree / rel, root=top)
        try:
            if not q.build(quiet=True)[0]: raise SystemExit(f'{label} ({ref}) does not build')
            r = run_flow(q, a, a.flow, flow, out=out, label=label); say(r); rs.append(r)
        finally:
            if tree: sh(['git', '-C', top, 'worktree', 'remove', '--force', tree])
    if (top / '.gcdev-worktrees').exists() and not any((top / '.gcdev-worktrees').iterdir()): (top / '.gcdev-worktrees').rmdir()
    v = [out / l / 'video.mp4' for l in ('before', 'after')]
    if all(x.exists() for x in v):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', v[0], '-i', v[1], '-filter_complex', '[0:v]tpad=stop_mode=clone:stop_duration=60[a];[1:v]tpad=stop_mode=clone:stop_duration=60[b];[a][b]hstack=inputs=2', '-t', str(max(float(sh(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', x]).stdout) for x in v)), '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out / 'compare.mp4'], check=True)
        print(f"Side by side: {out / 'compare.mp4'}")
    return 0 if rs[1]['pass'] else 1


def cmd_hw(a):
    if a.what == 'set': doctor.remember(console=a.value); print(f'Console address saved: {a.value}'); return 0
    host = doctor.settings().get('console')
    if a.what == 'send':
        f = Path(a.value or Project().elf); b = f.read_bytes(); n = hw.send(host, session.Elf.loadable(b) if b[:4] == b'\x7fELF' else b, f.name); print(f'Sent {f.name}, {n // 1024} KB'); return 0
    return 0 if doctor.doctor() else 1


def cmd_decode(a):
    p = Project(); addrs = [int(x, 16) for x in a.address]
    for x, w in zip(addrs, p.addr2line(p.path(a.elf) if a.elf else p.elf, addrs)): print(f'{x:08x}  {w}')
    return 0


def cmd_sd(a):
    """A blank FAT32 card image for Dolphin."""
    f = Path(a.file)
    if f.exists(): raise SystemExit(f'{f} already exists')
    if not 64 <= a.size <= 2048: raise SystemExit('Between 64 and 2048 MB, please')
    total = a.size * 2048; per = 1 if a.size <= 256 else 8; fat = (total // per * 4 + 511) // 512
    boot = bytearray(512); boot[:11] = b'\xeb\x58\x90GCDEV   '; boot[510:] = b'\x55\xaa'
    struct.pack_into('<HBHBHHBHHHII', boot, 11, 512, per, 32, 2, 0, 0, 0xf8, 0, 63, 255, 0, total); struct.pack_into('<IHHIHH', boot, 36, fat, 0, 0, 2, 1, 6)
    boot[64:67] = b'\x80\0\x29'; boot[67:71] = b'gcdv'; boot[71:90] = b'GCDEV      FAT32   '
    info = bytearray(512); info[:4] = b'RRaA'; info[484:488] = b'rrAa'; struct.pack_into('<II', info, 488, 0xffffffff, 0xffffffff); info[510:] = b'\x55\xaa'
    with open(f, 'wb') as o:
        o.truncate(total * 512)
        for at, data in ((0, boot), (1, info), (6, boot), (7, info), (32, struct.pack('<III', 0x0ffffff8, 0x0fffffff, 0x0fffffff)), (32 + fat, struct.pack('<III', 0x0ffffff8, 0x0fffffff, 0x0fffffff))): o.seek(at * 512); o.write(data)
    print(f'Made {f}, {a.size} MB'); return 0


def cmd_build(a): p = Project(); t = time.time(); ok, _ = p.build(p.c['release_build'] if a.release else None); print(f"{'Built' if ok else 'FAILED'} in {time.time() - t:.2f}s"); return 0 if ok else 1
def cmd_doctor(a): return 0 if doctor.doctor() else 1
def cmd_setup(a): doctor.build_dolphin(a.source, a.build_dir); return 0
def cmd_stop(a): ids = sh(['docker', 'ps', '-aq', '--filter', 'label=gcdev=1']).stdout.split(); ids and sh(['docker', 'rm', '-f', *ids]); print(f'Stopped {len(ids)} build container(s)'); return 0


def main():
    A = argparse.ArgumentParser(prog='gcdev', description=__doc__); S = A.add_subparsers(dest='cmd', required=True)
    def cmd(name, fn, help, runs=False):
        c = S.add_parser(name, help=help, description=help); c.set_defaults(fn=fn)
        if runs:
            c.add_argument('--console', action='store_true', help='run on the console instead of Dolphin'); c.add_argument('--rehearse', action='store_true', help='use the console link, but with Dolphin standing in for the console'); c.add_argument('--backend', choices=session.APPS); c.add_argument('--no-build', action='store_true')
            c.add_argument('--arg', action='append', default=[], metavar='K=V', help='a setting the program reads with gc_arg'); c.add_argument('--set', action='append', default=[], metavar='K=V', help='a Dolphin [Core] setting'); c.add_argument('--jobs', type=int, default=6)
        return c
    c = cmd('build', cmd_build, 'compile'); c.add_argument('--release', action='store_true')
    c = cmd('dev', cmd_dev, 'rebuild and relaunch on save', True); c.add_argument('--test', action='store_true', help='run the tests instead of the program'); c.add_argument('--for', dest='seconds', type=float, help='stop by itself after this many seconds')
    c = cmd('test', cmd_test, 'run every test in parallel', True); c.add_argument('names', nargs='*'); c.set_defaults(no_video=True)
    c = cmd('flow', cmd_flow, 'run scripted scenarios and record them', True); c.add_argument('names', nargs='*'); c.add_argument('--no-video', action='store_true')
    c = cmd('perf', cmd_perf, 'profile, and check the budget', True); c.add_argument('scene', nargs='?'); c.add_argument('--frames', type=int, default=240); c.add_argument('--warmup', type=int, default=30); c.add_argument('--hz', type=int, default=1009); c.add_argument('--flow', help='drive the program with this flow meanwhile'); c.add_argument('--save', action='store_true', help='keep as the baseline'); c.set_defaults(no_video=True)
    c = cmd('limits', cmd_limits, 'measure what the console can do', True); c.set_defaults(no_video=True)
    c = cmd('compare', cmd_compare, 'one flow on two commits, side by side', True); c.add_argument('flow'); c.add_argument('before'); c.add_argument('after', nargs='?', default='now')
    c = cmd('hw', cmd_hw, 'console: set ADDRESS, send [FILE], check'); c.add_argument('what', choices=('set', 'send', 'check')); c.add_argument('value', nargs='?')
    c = cmd('decode', cmd_decode, 'turn crash addresses into source lines'); c.add_argument('address', nargs='+'); c.add_argument('--elf')
    cmd('doctor', cmd_doctor, 'check the tools'); c = cmd('setup-dolphin', cmd_setup, 'build the windowless Dolphin once'); c.add_argument('source'); c.add_argument('--build-dir')
    c = cmd('sd', cmd_sd, 'make a blank SD card image'); c.add_argument('file'); c.add_argument('--size', type=int, default=256, help='in MB')
    cmd('stop', cmd_stop, 'remove the build containers'); a = A.parse_args(); sys.stdout.reconfigure(line_buffering=True)
    if getattr(a, 'rehearse', False): a.console = True
    sys.exit(a.fn(a))

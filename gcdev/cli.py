"""gcdev: build, run, test, profile and record GameCube programs."""
import argparse, contextlib, json, os, shutil, signal, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import boot, card, checklist, doctor, hw, perf, release, report, session
from .project import HOME, Project, sh


def load(path):
    ns = {'__file__': str(path)}; exec(compile(path.read_text(), str(path), 'exec'), ns)
    if 'flow' not in ns: raise SystemExit(f'{path} has no flow(gc) function')
    return ns


def make(p, elf, a, label, out=None, args=None, watch=(), sd=None, quiet=False, settings=None):
    extra = dict(x.split('=', 1) for x in a.arg); k = dict(label=label, out=out, args=p.c.get('args', {}) | (args or {}) | extra, watch=watch, quiet=quiet, video=not getattr(a, 'no_video', False))
    sd = sd or p.c['sd']
    if getattr(a, 'machine', None): return session.Console(p, elf, machine=a.machine, **k)
    if a.console: return session.Console(p, elf, host=doctor.settings().get('console'), rehearse=a.rehearse, sd=p.path(sd) if sd else None, **k)
    return session.Dolphin(p, elf, backend=a.backend or p.c['backend'], speed=getattr(a, 'speed', '1.0'), sd=p.path(sd) if sd else None, settings=p.c['dolphin'] | (settings or {}) | dict(x.split('=', 1) for x in a.set), **k)


def say(r):
    print(f"{'PASS' if r['pass'] else 'FAIL'} {r['label']} ({r['seconds']}s)" + (f": {r['error']}" if r['error'] else ''))
    if r['crash']: print('  ' + '\n  '.join([r['crash']['summary']] + [f'  {i + 1}. {t}' for i, t in enumerate(r['crash'].get('trace', []))]))
    return r['pass']


def run_flow(p, a, name, path, elf=None, out=None, quiet=False, label=None, program=None):
    ns = load(path); s = make(p, elf or p.elf, a, label or name, out, ns.get('ARGS'), ns.get('WATCH', ()), ns.get('SD'), quiet, ns.get('DOLPHIN')); s.limit = ns.get('LIMIT', s.limit); s.program = program; s.approved = None if label and not program else path.parent / 'approved' / name; return s.run(ns['flow'])


def commit(p, ref='HEAD'):
    """The commit's name. Notes in hardware/ do not count as a change, since taking them is what this is for."""
    if ref != 'HEAD': r = sh(['git', '-C', p.src, 'rev-parse', '--short', ref]); return r.stdout.strip() if r.returncode == 0 else 'not in git'
    r = sh(['git', '-C', p.src, 'describe', '--always', '--tags'])
    if r.returncode: return 'not in git'
    return r.stdout.strip() + ('-dirty' if sh(['git', '-C', p.src, 'status', '--porcelain', '--', '.', ':!hardware']).stdout.strip() else '')


def same_code(p, ref): return sh(['git', '-C', p.src, 'diff', '--quiet', ref, 'HEAD', '--', '.', ':!hardware']).returncode == 0


def finish(p, results, kind):
    good = all(r['pass'] for r in results); p.out.mkdir(exist_ok=True); real = bool(results) and all(r['backend'] == 'console' for r in results)
    text = json.dumps({'kind': kind, 'pass': good, 'when': time.strftime('%Y-%m-%d %H:%M'), 'commit': commit(p), 'results': results}, indent=1)
    if real: (p.out / 'last-console.json').write_text(text)
    else: (p.out / 'last.json').write_text(text)
    print(f"\n{sum(r['pass'] for r in results)} of {len(results)} passed. Details: {p.out / ('last-console.json' if real else 'last.json')}"); return 0 if good else 1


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
    """The same flows on two commits, side by side. Uncommitted work is 'now'."""
    p = Project(); flows = p.flows(); names = list(flows) if a.flow == 'all' else a.flow.split(','); base = p.out / 'compare'; got = {}
    if a.flow == 'all': shutil.rmtree(base, ignore_errors=True)
    for n in names: shutil.rmtree(base / n, ignore_errors=True)
    for label, ref in (('before', a.before), ('after', a.after)):
        with contextlib.nullcontext(p) if ref == 'now' else release.checkout(p, ref, label) as q:
            if not q.build(quiet=True, fresh=ref != 'now')[0]: raise SystemExit(f'{label} ({ref}) does not build')
            with ThreadPoolExecutor(1 if a.console else a.jobs) as ex:
                for n, r in zip(names, ex.map(lambda n: run_flow(q, a, n, flows[n], out=base / n, label=label, quiet=True), names)): got[n, label] = r; print(f'{n}: ', end=''); say(r)
    label = lambda ref: 'uncommitted work' if ref == 'now' else f'{ref} ({commit(p, ref)})' if commit(p, ref) != ref else ref
    for n in names:
        out = base / n; v = [out / l / 'video.mp4' for l in ('before', 'after')]; (out / 'compare.json').write_text(json.dumps({'flow': n, 'before': label(a.before), 'after': label(a.after)}))
        if all(x.exists() for x in v):
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', v[0], '-i', v[1], '-filter_complex', '[0:v]tpad=stop_mode=clone:stop_duration=60[a];[1:v]tpad=stop_mode=clone:stop_duration=60[b];[a][b]hstack=inputs=2[v]', '-map', '[v]', '-map', '1:a?', '-c:a', 'copy', '-t', str(max(float(sh(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', x]).stdout) for x in v)), '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out / 'compare.mp4'], check=True)
            print(f"Side by side: {out / 'compare.mp4'}")
    return 0 if all(got[n, 'after']['pass'] for n in names) else 1


def cmd_approve(a):
    """Accept the pictures of the last run as how it should look."""
    p = Project(); last = json.loads((p.out / 'last.json').read_text()); n = 0
    for r in last['results']:
        if a.names and r['label'] not in a.names: continue
        for x in r.get('pictures', []):
            if x['status'] not in ('new', 'changed'): continue
            to = Path(x['approved']); to.parent.mkdir(parents=True, exist_ok=True); shutil.copy(Path(r['folder']) / x['file'], to); n += 1; print(f"  {r['label']}: {x['name']} ({x['status']})")
    if n: (p.path(p.c['flows']) / 'approved/made-with.txt').write_text(doctor.dolphin_build() + '\n')
    print(f'Approved {n} picture(s). Commit them with the change.'); return 0


def cmd_new(a):
    """A new project that passes its tests straight away."""
    to = Path(a.folder).resolve(); name = session.slug(to.name)
    if to.exists() and any(to.iterdir()): raise SystemExit(f'{to} is not empty')
    author = sh(['git', 'config', 'user.name']).stdout.strip() or 'Unknown'; image = next(l.split()[1] for l in (HOME / 'docker/Dockerfile').read_text().splitlines() if l.startswith('FROM'))
    words = {'@NAME@': name, '@TITLE@': a.title or to.name.replace('-', ' ').capitalize(), '@AUTHOR@': author, '@IMAGE@': image}
    for f in sorted((HOME / 'template').rglob('*')):
        if not f.is_file() or f.name == '.DS_Store': continue
        t = to / f.relative_to(HOME / 'template'); t = t.with_name('.gitignore') if t.name == 'gitignore' else t; t.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix == '.png': shutil.copy(f, t); continue
        s = f.read_text()
        for k, v in words.items(): s = s.replace(k, v)
        t.write_text(s)
    (to / 'lib/gcdev').mkdir(parents=True)
    for f in ('gcdev.c', 'gcdev.h', 'gcdev.mk'): shutil.copy(HOME / 'lib' / f, to / 'lib/gcdev')
    if sh(['git', '-C', to, 'rev-parse', '--git-dir']).returncode: sh(['git', '-C', to, 'init', '-q', '-b', 'main'])
    print(f'Made {to}\nTry: cd {to} && gcdev test'); return 0


def cmd_release(a):
    """Test, build from a clean checkout, package, then start the finished files. Publishing stays with a person."""
    p = Project(); r = p.c['release']; version = a.version.removeprefix('v'); bad = release.problems(p, r, version)
    if bad: raise SystemExit('Not ready to release:\n' + '\n'.join(f'  - {b}' for b in bad))
    a.names, a.no_build, a.console = [], False, False
    if cmd_test(a): raise SystemExit('The tests must pass before a release')
    out, elf, files, blocks = release.build(p, version); flows = p.flows(); name = r.get('flow'); print('\nStarting the finished files:')
    if name and name not in flows: raise SystemExit(f'The release flow {name} does not exist')
    with tempfile.TemporaryDirectory() as t:
        todo = release.unpacked(files, t); path = flows[name] if name else HOME / 'gcdev/disc/starts.py'
        with ThreadPoolExecutor(a.jobs) as ex: rs = list(ex.map(lambda k: run_flow(p, a, name or 'starts', path, elf=elf, out=p.out / 'release', quiet=True, label=session.slug(k), program=todo[k]), todo))
    for x in rs: say(x)
    if not all(x['pass'] for x in rs): raise SystemExit('A finished file does not start, so this is not a release')
    console = p.out / 'last-console.json'; console = console.exists() and json.loads(console.read_text()); release.notes(p, out, version, blocks, list(todo), console and console['pass'] and same_code(p, console['commit'])); release.sums(out)
    if r.get('repository'):
        m = release.manifest(p, r); schema = Path(a.schema or HOME.parent / 'dolphin-depot-registry/manifest.schema.json')
        if schema.exists(): release.check_manifest(m, schema); print('The Depot manifest is valid')
        else: print('The Depot manifest was not checked: no schema here')
        (out / 'depot-manifest.json').write_text(json.dumps(m, indent=2) + '\n')
    else: print('No `repository` in [release], so no Depot manifest')
    print(f'\nReady in {out}: ' + ', '.join(f"{x.name} ({x.stat().st_size // 1024} KB)" for x in files.values()))
    if r.get('repository'): print(f"Nothing is published. To publish it yourself:\n  git tag v{version} && git push origin v{version} && gh release create v{version} --verify-tag --repo {r['repository']} --title 'v{version}' --notes-file '{out}/NOTES.md' '{out}'/{p.name}-{version}* '{out}'/{{LICENSE,THIRD-PARTY.txt,SHA256SUMS}}")
    return 0


def cmd_report(a): p = Project(); out = report.write(p, a.title or p.name, a.note or ''); print(f"Report: {out / 'index.html'}\nAs text: {out / 'report.md'}"); return 0


def cmd_hw(a):
    if a.what == 'set': doctor.remember(console=a.value); print(f'Console address saved: {a.value}'); return 0
    host = doctor.settings().get('console')
    if a.what == 'checklist': p = Project(); return checklist.run(p, commit(p), a.again)
    if a.what == 'send':
        f = Path(a.value or Project().elf); b = f.read_bytes(); n = hw.send(host, session.Elf.loadable(b) if b[:4] == b'\x7fELF' else b, f.name); print(f'Sent {f.name}, {n // 1024} KB'); return 0
    if a.what == 'rehearse': return rehearse(a)
    return 0 if doctor.doctor(console=True) else 1


def rehearse(a):
    """The first console session with the real loader and Swiss, in Dolphin. Uses the self-test program, which has something for every case."""
    boot.remember(a.loader, a.swiss); p = Project(HOME / 'examples/selftest'); ok, text = p.build()
    if not ok: print(text); return 1
    a.console, a.backend, a.arg, a.set, a.no_video = True, None, [], [], True
    def flow(name, path, m): ns = load(path); s = make(p, p.elf, argparse.Namespace(**vars(a), machine=m), name, p.out / 'boot-rehearsal', ns.get('ARGS'), ns.get('WATCH', ()), quiet=True); return s.run(ns['flow'])
    def simple(name, args, fn, m): return make(p, p.elf, argparse.Namespace(**vars(a), machine=m), name, p.out / 'boot-rehearsal', args, quiet=True).run(fn)
    F = HOME / 'examples/selftest/flows'; jobs = [('controls', lambda m: flow('controls', F / 'controls.py', m)), ('crash', lambda m: flow('crash', F / 'crash.py', m)), ('link', lambda m: flow('link', F / 'link.py', m)),
        ('self-test', lambda m: simple('self-test', {}, lambda gc: gc.self_test(20), m)), ('SD card', lambda m: simple('files', {'scene': 'files'}, lambda gc: gc.self_test(20), m)), ('stuck in a loop', lambda m: simple('hang', {'scene': 'hang'}, lambda gc: gc.wait(2), m))]
    print('Rehearsing in Dolphin, with gekkoboot and Swiss. This is not a console.')
    with ThreadPoolExecutor(1) as x:
        other = x.submit(boot.wrong_name, p, lambda m: simple('wrong-name-run', {}, lambda gc: gc.self_test(20), m)); done = boot.run(p, jobs); ok, d = other.result()
    print(f"  {'ok  ' if ok else 'FAIL'} with Swiss under another name on the card, it does not come back ({d})"); done.append(('wrong name', ok, d)); bad = sum(not ok for _, ok, _ in done)
    print(f"{len(done) - bad} of {len(done)} steps passed. Pictures: {p.out / 'boot-rehearsal'}"); return bool(bad)


def cmd_decode(a):
    p = Project(); addrs = [int(x, 16) for x in a.address]
    for x, w in zip(addrs, p.addr2line(p.path(a.elf) if a.elf else p.elf, addrs)): print(f'{x:08x}  {w}')
    return 0


def cmd_sd(a):
    """A FAT32 card image for Dolphin."""
    f = Path(a.file)
    if f.exists(): raise SystemExit(f'{f} already exists')
    card.make(f, a.size, {Path(x).name: Path(x).read_bytes() for x in a.files}); print(f'Made {f}, {a.size} MB'); return 0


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
    c = cmd('compare', cmd_compare, 'one flow on two commits, side by side', True); c.add_argument('flow', help='a flow, several with commas, or all'); c.add_argument('before'); c.add_argument('after', nargs='?', default='now')
    c = cmd('new', cmd_new, 'start a project from the template'); c.add_argument('folder'); c.add_argument('--title')
    c = cmd('approve', cmd_approve, 'accept the pictures of the last run'); c.add_argument('names', nargs='*')
    c = cmd('release', cmd_release, 'package a version and prove that the files start; publishes nothing', runs=True); c.add_argument('version'); c.add_argument('--schema', help='the Depot manifest schema')
    c = cmd('report', cmd_report, 'one page for a person to review'); c.add_argument('title', nargs='?'); c.add_argument('--note')
    c = cmd('hw', cmd_hw, 'console: set ADDRESS, send [FILE], check, checklist, rehearse'); c.add_argument('--loader', help='gekkoboot.dol, kept for later rehearsals'); c.add_argument('--swiss', help='swiss.dol, kept for later rehearsals'); c.add_argument('--again', action='store_true', help='ask every checklist step again'); c.add_argument('what', choices=('set', 'send', 'check', 'checklist', 'rehearse')); c.add_argument('value', nargs='?')
    c = cmd('decode', cmd_decode, 'turn crash addresses into source lines'); c.add_argument('address', nargs='+'); c.add_argument('--elf')
    cmd('doctor', cmd_doctor, 'check the tools'); c = cmd('setup-dolphin', cmd_setup, 'build the windowless Dolphin once'); c.add_argument('source', nargs='?', help='a Dolphin source folder. Without it, the right version is downloaded'); c.add_argument('--build-dir')
    c = cmd('sd', cmd_sd, 'make an SD card image, blank or with files'); c.add_argument('file'); c.add_argument('files', nargs='*', help='files for its top folder'); c.add_argument('--size', type=int, default=256, help='in MB')
    cmd('stop', cmd_stop, 'remove the build containers'); a = A.parse_args(); sys.stdout.reconfigure(line_buffering=True)
    if getattr(a, 'rehearse', False): a.console = True
    sys.exit(a.fn(a))

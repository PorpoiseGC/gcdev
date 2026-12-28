"""One run of a program, in Dolphin or on a console, with the same interface for a flow. Each run leaves an evidence folder."""
import json, os, re, shutil, signal, socket, struct, subprocess, tempfile, threading, time, zlib
from pathlib import Path
from .elf import Elf
from . import media

SUPPORT = Path.home() / 'Library/Application Support/gcdev'
APPS = {'headless': SUPPORT / 'Dolphin.app/Contents/MacOS/dolphin-emu-nogui', 'stock': Path('/Applications/Dolphin.app/Contents/MacOS/Dolphin')}
BITS = {'D_LEFT': 1, 'D_RIGHT': 2, 'D_DOWN': 4, 'D_UP': 8, 'Z': 0x10, 'R': 0x20, 'L': 0x40, 'A': 0x100, 'B': 0x200, 'X': 0x400, 'Y': 0x800, 'START': 0x1000}
PIPES = {'A': 'Buttons/A', 'B': 'Buttons/B', 'X': 'Buttons/X', 'Y': 'Buttons/Y', 'Z': 'Buttons/Z', 'START': 'Buttons/Start', 'L': 'Triggers/L', 'R': 'Triggers/R', 'D_UP': 'D-Pad/Up', 'D_DOWN': 'D-Pad/Down', 'D_LEFT': 'D-Pad/Left', 'D_RIGHT': 'D-Pad/Right'}
FAULTS = re.compile(r'(Invalid (?:read|write)|would probably have crashed|Unknown opcode|GFX FIFO: Unknown)', re.I)
EXCEPTIONS = {1: 'machine check', 2: 'bad memory access', 3: 'jump to a bad address', 5: 'misaligned access', 6: 'illegal instruction', 7: 'floating point', 8: 'decrementer'}


class FlowError(AssertionError): pass
def slug(name): return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


class Session:
    backend = ''; crash_wait = .3; limit = 90

    def __init__(self, project, elf, label='run', out=None, args=None, watch=(), sd=None, video=True, quiet=False, settings=None, program=None):
        self.project, self.elf, self.label, self.quiet, self.want_video = project, Elf(elf), label, quiet, video
        self.dir = Path(out or project.out / 'runs') / label
        shutil.rmtree(self.dir, ignore_errors=True); self.dir.mkdir(parents=True)
        self.args, self.sd, self.settings = dict(args or {}), sd, dict(settings or {})
        self.program = Path(program) if program else None                                             # a disc image or DOL to start instead; the ELF still supplies the names
        self.approved, self.pictures_checked = None, []
        self.steps, self.shots, self.values, self.checks, self.crash, self.text, self.pos = [], [], {}, [], None, '', 0
        self.watched = {}; self.names = {}
        for w, at in project.addresses(self.elf, watch).items(): self.watched[w] = at; self.names[at] = w
        self.t0 = time.time()

    # ---- what a flow uses ----
    def step(self, title):
        """Starts a step. Its title is in the report, and is the caption in the video."""
        self.steps.append({'n': len(self.steps) + 1, 'title': title, 'at': round(time.time() - self.t0, 2)})
        if not self.quiet: print(f"  {self.steps[-1]['at']:6.2f}s  {title}")

    def until(self, what, test, timeout=15):
        """Waits until `test()` gives something true, and returns it. `what` says in the error what was missing."""
        end = time.time() + timeout
        while True:
            self.pump()
            v = test()
            if v: return v
            if self.crash: time.sleep(self.crash_wait); self.pump(); raise FlowError(f'the program crashed while waiting for {what}')
            if not self.alive(): self.pump(); raise FlowError(f'the program ended while waiting for {what}')
            if time.time() - self.t0 > self.limit: raise FlowError(f'the whole run took longer than {self.limit:g}s, so a loop in the flow may never end. It was waiting for {what}. Set LIMIT in the flow if it needs longer')
            if time.time() > end: raise FlowError(f'timed out after {timeout:g}s waiting for {what}' + self.whereabouts())
            time.sleep(.01)

    def whereabouts(self):
        """What the program was doing when we gave up on it."""
        pcs = self.recent_pcs(); fn = [self.elf.function(p) for p in pcs]
        if not fn: return ''
        top = max(set(fn), key=fn.count); n = fn.count(top) / len(fn)
        if top == 'idle_func': return '. The program is alive and mostly idle, so it is waiting for something'
        return f'. The program is busy in {self.project.addr2line(self.elf.path, [pcs[fn.index(top)]])[0]} ({n:.0%} of {len(fn)} looks), so it may be stuck there'
    def recent_pcs(self): return []

    def wait(self, seconds):
        """Lets time pass. Prefer to wait for a mark, a line or a value."""
        end = time.time() + seconds; self.until(f'{seconds:g}s to pass', lambda: time.time() >= end, seconds + 5)

    def wait_log(self, pattern, timeout=15):
        """Waits for program output after the last match, so an old line never satisfies a new wait."""
        def test():
            m = re.compile(pattern).search(self.text, self.pos)
            if m: self.pos = m.end()
            return m
        return self.until(f'output matching /{pattern}/', test, timeout)

    def wait_mark(self, name, timeout=20):
        """Waits until the program calls `gc_mark(name)`."""
        return self.wait_log(rf'@gc mark {re.escape(name)}\b', timeout)
    def value(self, name, kind='u32'):
        """The live value of a global or static 32-bit variable: u32, s32 or f32."""
        if name not in self.watched: raise FlowError(f'{name} is not watched. Add it to WATCH at the top of the flow.')
        v = self.until(f'the first value of {name}', lambda: [self.values[name]] if name in self.values else None, 10)[0]
        return struct.unpack('>' + {'u32': 'I', 's32': 'i', 'f32': 'f'}[kind], struct.pack('>I', v))[0]
    def wait_value(self, name, test, kind='u32', timeout=10):
        """Waits until a watched variable has this value, or until `test(value)` is true. Returns the value."""
        want = test if callable(test) else lambda v: v == test
        self.until(f'{name}' + ('' if callable(test) else f' == {test}'), lambda: want(self.value(name, kind)), timeout); return self.value(name, kind)
    def expect_crash(self, function, timeout=10):
        """For testing crash reports: waits for a crash in this function, then carries on as a pass."""
        end = time.time() + timeout
        while 'pc' not in (self.crash or {}):
            if time.time() > end: raise FlowError('no crash happened')
            self.pump(); time.sleep(.01)
        time.sleep(self.crash_wait); at = self.elf.function(self.crash['pc']); self.expected_crash = at == function
        self.expect(self.expected_crash, f'the crash was in {at}, not {function}')
    expected_crash = False
    def expect(self, ok, message):
        """Fails the flow with this message, unless `ok` is true."""
        self.checks.append({'ok': bool(ok), 'message': message})
        if not ok: raise FlowError(message)
    def pad_wait(self):
        """Presses made before the console has detected the controller are lost, so the first one waits."""
        if self.pad_live or 'gcdev_args' not in self.elf.data: return
        end = time.time() + 5; self.until('the controller to be detected', lambda: self.pad_live or time.time() > end, 6); self.pad_live = True
    pad_live = False
    def hold(self, button):
        """Presses a button and keeps it down: A B X Y Z START L R D_UP D_DOWN D_LEFT D_RIGHT."""
        self.pad_wait(); self.buttons |= BITS[button]; self.send_buttons()
    def release(self, button):
        """Lets go of a button."""
        self.buttons &= ~BITS[button]; self.send_buttons()
    def press(self, button, hold=.1):
        """Presses a button for `hold` seconds, and lets go."""
        self.hold(button); self.wait(hold); self.release(button); self.wait(hold)
    buttons = 0

    def match(self, name, tolerance=.0005, ignore=(), timeout=4):
        """The screen must look like the approved picture. `tolerance` is the share of pixels that may differ; `ignore` lists (x, y, width, height) areas such as a clock. The flow goes on either way, so one run collects every difference."""
        if self.backend != 'headless' or not self.approved:
            self.shot(name); self.pictures_checked.append({'name': name, 'status': 'skipped', 'why': 'approved pictures are only comparable in the windowless Dolphin that made them'}); return
        want = self.approved / (slug(name) + '.png'); r = {'name': name, 'approved': str(want)}; end = time.time() + timeout
        if not want.exists():                                                                          # a picture of something still moving would become the right answer, so wait until two in a row are the same
            before = self.dir / 'before.png'; before.unlink(missing_ok=True)
            while True:
                self.wait(.4); self.shot(name); f = self.dir / self.shots[-1]['file']; diff = f.with_suffix('.diff.png'); still = before.exists() and media.difference(before, f, diff, ignore) == 0; diff.unlink(missing_ok=True)
                if still or time.time() > end: break
                f.replace(before); self.shots.pop()
            before.unlink(missing_ok=True); self.pictures_checked.append(r | {'status': 'new' if still else 'moving', 'seconds': timeout, 'file': f.name}); return
        while True:
            self.shot(name); s = self.shots[-1]; f = self.dir / s['file']; diff = f.with_suffix('.diff.png'); share = media.difference(want, f, diff, ignore)
            if share <= tolerance or time.time() > end: break
            f.unlink(); diff.unlink(missing_ok=True); self.shots.pop(); self.wait(.1)
        ok = share <= tolerance; self.pictures_checked.append(r | {'status': 'same' if ok else 'changed', 'share': share, 'file': s['file']} | ({} if ok else {'diff': diff.name}))
        if ok: diff.unlink(missing_ok=True)

    def colors(self):
        """How many colours the last picture has. One means a blank screen."""
        return media.colors(self.dir / self.shots[-1]['file'])

    # ---- shared plumbing ----
    def line(self, l):
        """Runtime messages that every backend shares."""
        p = l[4:].split(' ') if l.startswith('@gc ') else None
        if not p: return
        if p[0] == 'where': self.pcs.append(int(p[1], 16))
        elif p[0] == 'pad': self.pad_live = True
        elif p[0] == 'v': self.values[self.names.get(int(p[1], 16))] = int(p[2], 16)
        elif p[0] == 'crash':
            n = [int(x, 16) for x in p[1:]] + [0] * 4; self.crash = {'kind': EXCEPTIONS.get(n[0], f'exception {n[0]}'), 'pc': n[1], 'lr': n[2], 'address': n[3], 'frames': [x for x in n[4:] if x]}
        elif p[0] == 'check': self.checks.append({'ok': p[1] == 'ok', 'message': ' '.join(p[3:]), 'where': p[2]})

    def self_test(self, timeout=60):
        """For a program that checks itself with GC_CHECK and ends with gc_done()."""
        m = self.wait_log(r'@gc done (\d+) (\d+)', timeout); n, bad = int(m[1]), int(m[2]); self.pump()
        if not n: raise FlowError('the self-test finished without checking anything')
        if bad: raise FlowError(f'{bad} of {n} checks failed: ' + '; '.join(f"{c['message']} ({c['where']})" for c in self.checks if not c['ok'])[:600])

    def run(self, flow):
        error = None
        try: self.start(); flow(self)
        except FlowError as e: error = str(e)
        except KeyboardInterrupt: error = 'stopped by hand'
        finally:
            if error:
                try: self.shot('at failure', force=True)
                except Exception: pass
            wall = time.time() - self.t0; self.stop(); self.pump()
        if self.crash and not error and not self.expected_crash: error = 'the program crashed'
        odd = [x for x in self.pictures_checked if x['status'] in ('new', 'changed', 'moving')]
        if odd and not error: error = '; '.join(f"{x['name']}: " + {'new': 'no approved picture yet', 'moving': f'the screen was still changing after {x.get('seconds')} seconds, so there is nothing to approve. Stop the movement, or name the part that moves in `ignore`'}.get(x['status'], f"{x.get('share', 0):.2%} of the picture changed") for x in odd) + '. Look at them, then `gcdev approve` if they are right'
        return self.report(error, wall)

    def explain_crash(self):
        c = self.crash
        if not c or 'pc' not in c: return c
        addrs = [a for a in dict.fromkeys([c['pc'], c['lr'] - 4] + [f - 4 for f in c['frames']]) if self.elf.function(a)]
        fn = [self.elf.function(a) for a in addrs]; where = self.project.addr2line(self.elf.path, addrs)
        keep = [w for i, w in enumerate(where) if i == 0 or fn[i] not in fn[:i]]          # LR often repeats the crashing function or its caller
        null = ', a null pointer or a field of one' if c['address'] < 0x4000 else ''
        c['summary'] = f"{c['kind']} at 0x{c['address']:08x}{null}" if c['kind'] in ('bad memory access', 'misaligned access') else f"{c['kind']} at 0x{c['pc']:08x}"
        main = next((i for i, w in enumerate(keep) if w.startswith('main ')), None); c['trace'] = keep if main is None else keep[:main + 1]; return c   # below main is only library start-up

    def report(self, error, wall):
        crash = self.explain_crash(); log = self.full_log(); (self.dir / 'console.log').write_text(log)
        faults = sorted({l.strip()[:200] for l in log.splitlines() if FAULTS.search(l)})[:20]
        said = [l for l in self.text.splitlines() if l.strip() and not l.startswith('@gc ')]
        r = {'pass': error is None, 'error': error, 'label': self.label, 'backend': self.backend, 'program': str(self.elf.path), 'seconds': round(wall, 2), 'steps': self.steps,
             'checks': {'passed': sum(c['ok'] for c in self.checks), 'failed': [c for c in self.checks if not c['ok']]}, 'crash': crash, 'faults': faults, 'values': {k: v for k, v in self.values.items() if k}, 'shots': self.shots, 'pictures': self.pictures_checked, 'last_output': said[-15:], 'folder': str(self.dir)}
        (self.dir / 'result.json').write_text(json.dumps(r, indent=1))
        md = [f"# {self.label}: {'pass' if r['pass'] else 'FAIL'}", '', f"{r['seconds']} s, {self.where}."]
        if error: md += ['', f'**{error}**']
        if crash: md += ['', '## Crash', '', crash['summary'], ''] + [f"{i + 1}. {t}" for i, t in enumerate(crash.get('trace', []))]
        md += ['', '## Steps', ''] + [f"{s['n']}. {s['at']} s: {s['title']}" for s in self.steps] if self.steps else []
        for s in self.shots: md += ['', f"![{s['name']}]({s['file']})"]
        if faults: md += ['', '## Emulator warnings', ''] + ['- ' + f for f in faults]
        md += ['', '## Last output', '', '```', *said[-15:], '```', '']
        (self.dir / 'report.md').write_text('\n'.join(md)); return r


class Dolphin(Session):
    where = 'in Dolphin, not on a console'

    def __init__(self, *a, backend='headless', speed='1.0', bba=False, lan=False, **k):
        super().__init__(*a, **k); self.backend, self.speed, self.bba, self.lan = backend, speed, bba, lan
        if not APPS[backend].exists(): raise SystemExit(f'{APPS[backend]} is missing. Run `gcdev doctor`.')
        self.tmp = Path(tempfile.mkdtemp(prefix='gcd', dir='/tmp')); self.seen, self.raw, self.at, self.rest = {}, '', 0, ''   # /tmp because a unix socket path may be 104 bytes at most

    def start(self):
        P = self.tmp
        for d in ('Config', 'Pipes', 'MemoryWatcher'): (P / d).mkdir()
        os.mkfifo(P / 'Pipes/pad'); self.pad = os.open(P / 'Pipes/pad', os.O_RDWR | os.O_NONBLOCK)
        core = {'MMU': 'True', 'SlotA': '8', 'SlotB': '255', 'SerialPort1': '12' if self.bba else '255', 'EmulationSpeed': self.speed, 'FallbackRegion': {'NTSC-J': 0, 'NTSC-U': 1, 'PAL': 2}[self.project.c['region']]}   # without this, Dolphin guesses the region from the Mac's language settings
        if self.bba: core['BBA_BUILTIN_DNS'] = '1.1.1.1'
        if self.lan: from .lan import Lan; self.lan = Lan(P / 'lan', log=lambda s: self.quiet or print(f'  {time.time() - self.t0:6.2f}s  ({s})')); core |= {'SerialPort1': '11', 'BBA_TAPSERVER_DESTINATION': P / 'lan'}
        if self.sd:
            if self.backend != 'headless': raise SystemExit('Only the headless build has an SD card adapter')
            subprocess.run(['cp', '-c', self.sd, P / 'sd.img'], check=True); core |= {'SerialPort2': '15', 'SP2SDCardPath': P / 'sd.img', 'SlotB': '255'}
        core |= self.settings
        ini = lambda d: ''.join(f'[{s}]\n' + ''.join(f'{k} = {v}\n' for k, v in kv.items()) for s, kv in d.items())
        (P / 'Config/Dolphin.ini').write_text(ini({'Analytics': {'Enabled': 'False', 'PermissionAsked': 'True'}, 'Core': core, 'Interface': {'ConfirmStop': 'False', 'UsePanicHandlers': 'False'}, 'DSP': {'Backend': 'No Audio Output'} | ({'DumpAudio': 'True', 'DumpAudioSilent': 'True'} if self.want_video else {}), 'Input': {'BackgroundInput': 'True'}, 'Movie': {'DumpFrames': 'True', 'DumpFramesSilent': 'True'}, 'AutoUpdate': {'UpdateTrack': ''}}))
        (P / 'Config/GFX.ini').write_text(ini({'Settings': {'DumpFramesAsImages': 'True'}, 'GameSpecific': {'PerfQueriesEnable': 'True'}, 'Hacks': {'SkipDuplicateXFBs': 'False', 'EFBAccessEnable': 'True', 'XFBToTextureEnable': 'False', 'ImmediateXFBEnable': 'False'}}))
        (P / 'Config/Logger.ini').write_text(ini({'Logs': dict.fromkeys(('OSREPORT', 'BOOT', 'MASTER', 'POWERPC', 'VIDEO'), 'True'), 'Options': {'Verbosity': 3, 'WriteToConsole': 'True', 'WriteToFile': 'False'}}))
        axes = ''.join(f'{s}/{d} = `Axis {a}`\n' for s, n in (('Main Stick', 'MAIN'), ('C-Stick', 'C')) for d, a in (('Up', n + ' Y +'), ('Down', n + ' Y -'), ('Left', n + ' X -'), ('Right', n + ' X +')))
        (P / 'Config/GCPadNew.ini').write_text('[GCPad1]\nDevice = Pipe/0/pad\n' + ''.join(f'{v} = `Button {k}`\n' for k, v in PIPES.items()) + axes + 'Triggers/L-Analog = `Axis L +`\nTriggers/R-Analog = `Axis R +`\n')
        self.guard = self.elf.data.get('reload_timer', (None,))[0]                                     # libogc and libogc2 count down here once their crash screen is up
        con = self.elf.data.get('curr_con', (None,))[0]                                                # the countdown only runs if the program asked for one, but a text console opening is just as good when only the crash handler can open one
        self.con = con if con and self.elf.callers('CON_Init') | self.elf.callers('CON_InitEx') <= {'c_default_exceptionhandler', 'CON_InitEx', 'CON_Init'} else None
        self.values = {n: 0 for n in self.watched}                                                     # MemoryWatcher reports changes from zero only
        self.pc_at = self.elf.data.get('gcdev_pc', (None,))[0]; self.pc_now = 0
        c = self.elf.data.get('gcdev_crash', (None,))[0]; self.facts = {c + 4 * i: i for i in range(16)} if c else {}; self.found = {}
        where = dict(self.names) | self.facts | ({self.pc_at: None} if self.pc_at else {}) | ({self.guard: None} if self.guard else {}) | ({self.con: None} if self.con else {})
        if where:
            (P / 'MemoryWatcher/Locations.txt').write_text(''.join(f'{a:x}\n' for a in where))
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); self.sock.bind(str(P / 'MemoryWatcher/MemoryWatcher')); threading.Thread(target=self.memory, daemon=True).start()
        prog = self.program or self.elf.path; b = None if self.program else self.elf.with_args(self.args)
        if b: prog = P / 'program.elf'; prog.write_bytes(b)
        self.log = open(P / 'log', 'wb')
        cmd = [APPS[self.backend], *(['-p', 'headless'] if self.backend == 'headless' else ['-b']), '-u', P, '-e', prog]
        self.t0 = time.time(); self.p = subprocess.Popen([str(c) for c in cmd], stdout=self.log, stderr=self.log)
        self.sound = media.Sound(P / 'Dump/Audio') if self.want_video else None                        # the speakers stay quiet; Dolphin writes the sound to a file
        if self.sound: threading.Thread(target=self.sound.watch, daemon=True).start()

    def memory(self):
        while True:
            try: parts = self.sock.recv(65536).rstrip(b'\0').decode().split('\n')
            except OSError: return
            for a, v in zip(parts[::2], parts[1::2]):
                a, v = int(a.replace(',', ''), 16), int(v.replace(',', ''), 16)                      # windowed builds group digits
                if a == self.guard: self.crash = self.crash or ({'kind': 'crash screen', 'summary': 'The crash screen appeared. Build with gcdev to get the location, or read it from the picture.'} if 0 < v < 1 << 31 else None)
                elif a == self.con: self.crash = self.crash or ({'kind': 'crash screen', 'summary': 'The crash screen appeared.'} if v else None)
                elif a == self.pc_at: self.pc_now = v
                elif a in self.facts: self.found[self.facts[a]] = v
                else: self.values[self.names[a]] = v
            if self.found.get(0) and 'pc' not in (self.crash or {}):
                f = self.found; self.crash = {'kind': EXCEPTIONS.get(f.get(1, 0), f'exception {f.get(1, 0)}'), 'pc': f.get(2, 0), 'lr': f.get(3, 0), 'address': f.get(4, 0), 'frames': [f[i] for i in range(5, f[0]) if f.get(i)]}

    def recent_pcs(self):
        out = []
        for _ in range(25 if self.pc_at else 0): time.sleep(.017); out.append(self.pc_now)
        return out

    def pump(self):
        with open(self.tmp / 'log', 'rb') as f: f.seek(self.at); new = f.read()
        cut = new.rfind(b'\n') + 1
        if not cut: return
        self.at += cut; new = new[:cut].replace(b'\0', b'').decode(errors='replace'); self.raw += new
        for l in new.splitlines():
            m = re.match(r'\d+:\d+:\d+ \S+ \w\[(\w+)\]: ?(.*)', l)
            if m and m[1] != 'OSREPORT': continue
            if not m and l.startswith(('A signal was received', 'Dolphin [', 'dlopen')): continue
            l = m[2] if m else l; self.text += l + '\n'
            self.line(l)

    def full_log(self): return self.raw
    def alive(self): return self.p.poll() is None
    def send(self, l): os.write(self.pad, (l + '\n').encode())
    sent = 0
    def send_buttons(self):
        for n, b in BITS.items():
            if (self.buttons ^ self.sent) & b: self.send(('PRESS ' if self.buttons & b else 'RELEASE ') + n)
        self.sent = self.buttons
    def stick(self, x, y, which='MAIN'):
        """Moves the stick, from -1 to 1 each way; up is positive. `which='C'` is the C-stick."""
        self.send(f'SET {which} {(x + 1) / 2} {(y + 1) / 2}')
    def trigger(self, which, amount):
        """Pulls the trigger 'L' or 'R', from 0 to 1. A real one also clicks at the end, so `hold('L')` too if that matters."""
        self.pad_wait(); self.send(f'SET {which} {amount}')

    def frames(self):
        """Frame files in time order. Dolphin writes one only when the picture changes, so time comes from the file."""
        for d, _, files in os.walk(self.tmp / 'Dump/Frames'):
            for f in files:
                p = os.path.join(d, f)
                if p not in self.seen: self.seen[p] = os.stat(p).st_mtime
        return sorted(self.seen, key=lambda p: (self.seen[p], len(p), p))

    def shot(self, name, force=False):
        """Takes a picture."""
        def ready():
            return next((p for p in reversed(self.frames()[-4:]) if open(p, 'rb').read().endswith(b'IEND\xaeB`\x82')), None)
        if force: src = ready()
        else: n = len(self.frames()); self.until('a new picture', lambda: len(self.frames()) >= n + 3); src = self.until('a picture', ready)   # the first ones may have been drawn before the call
        if src: self.keep(name, lambda out: shutil.copy(src, out))
    def read_crash_screen(self, picture):
        """For programs built without the runtime, such as Swiss: get the addresses from the picture."""
        font = self.elf.data.get('console_font_8x16'); text = media.read_console(picture, self.elf.read(font[0], 4096)) if font else ''
        hexes = {k: int(v, 16) for k, v in re.findall(r'\b(SRR0|LR|DAR) ([0-9A-Fa-f]{8})', text)}
        if 'SRR0' not in hexes: return
        kind = re.search(r'Exception \((.+?)\)', text); names = {'DSI': 2, 'ISI': 3, 'Alignment': 5, 'Program': 6, 'Trap': 6}
        dump = text.split('STACK DUMP:')[-1].split('CODE DUMP')[0]
        self.crash = {'kind': EXCEPTIONS.get(names.get(kind[1] if kind else ''), kind[1] if kind else 'exception'), 'pc': hexes['SRR0'], 'lr': hexes.get('LR', 0), 'address': hexes.get('DAR', 0), 'frames': [int(x, 16) for x in re.findall(r'\b[0-9a-f]{8}\b', dump)[2:]], 'screen': text}
    def keep(self, name, write):
        f = self.dir / f"{len(self.shots) + 1:02d}-{slug(name)}.png"
        write(f); self.shots.append({'name': name, 'file': f.name, 'at': round(time.time() - self.t0, 2)}); return f

    def stop(self):
        if self.alive():
            self.p.send_signal(signal.SIGTERM)
            try: self.p.wait(5)
            except subprocess.TimeoutExpired: self.p.kill(); self.p.wait()
        if hasattr(self, 'sock'): self.sock.close()
        os.close(self.pad)

    def report(self, error, wall):
        fs = self.frames()                                                                            # the newest frame is only written on exit
        if fs and 'gcdev_crash' not in self.elf.data and 'pc' not in (self.crash or {}): self.read_crash_screen(fs[-1])   # even without a signal: a crash must never count as a pass
        if fs and not self.shots: self.keep('final picture', lambda out: shutil.copy(fs[-1], out))
        if fs and self.want_video: media.video(fs, self.seen, self.t0, wall, self.steps, self.dir / 'video.mp4', self.tmp, {'before': 'Before   ', 'after': 'After   '}.get(self.label, ''), self.sound)
        r = super().report(error, wall); shutil.rmtree(self.tmp, ignore_errors=True); return r


class Console(Session):
    """A real console running Swiss, or a stand-in. Needs a program built with gcdev."""
    where = 'on a real console'; backend = 'console'; crash_wait = .3; PORT = 4300

    def __init__(self, *a, host=None, rehearse=False, machine=None, **k):
        super().__init__(*a, **k); self.host, self.port, self.fake = host, self.PORT, None; self.rehearse, self.machine = rehearse, machine
        if machine: self.where = machine.where; self.backend = 'boot rehearsal'
        if rehearse: self.where = 'in Dolphin through the console link, not on a console'; self.backend = 'rehearsal'
        self.conn = None; self.buf = b''; self.ended = False; self.lock = threading.Lock(); self.pictures = []

    def start(self):
        from . import hw
        from .lan import THEM, US
        self.server = socket.create_server(('127.0.0.1', 0) if self.machine else ('', self.port)); self.port = self.server.getsockname()[1]; self.server.settimeout(45)
        own = {'ip': THEM} if self.machine else {} if self.rehearse else {'ip': socket.gethostbyname(self.host or '')} if self.host else {}
        b = self.elf.with_args(self.args | own | {'host': f'{US if self.machine else hw.my_ip(self.host)}:{self.port}'})
        if not b: raise SystemExit('This program was built without gcdev, so it cannot report back. Use `gcdev hw send` for it.')
        self.t0 = time.time()
        if self.rehearse: from .rehearse import FakeSwiss; self.fake = FakeSwiss(self.project, self.sd); hw.send('127.0.0.1', self.elf.loadable(b), self.elf.path.name, port=self.fake.port)
        elif self.machine: hw.send('127.0.0.1', self.elf.loadable(b), self.elf.path.name, port=self.machine.lan.port)
        else: hw.send(self.host, self.elf.loadable(b), self.elf.path.name)
        try: self.conn, _ = self.server.accept()
        except TimeoutError: raise FlowError('the program was sent, but never connected back within 45s' + (f' ({self.fake.problem})' if self.fake and self.fake.problem else ''))
        if not self.quiet: print(f'  {time.time() - self.t0:6.2f}s  (the program is running and has called back)')
        self.conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); threading.Thread(target=self.reader, daemon=True).start()
        for a in self.names: self.tell(f'watch {a:x}')

    def tell(self, l): self.conn.sendall((l + '\n').encode())
    def reader(self):
        f = self.conn.makefile('rb')
        try:
            while l := f.readline():
                l = l.decode(errors='replace').rstrip('\n')
                if l.startswith('@gc shot '):
                    w, h = map(int, l.split()[2:4]); self.pictures.append((w, h, f.read(w * h * 2))); continue
                with self.lock: self.text += l + '\n'
                self.line(l)
        except OSError: pass
        self.ended = True
    def pump(self): pass
    def recent_pcs(self):
        self.pcs = []
        try:
            for _ in range(20): self.tell('where'); time.sleep(.03)
            time.sleep(.3)
        except OSError: pass
        return self.pcs
    def full_log(self): return self.text
    def alive(self): return self.conn is not None and not self.ended
    def send_buttons(self): self.tell(f'held {self.buttons:x}')
    def stick(self, x, y, which='MAIN'): self.tell(('stick' if which == 'MAIN' else 'cstick') + f' {round(x * 100)} {round(y * 100)}')
    pulled = {'L': 0, 'R': 0}
    def trigger(self, which, amount): self.pad_wait(); self.pulled = self.pulled | {which: round(amount * 255)}; self.tell(f"triggers {self.pulled['L']} {self.pulled['R']}")
    def shot(self, name, force=False):
        if force and self.crash:                                                                      # the runtime sends one by itself after a crash
            end = time.time() + 5
            while not self.pictures and time.time() < end: time.sleep(.05)
        else: n = len(self.pictures); self.tell('shot'); self.until('the picture to arrive', lambda: len(self.pictures) > n, 15)
        w, h, d = self.pictures[-1]
        if not w: raise FlowError('the console had no picture to send')
        f = self.dir / f"{len(self.shots) + 1:02d}-{slug(name)}.png"; media.yuyv_png(d, w, h, f); self.shots.append({'name': name, 'file': f.name, 'at': round(time.time() - self.t0, 2)})
    def stop(self):
        if self.conn:
            try: self.tell('quit'); time.sleep(.2)                                                    # exit(0) goes back to Swiss, ready for the next build
            except OSError: pass
            self.conn.close()
        self.server.close()
        if self.fake: self.fake.close()

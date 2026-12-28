"""The first console session, rehearsed: gekkoboot starts the real Swiss from an SD card, and gcdev talks to it over a private network. One virtual console stays on for the whole round, as a real one would. Dolphin runs all of it, so this says nothing about real adapters, cables, timing or the exploit before gekkoboot."""
import shutil, socket, time
from pathlib import Path
from . import card, doctor
from .session import Console, Dolphin, FlowError

FILES = doctor.SUPPORT / 'rehearsal'


def remember(loader, swiss):
    FILES.mkdir(parents=True, exist_ok=True)
    for f, name in ((loader, 'gekkoboot.dol'), (swiss, 'swiss.dol')): f and shutil.copy(Path(f).expanduser(), FILES / name)
    missing = [n for n in ('gekkoboot.dol', 'swiss.dol') if not (FILES / n).exists()]
    if missing: raise SystemExit(f"{' and '.join(missing)} needed once: `gcdev hw rehearse --loader gekkoboot.dol --swiss swiss.dol`. docs/console.md says how to build them.")


class Virtual(Dolphin):
    """A console that is simply switched on. It runs whatever its loader starts, so nothing is known about the program in it. Dolphin normally ends when a program returns to its loader (it replaces the code at 0x80001800); it leaves that address alone only when cheats are allowed, and none are defined here."""
    where = 'in Dolphin, with gekkoboot and the real Swiss, not on a console'

    def __init__(self, project, out, name='ipl.dol', label='console'):
        """`name` is what Swiss is called on the card. gekkoboot only finds ipl.dol, so under any other name Swiss is started directly."""
        out.mkdir(parents=True, exist_ok=True); image = out / f'{label}.img'; image.unlink(missing_ok=True)
        card.make(image, 256, {name: (FILES / 'swiss.dol').read_bytes()})
        super().__init__(project, project.elf, label=label, out=out, video=False, lan=True, sd=image, program=FILES / ('gekkoboot.dol' if name == 'ipl.dol' else 'swiss.dol'), quiet=True, settings={'EnableCheats': 'True'}); self.elf.data = {}; self.image = image

    def first_start(self):
        """Swiss opens its settings the first time. Its network starts by itself with a WIZnet or ENC28J60 adapter, but not with Nintendo's, which is what Dolphin has."""
        self.wait(4); self.shot('swiss first start')
        for _ in range(3): self.press('R'); self.wait(.3)
        self.press('D_RIGHT'); self.wait(.3); self.press('B'); self.wait(.3); self.press('D_LEFT'); self.wait(.3); self.shot('save and exit'); self.press('A')

    def swiss_ready(self, starts, timeout=45):
        """Wait until Swiss has come up `starts` times in all and accepts programs. Only Swiss asks for an address, so asking is how it is told from a program."""
        t = time.time(); self.until('Swiss to come up', lambda: self.lan.asked >= starts, timeout)
        while True:
            n = self.lan.opened; s = socket.create_connection(('127.0.0.1', self.lan.port)); end = time.time() + 1
            while self.lan.opened == n and time.time() < end: self.wait(.05)
            s.close()
            if self.lan.opened > n: return round(time.time() - t, 1)
            if time.time() - t > timeout: raise FlowError('Swiss is up but does not accept programs')

    def stop(self): super().stop(); self.lan.close()
    def close(self): self.stop(); self.pump(); r = self.report(None, time.time() - self.t0); self.image.unlink(missing_ok=True); return r


def run(p, jobs):
    """Every flow in turn on one power-on, then a program that hangs for good. Returns the steps as (what, passed, detail)."""
    out = p.out / 'boot-rehearsal'; done = []; starts = 1
    def step(what, fn):
        try: d = fn(); ok = True
        except FlowError as e: d, ok = str(e), False
        done.append((what, ok, d)); print(f"  {'ok  ' if ok else 'FAIL'} {what}" + (f' ({d})' if d else '')); return ok
    m = Virtual(p, out); m.limit = 1e9; m.start()
    try:
        def boot(): m.first_start(); return f'{m.swiss_ready(1)}s after saving the settings'
        if not step('gekkoboot starts Swiss from the SD card, and Swiss joins the network', boot): m.shot('stuck', force=True); return done
        for name, job in jobs:
            def one():
                r = job(m)
                if not r['pass']: raise FlowError(r['error'] or 'failed')
            step(f'{name}: sent to Swiss, runs, reports back', one); starts += 1
            if not step('  then Swiss comes back by itself', lambda: f'{m.swiss_ready(starts)}s'): m.shot('stuck', force=True); return done
        m.shot('swiss after all of them')
        def freeze():
            c = Console(p, p.elf, label='freeze', out=out, args={'scene': 'freeze'}, video=False, quiet=True, machine=m); c.start(); c.wait_log('freezing now'); c.wait(2); c.stop()
            try: m.swiss_ready(starts + 1, 30)
            except FlowError: return 'as expected: only the power button helps, then Melee again'
            raise FlowError('it came back, which this program should make impossible')
        step('a program that stops everything does not come back', freeze)
    finally: m.close()
    return done


def wrong_name(p, job):
    """Swiss runs, but is not on the card under a name that its own loader looks for. Returns what happened after a program ended."""
    m = Virtual(p, p.out / 'boot-rehearsal', name='swiss.dol', label='wrong-name'); m.limit = 1e9; m.start()
    try:
        m.first_start(); m.swiss_ready(1); r = job(m)
        if not r['pass']: return False, r['error']
        try: m.swiss_ready(2, 30); return False, 'Swiss came back, which it should not be able to'
        except FlowError: return True, 'as expected: a trip through Melee after every run'
    except FlowError as e: return False, str(e)
    finally: m.close()

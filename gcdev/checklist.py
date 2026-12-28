"""Steps on real hardware that a person must judge, asked one at a time and written down with the date, the commit and the equipment."""
import json, shlex, subprocess, sys, time
from . import doctor
from .project import HOME, sh

WORDS = {'y': 'yes', 'n': 'NO', 's': 'skipped'}


def ask(q):
    print(q, end=' ', flush=True); a = sys.stdin.readline()
    if not a: print('\nStopped. What you answered is saved.'); raise SystemExit(1)
    return a.strip()


def run(p, commit, again=False):
    steps = p.c['checklist']
    if not steps: raise SystemExit('This project has no `checklist` in gcdev.toml. See docs/console.md.')
    save = p.out / 'checklist.json'; p.out.mkdir(exist_ok=True); old = json.loads(save.read_text()) if save.exists() and not again else {}; kit = doctor.settings().get('equipment', '')
    if old.get('commit') != commit or old.get('finished'): old = {}
    kit = ask(f'Which console and adapters? [{kit}]' if kit else 'Which console and adapters?') or kit; doctor.remember(equipment=kit); r = {'commit': commit, 'date': time.strftime('%Y-%m-%d'), 'equipment': kit, 'answers': old.get('answers', {}), 'finished': False}
    for i, s in enumerate(steps, 1):
        text, command = (s, None) if isinstance(s, str) else (s['say'], s.get('run'))
        if r['answers'].get(text, {}).get('answer') == 'yes': print(f'{i}/{len(steps)} already done: {text}'); continue
        print(f'\n{i}/{len(steps)} {text}'); note = ''
        if command:
            print(f'  $ {command}'); x = subprocess.run([str(HOME / 'bin/gcdev') if w == 'gcdev' else w for w in shlex.split(command)], cwd=p.dir, stdin=subprocess.DEVNULL); a = 'y' if x.returncode == 0 else 'n'
            if a == 'n': note = f'the command ended with code {x.returncode}'
        else:
            while (a := ask('  [y]es, [n]o or [s]kip?').lower()[:1]) not in WORDS: pass
        if a == 'n': note = '; '.join(t for t in (note, ask('  What did you see?')) if t)
        r['answers'][text] = {'answer': WORDS[a]} | ({'note': note} if note else {}); save.write_text(json.dumps(r, indent=1))
        if a == 'n' and not isinstance(s, str) and s.get('needed'): print('\nThe rest needs this step, so stop here. Run the checklist again to go on.'); break
    else: r['finished'] = True; save.write_text(json.dumps(r, indent=1))
    folder = p.dir / 'hardware'; folder.mkdir(exist_ok=True); f = folder / f"{r['date']}-{commit}.md"
    f.write_text(f"# {p.name} on a real GameCube, {r['date']}\n\nCommit `{commit}`. {r['equipment']}\n\n| Step | Result | Seen |\n|---|---|---|\n" + ''.join(f"| {k.replace('|', '/')} | {v['answer']} | {v.get('note', '').replace('|', '/')} |\n" for k, v in r['answers'].items()) + ('' if r['finished'] else '\nNot finished.\n'))
    no = sum(v['answer'] == 'NO' for v in r['answers'].values()); print(f"\n{len(r['answers'])} of {len(steps)} steps answered, {no} failed. Written to {f}"); return 0 if r['finished'] and not no else 1

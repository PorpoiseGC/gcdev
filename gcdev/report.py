"""One page a person can review in a minute: clips, before and after pictures, tests, and what was not checked."""
import html, json, shutil, time
from pathlib import Path

CSS = """:root{color-scheme:light dark;--bg:#fafafa;--fg:#1c1c1e;--dim:#6b6b70;--line:#dcdce0;--ok:#1a7f37;--bad:#c2301c}@media(prefers-color-scheme:dark){:root{--bg:#141416;--fg:#ececee;--dim:#9a9aa0;--line:#303034;--ok:#4cc26a;--bad:#ff7b66}}
body{font:16px/1.5 -apple-system,system-ui,sans-serif;background:var(--bg);color:var(--fg);max-width:1080px;margin:0 auto;padding:32px 20px 80px}h1{font-size:28px;line-height:1.2;margin:0 0 4px}h2{font-size:20px;margin:44px 0 12px}h3{font-size:15px;margin:24px 0 8px}p{margin:8px 0}.dim{color:var(--dim)}.ok{color:var(--ok)}.bad{color:var(--bad)}
video,img{width:100%;display:block;border-radius:6px;background:#000}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}.three{grid-template-columns:1fr 1fr 1fr}figure{margin:0}figcaption{font-size:14px;color:var(--dim);margin-top:4px}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:7px 12px 7px 0;border-top:1px solid var(--line);vertical-align:top}th{font-weight:600}pre{white-space:pre-wrap;font-size:13px}@media(max-width:640px){.pair,.three{grid-template-columns:1fr}}"""


def read(p): return json.loads(p.read_text()) if p.exists() else None


def write(p, title, note=''):
    out = p.out / 'report'; shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True); e = html.escape; H, M, n = [], [], 0
    def keep(f):
        nonlocal n; n += 1; to = out / f'{n:02d}-{Path(f).name}'; shutil.copy(f, to); return to.name
    def fig(f, cap): return f'<figure><img src="{keep(f)}" alt="{e(cap)}"><figcaption>{e(cap)}</figcaption></figure>'
    last, console = read(p.out / 'last.json'), read(p.out / 'last-console.json')
    def verdict(r, where):
        if not r: return f'{where}: not run'
        g = sum(x['pass'] for x in r['results']); return f"{where}: {g} of {len(r['results'])} passed" + (f" ({r['when']}, {r['commit']})" if r.get('when') else '')
    lines = [verdict(last, 'Tested in Dolphin'), verdict(console, 'Tested on a console')]
    H.append(f'<h1>{e(title)}</h1><p class="dim">{e(p.name)}, {time.strftime("%-d %B %Y")}</p>' + (f'<p>{e(note)}</p>' if note else '') + ''.join(f'<p><strong>{e(l)}</strong></p>' for l in lines)); M += [f'# {title}', '', *([note, ''] if note else []), *[f'- **{l}**' for l in lines], '']
    for f in sorted((p.out / 'compare').glob('*/compare.json')):
        c = read(f); d = f.parent; b, a = read(d / 'before/result.json'), read(d / 'after/result.json')
        H.append(f"<h2>{e(c['flow'])}</h2>"); M += [f"## {c['flow']}", '', f"Before is `{c['before']}`, after is `{c['after']}`.", '']
        for side, r in (('Before', b), ('After', a)):
            if r['error']: H.append(f'<p class="bad">{side}: {e(r["error"])}</p>'); M.append(f"- {side}: {r['error']}")
            if r['crash'] and r['crash'].get('trace'): t = r['crash']['summary'] + '\n' + '\n'.join(r['crash']['trace']); H.append(f'<pre>{e(t)}</pre>'); M += ['', '```', t, '```', '']
        if (d / 'compare.mp4').exists(): v = keep(d / 'compare.mp4'); H.append(f'<video src="{v}" controls muted loop playsinline preload="metadata"></video><p class="dim">Before ({e(c["before"])}) on the left, after ({e(c["after"])}) on the right.</p>'); M += [f'Clip: `{v}`', '']
        after = {s['name']: s for s in a['shots']}
        for s in b['shots']:
            if s['name'] in after and s['name'] != 'at failure': H.append(f"<h3>{e(s['name'].capitalize())}</h3><div class=\"pair\">{fig(d / 'before' / s['file'], 'Before')}{fig(d / 'after' / after[s['name']]['file'], 'After')}</div>")
    if last:
        changed = [(r, x) for r in last['results'] for x in r.get('pictures', []) if x['status'] in ('changed', 'new')]
        if changed:
            H.append('<h2>Pictures waiting for approval</h2>'); M += ['## Pictures waiting for approval', '']
            for r, x in changed:
                w = f"{r['label']}: {x['name']}" + (f", {x['share']:.1%} of the picture differs" if x.get('share') else ''); d = Path(r['folder']); M.append(f'- {w}')
                H.append(f'<h3>{e(w)}</h3><div class="pair three">' + (fig(x['approved'], 'Approved') if x['status'] == 'changed' else '') + fig(d / x['file'], 'Now') + (fig(d / x['diff'], 'Difference') if x.get('diff') else '') + '</div>')
        H.append(f"<h2>Tests</h2><table><tr><th>Test</th><th>Result</th><th>Time</th></tr>" + ''.join(f"<tr><td>{e(r['label'])}</td><td class=\"{'ok' if r['pass'] else 'bad'}\">{'Passed' if r['pass'] else e('Failed: ' + str(r['error']))}</td><td>{r['seconds']} s</td></tr>" for r in last['results']) + '</table>')
        M += ['', '| Test | Result |', '|---|---|'] + [f"| {r['label']} | {'passed' if r['pass'] else 'FAILED: ' + str(r['error']).replace('|', '/')} |" for r in last['results']]
    c = read(p.out / 'checklist.json')
    if c:
        H.append(f"<h2>On a real GameCube</h2><p class=\"dim\">{e(c['date'])}, commit {e(c['commit'])}, {e(c['equipment'])}</p><table>" + ''.join(f"<tr><td>{e(k)}</td><td class=\"{'ok' if v['answer'] == 'yes' else 'bad' if v['answer'] == 'NO' else ''}\">{v['answer']}</td><td>{e(v.get('note', ''))}</td></tr>" for k, v in c['answers'].items()) + '</table>')
        M += ['', f"## On a real GameCube ({c['date']}, {c['commit']}, {c['equipment']})", ''] + [f"- {k}: {v['answer']}" + (f" ({v['note']})" if v.get('note') else '') for k, v in c['answers'].items()]
    if not console and not c: s = 'Nothing here was run on a real GameCube.'; H.append(f'<h2>Not checked</h2><p>{s}</p>'); M += ['', f'**Not checked:** {s}']
    (out / 'index.html').write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{e(title)}</title><style>{CSS}</style><body>' + '\n'.join(H) + '</body></html>'); (out / 'report.md').write_text('\n'.join(M) + '\n'); return out

"""Turn the runtime's events into numbers, a timeline, a flame graph and a verdict against a budget."""
import json, re
from collections import Counter, defaultdict
from html import escape


def pct(v, p): v = sorted(v); return v[min(len(v) - 1, int(len(v) * p / 100))] if v else 0


def parse(text):
    m = None
    for m in re.finditer(r'@gc perf begin (\d+) (\d+) (\d+)\n(.*?)@gc perf end', text, re.S): pass
    if not m: return None
    khz, lost, names, ev, stacks = int(m[1]), int(m[3]), {}, [], []
    for l in m[4].splitlines():
        if l.startswith('@gc name '): _, _, i, n = l.split(' ', 3); names[int(i)] = n
        elif l.startswith('@gc e '):
            for e in l[6:].split():
                t, kind, i, v = re.match(r'([0-9a-f]+)([A-Z])([0-9a-f]+),([0-9a-f]+)$', e).groups(); ev.append([int(t, 16), kind, int(i, 16), int(v, 16)])
        elif l.startswith('@gc s '): stacks.append([int(x, 16) for x in l[6:].split()])
    base = hi = 0; prev = None
    for e in ev:                                                                                     # 32-bit ticks wrap every 106 s
        if prev is not None and e[0] < prev - (1 << 31): hi += 1 << 32
        prev = e[0]; e[0] += hi
    base = ev[0][0] if ev else 0
    for e in ev: e[0] = (e[0] - base) * 1000 / khz                                                   # microseconds
    return {'names': names, 'events': ev, 'stacks': stacks, 'lost': lost}


def analyse(d, elf, console):
    names, frames, zones, gpu, counts, open_, spans = d['names'], [], defaultdict(lambda: defaultdict(float)), defaultdict(lambda: defaultdict(float)), defaultdict(list), [], []
    waiting, gpu_free, f = [], 0, -1
    for t, k, i, v in d['events']:
        n = names.get(i, '?')
        if k == 'F': frames.append(t); f += 1
        elif k == 'B': open_.append((n, t))
        elif k == 'E' and open_:
            n, s = open_.pop(); zones[n][f] += t - s; spans.append(('CPU', n, s, t))
        elif k == 'S': waiting.append((i, t))
        elif k == 'G':
            merged, s0 = [], None                                                                    # passes that finish together raise one interrupt, for the last of them
            while waiting:
                j, s = waiting.pop(0); merged.append(names.get(j, '?')); s0 = s if s0 is None else s0
                if j == i: break
            if merged: n = ' + '.join(merged); s = max(s0, gpu_free); gpu[n][f] += t - s; spans.append(('GPU', n, s, t))
            gpu_free = t
        elif k == 'C': counts[n].append(v)
    ft = [b - a for a, b in zip(frames, frames[1:])]; n = len(ft)
    row = lambda z: {k: {'avg_ms': round(sum(v.values()) / max(n, 1) / 1000, 3), 'p99_ms': round(pct(list(v.values()), 99) / 1000, 3), 'max_ms': round(max(v.values()) / 1000, 3)} for k, v in z.items()}
    slow = 1.5 * (pct(ft, 50) or 1)
    s = {'frames': n, 'timing_is_real': console, 'frame_ms': {'avg': round(sum(ft) / max(n, 1) / 1000, 3), 'p99': round(pct(ft, 99) / 1000, 3), 'max': round(max(ft, default=0) / 1000, 3)}, 'long_frames': sum(x > slow for x in ft),
         'cpu': row(zones), 'gpu': row(gpu), 'counts': {k: {'avg': round(sum(v) / len(v), 1), 'max': max(v)} for k, v in counts.items()}, 'lost_events': d['lost']}
    if 'pixels' in counts: s['overdraw'] = round(sum(counts['pixels']) / len(counts['pixels']) / 307200, 2)
    folded, own = Counter(), Counter()
    for st in d['stacks']:
        pc, lr, *up = st + [0] * (2 - len(st)); chain = [elf.function(pc) or '?']; l = elf.function(lr - 4)
        if l and l != chain[0] and (not up or lr != up[0]): chain.append(l)                           # a leaf function keeps its caller in LR; LR inside itself is stale
        for a in up:
            g = elf.function(a - 4)
            if g: chain.append(g)
        folded[';'.join(reversed(chain))] += 1; own[chain[0]] += 1
    all_ = sum(own.values()); idle = own.pop('idle_func', 0); s['idle_share'] = round(idle / all_ * 100, 1) if all_ else None
    for k in [k for k in folded if k.endswith('idle_func')]: del folded[k]
    s['samples'] = sum(own.values()); s['hot'] = [{'function': k, 'share': round(v / s['samples'] * 100, 1)} for k, v in own.most_common(12)]
    return s, spans, frames, folded, counts


def trace(spans, frames, counts):
    e = [{'ph': 'M', 'pid': 1, 'tid': i, 'name': 'thread_name', 'args': {'name': n}} for i, n in ((1, 'CPU'), (2, 'GPU'), (3, 'Frames'))]
    e += [{'ph': 'X', 'pid': 1, 'tid': 1 if w == 'CPU' else 2, 'name': n, 'ts': a, 'dur': b - a} for w, n, a, b in spans]
    e += [{'ph': 'X', 'pid': 1, 'tid': 3, 'name': f'frame {i}', 'ts': a, 'dur': b - a} for i, (a, b) in enumerate(zip(frames, frames[1:]))]
    e += [{'ph': 'C', 'pid': 1, 'name': n, 'ts': t, 'args': {n: v}} for n, vs in counts.items() for t, v in zip(frames[1:], vs)]
    return {'traceEvents': e, 'displayTimeUnit': 'ms'}


def flame(folded, title):
    tree = {}
    for path, c in folded.items():
        node = tree
        for p in path.split(';'): e = node.setdefault(p, [0, {}]); e[0] += c; node = e[1]
    total = sum(folded.values()) or 1; W, H = 1200, 20; rows = []; deep = 0
    def draw(node, x, y):
        nonlocal deep
        deep = max(deep, y)
        for n, (c, kids) in sorted(node.items()):
            w = c / total * W; hue = sum(map(ord, n)) % 40 + 10
            if w >= .5: rows.append((x, y, w, n, c, hue)); draw(kids, x, y + 1)
            x += w
    draw(tree, 0, 0); hgt = (deep + 1) * H + 40
    body = ''.join(f'<g><title>{escape(n)}: {c / total:.1%} ({c} samples)</title><rect x="{x:.1f}" y="{hgt - (y + 1) * H:.0f}" width="{max(w - .5, .5):.1f}" height="{H - 1}" fill="hsl({hue} 85% 62%)"/>' + (f'<text x="{x + 4:.1f}" y="{hgt - y * H - 6:.0f}">{escape(n[:int(w / 7.2)])}</text>' if w > 30 else '') + '</g>' for x, y, w, n, c, hue in rows)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {hgt}" font-family="Menlo,monospace" font-size="12"><rect width="100%" height="100%" fill="#fff"/><text x="4" y="18">{escape(title)}</text>{body}</svg>'


TIMED = ('frame_ms', 'cpu.', 'gpu.', 'long_frames')


def judge(s, budget):
    """Budget keys: frame_ms_p99, frame_ms_max, long_frames, overdraw, draws, vertices, display_lists, or cpu.ZONE / gpu.PASS (ms, 99th percentile). Times count only on a console."""
    out = []
    for k, limit in budget.items():
        if k in ('frame_ms_p99', 'frame_ms_max'): v = s['frame_ms'][k[9:]]
        elif k == 'long_frames': v = s[k]
        elif k == 'overdraw': v = s.get('overdraw')
        elif k[:4] in ('cpu.', 'gpu.'): v = s[k[:3]].get(k[4:], {}).get('p99_ms')
        else: v = s['counts'].get(k, {}).get('max')
        judged = s['timing_is_real'] or not k.startswith(TIMED)
        out.append({'limit': k, 'allowed': limit, 'measured': v, 'ok': (v is not None and v <= limit) if judged else None})
    return out


def write(text, elf, folder, console, budget, label):
    d = parse(text)
    if not d: return None
    s, spans, frames, folded, counts = analyse(d, elf, console); s['budget'] = judge(s, budget)
    (folder / 'timeline.json').write_text(json.dumps(trace(spans, frames, counts))); (folder / 'flame.svg').write_text(flame(folded, f"{label}: {s['samples']} samples, {'console' if console else 'Dolphin (instructions, not time)'}"))
    (folder / 'stacks.txt').write_text(''.join(f'{k} {v}\n' for k, v in folded.most_common())); (folder / 'perf.json').write_text(json.dumps(s, indent=1))
    (folder / 'perf.md').write_text(summary(s, label)); return s


def summary(s, label):
    o = [f'# Performance: {label}', '', f"{s['frames']} frames. " + ('Measured on a console.' if s['timing_is_real'] else '**Dolphin run: trust the counts and the hot functions, never the milliseconds.**'), '']
    if s['budget']:
        o += ['| Budget | Allowed | Measured | |', '|---|---|---|---|'] + [f"| {b['limit']} | {b['allowed']} | {b['measured']} | {'needs a console' if b['ok'] is None else 'ok' if b['ok'] else '**OVER**'} |" for b in s['budget']] + ['']
    o += [f"Frame: average {s['frame_ms']['avg']} ms, 99th percentile {s['frame_ms']['p99']}, worst {s['frame_ms']['max']}. Long frames: {s['long_frames']}. Overdraw: {s.get('overdraw', 'n/a')}.", '', '| Zone | Average ms | 99% ms | Worst ms |', '|---|---|---|---|']
    o += [f"| {w} {k} | {v['avg_ms']} | {v['p99_ms']} | {v['max_ms']} |" for w in ('cpu', 'gpu') for k, v in s[w].items()]
    o += ['', '| Per frame | Average | Most |', '|---|---|---|'] + [f"| {k} | {v['avg']} | {v['max']} |" for k, v in s['counts'].items()]
    o += ['', f"CPU idle in {s['idle_share']}% of samples. The rest, {s['samples']} samples:"]
    o += ['', '| Function | Share of busy samples |', '|---|---|'] + [f"| {h['function']} | {h['share']}% |" for h in s['hot']]
    if s['lost_events']: o += ['', f"**{s['lost_events']} events did not fit.** Record fewer frames or zones."]
    return '\n'.join(o) + '\n'

"""Price charts and commodity pages, checked again with separate code.

Data: chart prices against data/prices.json at shared dates, and trusts holding the same thing against
each other. Page: every figure under a chart worked out from the file, then spans, comparing, keys and gaps."""
import json, random, re, statistics, sys, threading
from collections import defaultdict
from datetime import date
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
class Q(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=str(ROOT), **k)
    def log_message(self, *a): pass
srv = ThreadingHTTPServer(('127.0.0.1', 0), Q); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/index.html'
fails = 0
def check(ok, why):
    global fails; fails += not ok; print(f'  {"ok  " if ok else "FAIL"} {why}')

LINES = {}
for f in (ROOT / 'data/charts').glob('*.json'):
    j = json.loads(f.read_text())
    for k, x in j['t'].items(): LINES[k] = {j['days'][x[0] + i]: v for i, v in enumerate(x[1]) if v is not None}
check(len(LINES) > 9000 and all(v > 0 for x in LINES.values() for v in x.values()), f'{len(LINES):,} companies have a line, no price at or below zero')
P = json.loads((ROOT / 'data/prices.json').read_text()); days = P['days']; same = odd = 0
for k, row in P['t'].items():
    for d, v in zip(days[-len(row[2]):], row[2]):
        w = LINES.get(k, {}).get(d)
        if v and w: same += 1; odd += abs(w / v - 1) > 0.02
check(same > 5000 and odd / same < 0.01, f'{same:,} prices also in prices.json, {odd} more than 2% apart')

C = json.loads((ROOT / 'data/commodities.json').read_text()); kinds = defaultdict(list)
for t, r in C.items():
    kinds[r['what']].append(t)
    ds = [d for d, _ in r['v']]
    if ds != sorted(set(ds)) or min(v for _, v in r['v']) <= 0: check(False, f'{t} dates in order, values above zero')
moves = defaultdict(list)
# Paid out part of what they held in that quarter, by their own filings: two spin-offs and one staking payout.
PAID = {('GBTC', '2024-09-30'), ('ETHE', '2024-09-30'), ('TSOL', '2026-03-31')}
for what, ts in kinds.items():
    if what.startswith('A mix') or C[ts[0]]['how'] == 'futures': continue
    for t in ts:
        for (a, x), (b, y) in zip(C[t]['v'], C[t]['v'][1:]): (t, b) in PAID or moves[what, a, b].append((t, y / x))
n = bad = 0
for k, m in moves.items():
    if len(m) < 2: continue
    mid = statistics.median(x for _, x in m)
    for t, x in m:
        n += 1
        if abs(x / mid - 1) > 0.03: bad += 1; print('    apart:', t, k, round(x, 3), round(mid, 3))
check(n > 100 and not bad, f'{n} moves of trusts holding the same thing agree within 3%')
check(all(abs(r['size'] / r['shares'] / r['v'][-1][1] - 1) < 0.011 for r in C.values() if 'size' in r), 'size over shares is the newest value per share')
each = defaultdict(list)
for t, r in C.items():
    if 'units' in r: each[r['what'], r['v'][-1][0]].append(r['size'] / r['units'])
check(all(max(v) / min(v) < 1.03 for v in each.values()) and len(each) > 5, f'ounces and coins agree on the price of one, {len(each)} groups')

def facts(L):
    ds = sorted(L); a, b = L[ds[0]], L[ds[-1]]; top = fall = 0
    for d in ds: top = max(top, L[d]); fall = min(fall, L[d] / top - 1)
    y0, y1 = ds[0], ds[-1]; yrs = ((int(y1[:4]) - int(y0[:4])) * 12 + int(y1[5:7]) - int(y0[5:7])) / 12
    return {'Change': b / a - 1, 'Average a year': (b / a) ** (1 / yrs) - 1 if yrs >= 2 else None, 'Largest fall': fall}
def num(s): return float(re.search(r'[+-]?[\d,]+\.?\d*', s.replace('\u2212', '-')).group().replace(',', '')) / 100
READ = "id=>Object.fromEntries([...document.querySelectorAll('#'+id+' .stat')].map(x=>[x.querySelector('dt').textContent,x.querySelector('dd').textContent]))"
def agrees(pg, box, L, why):
    got = pg.evaluate(READ, box); want = {k: v for k, v in facts(L).items() if v is not None}
    ok = all(k in got and (abs(num(got[k]) - v) < 0.00051 if got[k] != 'none' else v == 0) for k, v in want.items()); check(ok, why)
    if not ok: print('   ', got, want)

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def page(tab, **k):
        pg = b.new_context(**k).new_page(); pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: m.type == 'error' and errs.append(m.text)); pg.goto(URL + tab); return pg
    big = [c[0] for c in json.loads((ROOT / 'data/reverse-index.json').read_text())['co'] if LINES.get(c[0]) and len(LINES[c[0]]) > 70 and re.fullmatch(r'[A-Z]+( \+ [A-Z]+)?', c[0])]
    random.seed(7)
    pg = page('#finder=NVDA')
    for k in ['NVDA', 'TSLA', 'AAPL', 'GOOGL + GOOG'] + random.sample(big, 6):
        pg.goto(URL + '#finder=' + k.replace(' ', '%20').replace('+', '%2B')); pg.wait_for_selector('#co-line .pl-now'); pg.wait_for_timeout(150)
        agrees(pg, 'co-line', LINES[k], f'{k}: change, yearly average and largest fall')
    pg.goto(URL + '#finder=NVDA'); pg.wait_for_timeout(300); pg.click('#co-line [data-span="3"]')
    L = LINES['NVDA']; end = max(L); cut = f'{int(end[:4]) - 3}{end[4:7]}'
    agrees(pg, 'co-line', {d: v for d, v in L.items() if d[:7] >= cut}, 'three years only')
    pg.fill('#co-and', 'advanced micro dev'); pg.press('#co-and', 'Enter'); pg.wait_for_selector('#co-line .key'); t = pg.inner_text('#co-line .stats')
    A = {d: v for d, v in LINES['AMD'].items() if d[:7] >= cut}; check(f"AMD {facts(A)['Change'] * 100:+.1f}%" in t, 'a second company beside it, same dates')
    check(pg.locator('#co-line .pl-field path[stroke]').count() == 2 and not pg.locator('#co-line [data-mode="price"]').count(), 'two lines share one scale of change')
    pg.focus('#co-line .pl-field'); pg.keyboard.press('End'); s = pg.inner_text('#tip') if pg.locator('#tip').count() else pg.get_attribute('#co-line .pl-field', 'aria-label')
    check(f'{L[end]:,.2f}' in s, 'arrow keys read a date'); pg.keyboard.press('ArrowLeft'); check(f'{L[sorted(L)[-2]]:,.2f}' in pg.get_attribute('#co-line .pl-field', 'aria-label'), 'and step back one')
    pg.click('#co-line [data-and=""]'); pg.wait_for_selector('#co-line [data-mode="price"]'); check(not pg.locator('#co-line .key').count(), 'removing it brings the price back')
    pg.click('#co-line summary'); ds = sorted(L); cells = [round((L[y] / L[x] - 1) * 100) for x, y in zip(ds, ds[1:])]
    shown = [int(x.replace('\u2212', '-')) for x in pg.locator('#co-line .pl-grid td.fig').all_inner_texts()]; check(len(shown) == len(cells) and all(abs(x - y) <= 1 for x, y in zip(sorted(shown), sorted(cells))), f'{len(cells)} months in the table')
    gone = next(c[0] for c in json.loads((ROOT / 'data/reverse-index.json').read_text())['co'] if c[0] not in LINES and re.fullmatch('[A-Z]{2,4}', c[0]))
    pg.goto(URL + '#finder=' + gone); pg.wait_for_timeout(700); check('No price history on file' in pg.inner_text('#co-line') and '$' not in pg.inner_text('#co-line'), f'{gone} has no line and says so')
    text = pg.inner_text('body').lower(); check(not re.search(r'\b(buy|sell|undervalued|overweight)\b', text), 'no trading language')
    pg = page('#dashboard'); pg.goto(URL.replace('index.html', 'compare/style.css')); pg.evaluate("localStorage.setItem('look-through-holdings', JSON.stringify({picked:[],pasted:'VOO, 1000'}))"); pg.goto(URL + '#stocks'); pg.fill('#pk-q', 'MSFT'); pg.click('#pk-hits button >> nth=0') if pg.locator('#pk-hits').count() else None; pg.wait_for_selector('#pk-line .pl-now'); agrees(pg, 'pk-line', LINES['MSFT'], 'Explore has the same chart')
    for t in ['GLD', 'USO', 'IBIT', 'PPLT']:
        pg = page('#add=' + t); pg.wait_for_selector('#raw-line .pl-now'); x = pg.inner_text('#fd-out')
        agrees(pg, 'raw-line', dict(C[t]['v']), f'{t}: change and largest fall')
        check(C[t]['what'] in x and f"{C[t]['v'][-1][1]:,.2f}" in x and (f"{C[t]['cost']:.2f}%" in x if 'cost' in C[t] else 'Cost in a year\n' not in x.split('Value per share')[0]), f'{t}: what it holds, value and cost')
        check(('Futures expire' in x) == (C[t]['how'] == 'futures'), f'{t}: futures note only where it applies')
    pg = b.new_context().new_page(); pg.route('**/data/charts/*', lambda r: r.abort()); pg.route('**/data/commodities.json', lambda r: r.abort())
    pg.goto(URL + '#finder=NVDA'); pg.wait_for_selector('#co-line .flag'); check('did not load' in pg.inner_text('#co-line'), 'a failed download is named')
    pg.goto(URL + '#add=GLD'); pg.wait_for_timeout(800); check('did not load' in pg.inner_text('#fd-out'), 'and on a commodity page')
    pg = page('#finder=TSLA', viewport={'width': 390, 'height': 800}, is_mobile=True, has_touch=True); pg.wait_for_selector('#co-line .pl-now'); check(pg.evaluate('document.documentElement.scrollWidth') <= 390, 'fits a phone')
    # no two labels touch, on any span or way of showing it
    LABELS = '''()=>{const o=[], f=document.querySelector('#co-line .pl-plot'); f.querySelectorAll('.pl-mark b,.pl-x span,.pl-y span').forEach(e=>{const r=e.getBoundingClientRect(); if(r.width&&e.textContent.trim()) o.push([e.textContent,r.left,r.top,r.right,r.bottom]);});
      const hit=[]; o.forEach((a,i)=>o.slice(i+1).forEach(b=>{ if(a[1]<b[3]-.5&&b[1]<a[3]-.5&&a[2]<b[4]-.5&&b[2]<a[4]-.5) hit.push(a[0]+' / '+b[0]); })); o.forEach(a=>{ if(a[1]<0||a[3]>innerWidth) hit.push(a[0]+' off screen'); });
      const next=document.querySelector('#co-line .pl-plot').nextElementSibling, low=Math.max(...o.map(a=>a[4])); if(next&&next.getBoundingClientRect().height&&next.getBoundingClientRect().top<low-.5) hit.push('label over '+next.className); return [o.length,hit];}'''
    for w in (360, 390, 1280):
        q = page('#finder=NVDA', viewport={'width': w, 'height': 800}, is_mobile=w < 500, has_touch=w < 500)
        for k in ('NVDA', 'TSLA', 'AAPL', 'GE'):
            q.goto(URL + '#finder=' + k); q.wait_for_selector('#co-line .pl-now'); q.wait_for_timeout(150); bad = []; seen = 0
            spans = q.evaluate("[...document.querySelectorAll('#co-line [data-span]')].map(x=>x.dataset.span)"); modes = q.evaluate("[...document.querySelectorAll('#co-line [data-mode]')].map(x=>x.dataset.mode)")
            for m in modes:
                q.click(f'#co-line [data-mode="{m}"]')
                for s in spans:
                    q.click(f'#co-line [data-span="{s}"]'); q.wait_for_timeout(40); n, hit = q.evaluate(LABELS); seen += n; bad += [f'{m} {s}: {h}' for h in hit]
            check(len(spans) > 2 and modes and seen > 20 and not bad, f'{k} at {w}px: {seen} labels on {len(spans)} spans and {len(modes)} views, none overlap {bad[:4]}')
        q.context.close()
    check(not errs, f'no page errors {errs[:3]}')
print('RESULT:', 'FAIL' if fails else 'PASS'); sys.exit(bool(fails))

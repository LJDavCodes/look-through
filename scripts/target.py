"""Vanguard target-date and LifeStrategy funds, worked out again from the raw filings.

Company weights are summed by legal ID with separate code, then compared with what the page's own
script gives, for every one of them. Then the page itself is driven with one of them."""
import json, re, subprocess, threading
from collections import defaultdict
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
raw = lambda t, d='holdings': json.loads((ROOT / f'data/{d}/{t}.json').read_text())
norm = lambda s: re.sub(r'[^A-Z0-9]+', ' ', (s or '').upper()).strip()
funds = [t for t in json.loads((ROOT / 'data/holdings/manifest.json').read_text())['funds'] if norm(raw(t).get('series')).startswith(('VANGUARD TARGET RETIREMENT', 'VANGUARD LIFESTRATEGY'))]
check(len(funds) >= 15 and {'VASGX', 'VSMGX', 'VSCGX', 'VASIX'} <= set(funds), f'{len(funds)} Target Retirement and LifeStrategy funds in the data, all four LifeStrategy funds among them')
OPENS = dict(re.findall(r"'([A-Z0-9]{20})':'(\w+)'", (ROOT / 'index.html').read_text().split('var OPENS={')[1].split('};')[0]))
check(all(h['lei'] in OPENS for t in funds for h in raw(t)['holdings']), 'every child fund they hold is one we can open')
series = defaultdict(list)
for t in json.loads((ROOT / 'data/holdings/manifest.json').read_text())['funds']: series[norm(raw(t).get('series'))].append(t)
seen = {}
for t in funds:
    for h in raw(t)['holdings']: seen[h['lei']] = h['name']
for lei, name in seen.items():
    f = series.get(norm(name), []); to = OPENS.get(lei)
    good = len(f) == 1 and (to == f[0] if to != 'bonds' else raw(f[0])['status'] == 'no_company_stock')
    check(good, f'{name}: legal ID leads to {to}, the one fund of that name is {f}')
JS = """const {LT, read} = require('./pipeline/engine.js'); const out = {};
for (const t of %s) { const f = LT.fromPipeline(JSON.parse(read('data/holdings/'+t+'.json')), t), k = {};
  LT.kidsOf(f).forEach(x => k[x] = LT.fromPipeline(JSON.parse(read('data/holdings/'+x+'.json')), x));
  const o = LT.openFund(f, k), r = LT.lookThrough([{ticker:t, value:1e6}], {[t]:o}, {}), by = {};
  o.equities.forEach(e => { if (e.lei) by[e.lei] = (by[e.lei]||0) + e.pct; });
  const half = LT.openFund(f, {VTSAX: k.VTSAX});
  out[t] = {by, eq:o.equityPct, tot:o.totalPct, left:o.childPct, n:r.companies.length, five:r.top5, through:r.throughFunds, sum:r.companies.reduce((a,c)=>a+c.dollars,0)+r.throughFunds+r.nonEquity, half:half.childPct, none:LT.openFund(f, {}).holdsFunds}; }
const g = LT.growIndex(JSON.parse(read('data/reverse-index.json'))); out.ix = {};
for (const t of %s) { const w = (g.funds[t]||{w:[]}).w; let s = 0; for (let i = 1; i < w.length; i += 2) s += w[i]; out.ix[t] = [w.length/2, s]; }
const c = LT.fromPipeline(JSON.parse(read('data/holdings/VGSTX.json')), 'VGSTX'); out.closed = LT.kidsOf(c).length;
console.log(JSON.stringify(out));""" % (json.dumps(funds), json.dumps(funds))
got = json.loads(subprocess.run(['node', '-e', JS], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
kid = {t: raw(t) for t in {v for v in OPENS.values() if v != 'bonds'}}
for t in funds:
    want, eq = defaultdict(float), 0
    for h in raw(t)['holdings']:
        to = OPENS[h['lei']]
        if to == 'bonds': continue
        for x in kid[to]['holdings']:
            v = (x['pct_value'] or 0) * h['pct_value'] / 100; eq += v
            if x['lei']: want[x['lei']] += v
    # Rows whose name reads as a fund stay out of the companies on purpose. They must account for the whole difference.
    g = got[t]; off = max((abs(want[k] - g['by'][k]) for k in g['by']), default=9); missed = set(want) - set(g['by'])
    check(off < 1e-6 and set(g['by']) <= set(want) and len(missed) < 60 and abs(eq - g['eq'] - g['left']) < 1e-6, f"{t}: {len(g['by']):,} legal IDs match, {len(missed)} read as funds by name, company stock {eq:.2f}%, largest difference {off:.1e}")
    check(97 < g['tot'] < 103 and g['left'] < 0.2 and abs(g['sum'] - 1e6) < 1.1e4, f"{t}: adds up to {g['tot']:.2f}%, {g['left']:.3f}% still in other funds")
    check(g['half'] > 5 and g['none'], f'{t}: a child that did not load stays a gap')
    check(abs(got['ix'][t][1] - g['eq']) < 1.5 and got['ix'][t][0] > 3000, f"{t}: the fund index carries {got['ix'][t][0]:,.0f} companies, {got['ix'][t][1]:.2f}%")
check(got['closed'] == 0, 'STAR stays closed')
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def new(rows, tab, block=None):
        c = b.new_context(viewport={'width': 1300, 'height': 900}, reduced_motion='reduce'); pg = c.new_page(); pg.on('pageerror', lambda e: errs.append(str(e)))
        if block: c.route(block, lambda r: r.abort())
        pg.goto(URL.replace('index.html', 'compare/style.css')); pg.evaluate("r=>localStorage.setItem('look-through-holdings',r)", json.dumps({'picked':[],'pasted':'\n'.join(f'{k}, {v}' for k,v in rows.items())})); pg.goto(URL + tab); pg.wait_for_timeout(6000); return pg
    q = new({'VTTSX': 10000}, '#dashboard'); s = q.inner_text('#view-dash'); full = q.text_content('body')
    check('not unwrapped' not in s and f"{got['VTTSX']['n']:,}" in s and f"{got['VTTSX']['five']:.1f}%" in s, f"the dashboard shows {got['VTTSX']['n']:,} companies and {got['VTTSX']['five']:.1f}% in the top five")
    check('from its own filing of' in full and 'counted as bonds' in full, 'and says which filings the companies came from'); q.context.close()
    q = new({'VTTSX': 10000}, '#dashboard', '**/data/holdings/VTIAX.json'); s = q.inner_text('body')
    check('Vanguard Total International Stock Index Fund' in s and 'not unwrapped' in s, 'a child filing that fails to load is named above the numbers'); q.context.close()
    q = new({'VSMGX': 10000}, '#dashboard'); s = q.inner_text('#view-dash')
    check('not unwrapped' not in s and f"{got['VSMGX']['n']:,}" in s and f"{got['VSMGX']['five']:.1f}%" in s, f"LifeStrategy opens too: {got['VSMGX']['n']:,} companies, {got['VSMGX']['five']:.1f}% in the top five"); q.context.close()
    q = new({'VTTSX': 10000, 'VOO': 5000}, '#compare=VOO,VTTSX'); s = q.inner_text('#view-cmp')
    check('holds other funds' in s and 'which are not opened' not in s, 'Compare funds opens one'); q.context.close()
    q = new({'VTTSX': 10000}, '#changed'); s = q.inner_text('#view-chg'); check('did not all load' not in s and '%' in s and 'NaN' not in s, 'What changed reads both dates'); q.context.close()
    q = new({'VOO': 10000}, '#add=VFFVX'); s = q.inner_text('#view-add'); check('VFFVX' in s and 'Shared with you' in s and 'NaN%' not in s and '$NaN' not in s, 'Try a fund opens VFFVX'); q.context.close()
    check(not errs, f'no page errors {errs[:2]}'); b.close()
print('RESULT:', 'PASS' if not fails else f'FAIL ({fails})'); raise SystemExit(bool(fails))

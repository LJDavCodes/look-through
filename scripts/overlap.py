"""The Overlap page: every figure worked out again from the raw filings, then the page driven.
Run after any change to the page. Pass a folder to save screenshots."""
import functools, http.server, json, re, sys, threading
from collections import defaultdict
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
ok = True
def check(good, what):
    global ok; ok = ok and bool(good); print('  ok  ' if good else 'FAIL  ', what)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/'
MINE = {'VOO': 5700, 'QQQM': 7000, 'SOXX': 10000, 'NVDA': 1500}
FILE = {'VOO': 'VFIAX', 'QQQM': 'QQQM', 'SOXX': 'SOXX'}      # VOO is a share class of VFIAX's fund
dollars = lambda s: [int(x.replace(',', '')) for x in re.findall(r'\$([\d,]+)', s)]

def by_hand(money, lei_of):
    """{company key: {source: dollars}} for the companies in lei_of, straight from the files, by legal ID"""
    out = defaultdict(lambda: defaultdict(float))
    for t, v in money.items():
        if t not in FILE: out[t]['direct'] += v; continue
        for h in json.loads((ROOT / f'data/holdings/{FILE[t]}.json').read_text())['holdings']:
            for k, lei in lei_of.items():
                if h.get('lei') == lei: out[k][t] += v * h['pct_value'] / 100
    return out

raw = json.loads((ROOT / 'data/holdings/VFIAX.json').read_text())['holdings']
LEI = {k: next(h['lei'] for h in raw if h.get('ticker') == k) for k in ('NVDA', 'AAPL', 'AVGO', 'GOOGL')}
hand, total = by_hand(MINE, LEI), sum(MINE.values())

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def new(rows, w=1280):
        pg = b.new_context(viewport={'width': w, 'height': 900}).new_page(); pg.set_default_timeout(9000)
        pg.on('pageerror', lambda e: errs.append(str(e))); pg.goto(BASE)
        pg.evaluate("t=>localStorage.setItem('look-through-holdings', JSON.stringify({picked:[],pasted:t}))", '\n'.join(f'{t}, {v}' for t, v in rows.items()))
        pg.goto(BASE + '#overlap'); pg.reload(); pg.wait_for_selector('#view-over h1'); pg.wait_for_selector('#ov-t'); pg.wait_for_timeout(700); return pg
    pg = new(MINE)
    if SHOTS: pg.screenshot(path=f'{SHOTS}/v-desk.png', full_page=True)
    res = pg.evaluate("(()=>{var r=__LT__.result();return {total:r.total, co:r.companies.map(c=>[c.ticker,c.dollars,c.via,c.sector||'Unclassified']), sec:r.sectors.map(s=>[s.sector,s.pct])}})()")
    # one company, every source
    for k in ('NVDA', 'AAPL', 'AVGO'):
        pg.click(f'#ov-pick [data-src="{k}"]'); t = pg.inner_text('#ov-src'); h = hand[k]
        want = sorted((round(v) for v in h.values()), reverse=True); got = dollars(t)
        check(got[0] == round(sum(h.values())) and got[1:] == want, f'{k}: {got[1:]} of ${got[0]:,}, as worked out by hand')
        check(f'{sum(h.values()) / total * 100:.2f}% of your portfolio' in t and pg.get_attribute(f'#ov-pick [data-src="{k}"]', 'aria-pressed') == 'true', f'{k}: share of the portfolio')
    pg.click('#ov-pick [data-src="NVDA"]')
    d = round(1500 / sum(hand['NVDA'].values()) * 100)
    check(f'{d}% held directly, {100 - d}% through funds' in pg.inner_text('#ov-src'), f'direct against indirect: {d}% and {100 - d}%')
    # ranking
    rank = pg.locator('#view-over .panel', has=pg.locator('h2', has_text='Where your funds overlap'))
    rows = rank.locator('.bars li:not([hidden])'); vals = [dollars(x)[0] for x in rows.all_inner_texts()]
    want = sorted((c[1] for c in res['co'] if len(c[2]) > 1), reverse=True)[:10]
    check(vals == [round(x) for x in want], 'ranked by dollars, only companies with two or more sources')
    check('3 funds + direct' in rows.first.inner_text(), 'the count names funds and direct stock')
    rank.locator('[data-src="AAPL"]').click(); check('Apple' in pg.inner_text('#ov-src'), 'a count opens that company at the top')
    # what each holding adds
    adds = pg.locator('#view-over .panel', has=pg.locator('h2', has_text='What each holding adds'))
    tech = defaultdict(float)
    for c in res['co']:
        if c[3] == 'Information Technology':
            for s, v in c[2].items(): tech[s] += v / total * 100
    line = next(x for x in adds.locator('.bars li').all_inner_texts() if x.startswith('Information Technology'))
    parts = [float(x) for x in re.findall(r'(?:SOXX|QQQM|VOO|direct) ([\d.]+)', line)]
    check(parts == [round(x, 1) for x in sorted(tech.values(), reverse=True)] and abs(sum(tech.values()) - dict(res['sec'])['Information Technology']) < 1e-6, f'Info Tech splits by holding and adds up: {dict((k, round(v, 1)) for k, v in tech.items())}')
    ten = sum(c[1] for c in res['co'][:10]) / total * 100
    check(f'{ten:.1f}%' in adds.locator('.bars li').first.inner_text(), 'ten largest companies')
    # held more than once
    rep = pg.locator('#view-over .panel', has=pg.locator('h2', has_text='Held more than once')).inner_text()
    good = []
    for t in FILE:
        al = sum(c[2].get(t, 0) for c in res['co']); two = sum(c[2].get(t, 0) for c in res['co'] if len(c[2]) > 1)
        good.append(f'{two / al * 100:.1f}%' in rep); print('       ', t, f'{two / al * 100:.1f}%')
    check(all(good), 'share of each fund held another way')
    check(pg.input_value('#ov-t') == 'SOXX', 'the largest fund is offered first')
    # change a holding: compare with a fresh portfolio holding the new amount
    def figures(money):
        q = new(money); r = q.evaluate("(()=>{var r=__LT__.result(),o={};r.companies.forEach(c=>o[c.ticker]=c.pct);return {t:r.total,n:r.companies.length,c:o}})()"); q.context.close(); return r
    saved = pg.evaluate('JSON.stringify(localStorage)')
    pg.select_option('#ov-t', 'SOXX'); pg.fill('#ov-amt', '5,000'); t = pg.inner_text('#ov-out'); f = figures({**MINE, 'SOXX': 5000})
    check(f"${f['t']:,}" in t and f"\n{f['n']:,}\n" in t and f"{f['c']['NVDA']:.2f}%" in t, 'half of SOXX equals a real portfolio with that amount')
    if SHOTS: pg.locator('#view-over .panel', has=pg.locator('#ov-t')).screenshot(path=f'{SHOTS}/v-change.png')
    pg.click('[data-times="0"]'); t = pg.inner_text('#ov-out'); f = figures({k: v for k, v in MINE.items() if k != 'SOXX'})
    check(f"${f['t']:,}" in t and f"\n{f['n']:,}\n" in t and f"{f['c']['NVDA']:.2f}%" in t, 'removing SOXX equals a portfolio without SOXX')
    for bad in ('abc', '-5', ''):
        pg.fill('#ov-amt', bad); check('Enter a dollar amount' in pg.inner_text('#ov-out') and '$' not in pg.inner_text('#ov-out').replace('$CASH', ''), f'"{bad}" gives no figures')
    pg.click('[data-times="1"]'); check(pg.input_value('#ov-amt') == '10,000' and 'press a button' in pg.inner_text('#ov-out'), 'as it is')
    check(pg.evaluate('JSON.stringify(localStorage)') == saved, 'nothing is saved')
    check(not re.search(r'\b(buy|sell|reduce|trim|too much|overweight|should|score|risky)\b', pg.inner_text('#view-over'), re.I), 'no trading language')
    check(pg.locator('#view-over h2', has_text='Everything you own').is_visible() and not pg.locator('#view-over th', has_text='Weight').first.is_visible(), 'the full list is folded')
    # other portfolios
    for rows, say in (({'VOO': 1000}, 'one fund'), ({'AAPL': 500, 'MSFT': 500}, 'stocks only'), ({'BND': 1000, 'VOO': 1000}, 'a bond fund'),
                      ({'VOO': 1000, 'VTSAX': 900, 'QQQ': 800, 'IWR': 700, 'SMH': 600, 'VTIAX': 500, 'XLK': 400, 'AAPL': 50}, 'seven funds'), ({'VGSTX': 5000, 'VOO': 1000}, 'a fund of funds'), ({'VTTSX': 5000, 'VOO': 1000}, 'a target-date fund')):
        q = new(rows); t = q.inner_text('#view-over')
        check('NaN' not in t and 'undefined' not in t and 'Infinity' not in t and '$CASH' not in t, f'{say}: no broken figures')
        if say == 'seven funds': check('Smaller funds' in t, 'funds past the fifth share one named colour')
        if say == 'a fund of funds': print('       ', [x for x in t.split('\n') if 'was not read' in x or 'not unwrapped' in x])
        if say in ('one fund', 'stocks only'): check('No company reaches you in two ways' in t, f'{say}: says so')
        q.context.close()
    ph = new(MINE, 375)
    check(ph.evaluate('document.documentElement.scrollWidth') <= 375, 'no sideways scroll on a phone')
    if SHOTS: ph.click('[data-times="0"]'); ph.wait_for_timeout(200); ph.screenshot(path=f'{SHOTS}/v-phone.png', full_page=True)
    b.close()
print('page errors:', errs); print('RESULT:', 'PASS' if ok and not errs else 'FAIL'); sys.exit(0 if ok and not errs else 1)

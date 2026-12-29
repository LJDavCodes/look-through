"""Gains and losses: every figure worked out again from data/prices.json and the filings.

Usage: python3 scripts/gains.py [screenshot folder]"""
import functools, http.server, json, pathlib, re, sys, threading
from playwright.sync_api import sync_playwright
from folds import unfold

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'pipeline'))
from build_prices import split  # noqa: E402
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/index.html'
P = json.loads((ROOT / 'data/prices.json').read_text()); D, T = P['days'], P['t']; L = len(D) - 1
R = json.loads((ROOT / 'data/reverse-index.json').read_text()); CO = R['co']; SEC = {c[0]: c[2] for c in CO}
fails = 0
def check(ok, say):
    global fails; fails += not ok; print('  ok  ' if ok else '  FAIL', say)
def fund(t):
    f = R['funds'].get(t) or next(f for f in R['funds'].values() if t in f['a'])
    return {CO[i][0]: w for i, w in zip(f['w'][::2], f['w'][1::2])}
def price(k, i):
    p = T[k][2] if k in T else []; j = i - (len(D) - len(p)); return p[j] if j >= 0 and p else None
def move(held, a, b):
    start = end = 0
    for k, w in held.items():
        if price(k, a) is not None: start += w * price(k, a) / price(k, L); end += w * price(k, b) / price(k, L)
    return (end / start - 1) * 100
def said(v): return ('+' if v > 0 else '') + f'{v:.1f}%'
def close(text, v): return abs(float(re.search(r'[-+]?[\d.]+(?=%)', text).group()) - v) < 0.0501

print('splits')
for jump, mv, us, want, why in ((2.0, .49, True, 2, 'a 2 for 1'), (9.96, .205, True, 10, 'KLA: 10 for 1 while the price doubled'), (1.5, .67, False, 1.5, 'a 3 for 2 abroad'),
                                (1.5, .677, True, None, 'QXO: more shares and a real fall is left out'), (1.493, 1.106, False, 1, 'AIB: more shares, price up, is no split'),
                                (.1, 9.6, True, .1, 'a 1 for 10'), (.499, .991, True, None, 'Honeywell: halved shares in a spin-off is left out'), (1.0, .5, True, 1, 'a plain fall by half stays a fall'), (1.0, .0002, True, None, 'Hologic: what is left after a buyout is left out')):
    got = split(jump, mv, us); check(got == want or bool(got and want and abs(got - want) < 1e-9), f'{why} ({got})')
print('coverage')
for t, least in (('VFIAX', 95), ('IJH', 95), ('IJR', 93), ('VTSAX', 95)):
    h = fund(t); got = sum(w for k, w in h.items() if price(k, 0) is not None) / sum(h.values()) * 100
    check(got > least, f'{t}: {got:.1f}% of its weight has a price on every date')
HOLD = {'VOO': 30000, 'QQQ': 8000, 'BND': 5000, 'AAPL': 2000}
LIST = json.dumps({'picked': [{'t': t, 'n': t, 'k': 'stock' if t == 'AAPL' else 'fund', 'v': str(v)} for t, v in HOLD.items()], 'pasted': ''})
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={'width': 1280, 'height': 900}); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    pg.goto(BASE + '#gains'); pg.wait_for_selector('.gn-heat')
    print('without a portfolio')
    check(not pg.locator('#gn-mine').count() and pg.is_visible('#gn-movers'), 'the market shows, and nothing about a portfolio')
    bars = lambda n: {r.split('\n')[0]: r.split('\n')[-1] for r in pg.locator('#gn-out .dv').nth(n).locator('li').all_inner_texts()}
    US = {}
    for k, x in T.items():
        if x[0] == 'us' and SEC.get(k): US.setdefault(SEC[k], {})[k] = x[1]
    for name, a, b2 in (('3', L - 1, L), ('4', L - 4, L), ('sel', 1, 3)):
        if name == 'sel': pg.select_option('#gn-from', '1'); pg.select_option('#gn-to', '3')
        else: pg.click(f'[data-span="{int(name) - 2 if name == "3" else name}"]')
        got, sec = bars(0), bars(1)
        want = {'US large': 'VFIAX', 'US mid': 'IJH', 'US small': 'IJR', 'Whole US market': 'VTSAX', 'US growth': 'VUG', 'US value': 'VTV', 'US dividend': 'SCHD', 'Nasdaq 100': 'QQQ'}
        bad = [f'{n} {got.get(n)} not {move(fund(t), a, b2):.2f}' for n, t in want.items() if n not in got or not close(got[n], move(fund(t), a, b2))]
        bad += [f'{n} {got.get(n)}' for n, r in (('Developed', 'dev'), ('Emerging', 'em')) if not close(got[n], move({k: x[1] for k, x in T.items() if x[0] == r}, a, b2))]
        check(not bad and len(got) == 10, f'size, region and style, {D[a]} to {D[b2]} {bad}')
        bad = [n for n, v in sec.items() if not close(v, move(US[n], a, b2))]; check(len(sec) == 11 and not bad, f'all 11 sectors {bad}')
        rows = [re.split(r'[\t\n]+', r) for r in pg.locator('.gn-heat tbody tr').all_inner_texts()]; bad = []
        for r in rows:
            for t, v in zip(('VFIAX', 'IJH', 'IJR'), r[1:]):
                h = {k: w for k, w in fund(t).items() if SEC[k] == r[0]}
                if v == 'Too few': bad += [r[0]] if len(h) >= 5 else []
                elif not close(v, move(h, a, b2)): bad.append(f'{r[0]} {t} {v}')
        check(len(rows) == 11 and not bad, f'sector by size, {len(rows) * 3} cells {bad}')
    print('movers')
    pg.click('[data-span="4"]'); a = L - 4
    for key, label, t in (('large', 'S&P 500', 'VFIAX'), ('small', 'S&P 600', 'IJR'), ('em', 'emerging', None)):
        pg.click(f'[data-set={key}]')
        ks = list(fund(t)) if t else sorted((k for k in T if T[k][0] == 'em'), key=lambda k: -T[k][1])[:500]
        ch = sorted(((price(k, L) / price(k, a) - 1) * 100 for k in ks if price(k, a) is not None), reverse=True)
        up = pg.locator('#gn-list .mv').nth(0).locator('b').all_inner_texts(); dn = pg.locator('#gn-list .mv').nth(1).locator('b').all_inner_texts()
        check([said(v) for v in ch[:10]] == up and [said(v) for v in ch[::-1][:10]] == dn, f'{label}: ten best {up[0]} and ten worst {dn[0]}')
        s = pg.inner_text('#gn-list .note'); check(f'{sum(v >= .05 for v in ch):,} rose, {sum(v <= -.05 for v in ch):,} fell' in s, s[:70])
    pg.click('[data-set=large]'); pg.select_option('#gn-sec', 'Energy'); n = pg.locator('#gn-list .mv a').evaluate_all("l=>l.map(a=>decodeURIComponent(a.hash.split('=')[1]))")
    check(n and all(SEC[k] == 'Energy' for k in n), f'the sector filter holds ({len(n)} companies)'); pg.select_option('#gn-sec', '')
    pg.click('[data-gnmore]'); check(pg.locator('#gn-list .mv').nth(0).locator('li').count() == 30, 'Show more')
    print('your portfolio')
    pg.evaluate('v=>localStorage.setItem("look-through-holdings",v)', LIST); pg.reload(); pg.wait_for_selector('#gn-mine')
    pg.wait_for_timeout(1500)
    pg.click('[data-span="4"]'); own = {}
    for t, v in HOLD.items():
        if t == 'AAPL': own[t] = own.get(t, 0) + v
        elif t != 'BND':
            h = fund({'VOO': 'VFIAX'}.get(t, t))
            for k, w in h.items(): own[k] = own.get(k, 0) + v * w / 100
    g = {k: v - v * price(k, a) / price(k, L) for k, v in own.items() if price(k, a) is not None}
    cash = lambda s: float(re.sub(r'[^\d.-]', '', re.search(r'[-+]?\$[\d,]+', s).group().replace('$', '')))
    dd = pg.locator('#gn-mine dd').all_inner_texts()
    want = [sum(g.values()), sum(v for v in g.values() if v > 0), sum(v for v in g.values() if v < 0)]
    check(all(abs(cash(x) - w) <= 2 for x, w in zip(dd, want)), f'change {dd[0].split()[0]}, made {dd[1]}, lost {dd[2]} (worked out {[round(w) for w in want]})')
    for i, sign in ((0, -1), (1, 1)):
        top = sorted(g.items(), key=lambda x: sign * x[1])[0]; el = pg.locator('#gn-out .mv').nth(i).locator('li').first
        check(top[0] in el.locator('a').get_attribute('href').replace('%20', ' ').replace('%2B', '+') and abs(cash(el.locator('b').inner_text()) - top[1]) <= 1, f'first in the list: {top[0]} {top[1]:+,.0f}')
    for i, what in ((2, 'sectors'), (3, 'holdings')):
        s = sum(cash(x) for x in pg.locator('#gn-out .dv').nth(i).locator('b').all_inner_texts()); check(abs(s - want[0]) < 9, f'your {what} add up to the change')
    note = pg.inner_text('#gn-mine .note'); check('of $45,000' in note and abs(cash(note) - sum(own[k] for k in g)) <= 2, f'the page says how much it covers: {note[52:88]} (worked out {sum(own[k] for k in g):,.0f})')
    pg.click('[data-set=mine]'); check(pg.locator('#gn-list .mv li').count() == 20, 'your own companies as a list')
    if SHOTS: pg.screenshot(path=SHOTS + '/gains.png', full_page=True)
    pg.goto(BASE + '#dashboard'); unfold(pg); pg.wait_for_selector('#gn-mini section'); q = sum(v - v * price(k, L - 1) / price(k, L) for k, v in own.items() if price(k, L - 1) is not None)
    check(abs(cash(re.search(r'now: (\S+)', pg.inner_text('#gn-mini')).group(1)) - q) <= 2, 'the dashboard shows the newest quarter')
    pg.click('#gn-mini .ghost-link'); pg.wait_for_timeout(300); check(pg.is_visible('#view-gain h1'), 'and leads to the page')
    m = b.new_context(viewport={'width': 390, 'height': 800}, is_mobile=True, has_touch=True).new_page(); m.on('pageerror', lambda e: errs.append(str(e)))
    m.goto(BASE + '#gains'); m.wait_for_selector('.gn-heat'); check(m.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'no sideways scroll on a phone')
    x = b.new_page(); x.route('**/data/prices.json', lambda r: r.abort()); x.goto(BASE + '#gains'); x.wait_for_selector('#gn-out .flag'); check('did not load' in x.inner_text('#gn-out') and '%' not in x.inner_text('#gn-out'), 'a failed file says so and shows no figure')
    check(not errs, f'no page errors {errs[:3]}'); b.close()
print('RESULT:', 'PASS' if not fails else f'FAIL ({fails})'); sys.exit(bool(fails))

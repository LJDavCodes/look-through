"""Dividends, worked out again from data/dividends.json and the raw filings, on every page that shows them.

Usage: python3 scripts/dividends.py [screenshot folder]"""
import functools, http.server, json, pathlib, re, sys, threading
from playwright.sync_api import sync_playwright
from folds import unfold

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'pipeline'))
from build_sectors import name_key  # noqa: E402
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/index.html'
DIV = json.loads((ROOT / 'data/dividends.json').read_text()); T = DIV['t']; G = DIV['guard']
FIN = json.loads((ROOT / 'data/fundamentals.json').read_text())
fails = 0
def check(ok, say):
    global fails; fails += not ok; print('  ok  ' if ok else '  FAIL', say)
BY = {}     # the site fills a missing ticker from the legal ID, so this does too
for f in (ROOT / 'data/holdings').glob('*.json'):
    for h in json.loads(f.read_text()).get('holdings') or []:
        if h['lei'] and h['ticker'] and h['ticker'].isalpha(): BY.setdefault(h['lei'], {}).setdefault(h['ticker'], 0); BY[h['lei']][h['ticker']] += 1
BY = {k: max(v, key=v.get) for k, v in BY.items()}
def ask(t, name):
    t = re.sub(r'[^A-Z0-9]', '', (t or '').upper())
    if t not in T: return None
    if t in G:
        a, b = name_key(name), G[t]; n = min(len(a), len(b), 5)
        if not n or a[:n] != b[:n]: return None
    return T[t]
def work(parts):   # [(fund or None, ticker, dollars)] -> (sum, known, all, payers)
    s = k = a = 0; pay = {}
    for f, t, usd in parts:
        rows = json.loads((ROOT / f'data/holdings/{f}.json').read_text())['holdings'] if f else [{'ticker': t, 'name': '', 'pct_value': 100}]
        for h in rows:
            w = (h['pct_value'] or 0) / 100 * usd
            if w <= 0: continue
            a += w; tk = h['ticker'] or BY.get(h.get('lei')) or ''; x = ask(tk, h['name'] or '')
            y = 0 if x == 0 else x.get('y') if x else None
            if y is None: continue
            k += w; s += w * y / 100
            if y: pay[tk] = pay.get(tk, 0) + w * y / 100
    return s, k, a, pay
money = lambda t: float(re.search(r'\$([\d,]+)', t)[1].replace(',', ''))

print('the file')
for t, want in (('KO', 2.04), ('AAPL', 1.02), ('MSFT', 3.64)): check(T[t]['d'][0] == want, f'{t} paid ${want} a share')
check(all('y' not in v or 0 < v['y'] <= 20 for v in T.values() if v), 'no yield over 20% or at zero')
check('SOLS' not in T, 'money sent to a parent before a spin-off is not a dividend'); check(all(T.get(t) == 0 for t in ('AMZN', 'BRKB', 'TSLA')), 'three companies known to pay nothing')
v = T.get('V'); check(not v or v['d'][0] > 2, 'Visa never shows one quarter as a year')
check(all(k in FIN['t'] for k in T), 'every company has a 10-K on file')

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def new(**k):
        pg = b.new_context(**k).new_page(); pg.on('pageerror', lambda e: errs.append(str(e))); pg.goto(BASE); return pg
    def hold(pg, text): pg.evaluate("t=>localStorage.setItem('look-through-holdings', JSON.stringify({picked:[],pasted:t}))", text)
    pg = new(viewport={'width': 1280, 'height': 900})
    print('dashboard')
    hold(pg, 'VOO, 60000\nVXUS, 30000\nKO, 10000'); pg.goto(BASE + '#dashboard'); pg.reload(); unfold(pg, '#dv'); pg.wait_for_selector('#dv .bars', timeout=20000); t = pg.inner_text('#dv')
    s, k, a, pay = work([('VFIAX', '', 60000), ('VTIAX', '', 30000), (None, 'KO', 10000)])
    check(abs(money(t.split('a year')[1]) - s) <= max(3, s * .006) and 'At least' in t, f'a year: page ${money(t.split("a year")[1]):,.0f}, by hand ${s:,.0f}')
    check(f'{k / a * 100:.0f}% of your company stock has data' in t, f'{k / a * 100:.0f}% of company stock has data')
    check('Not counted' in t and abs(money(t) - (a - k)) < a * .004, f'the uncounted ${a - k:,.0f} comes first')
    top = max(pay, key=pay.get); check(top == 'KO' and 'Coca-Cola' in pg.locator('#dv .bars li').first.inner_text(), 'the largest payer leads')
    if SHOTS: pg.locator('#dv').screenshot(path=SHOTS + '/dv-dash.png')
    hold(pg, 'KO, 10000'); pg.reload(); unfold(pg, '#dv'); pg.wait_for_selector('#dv .stats'); t = pg.inner_text('#dv'); check('About $237' in t and 'Not counted' not in t, 'a fully known portfolio says about, not at least')
    hold(pg, 'AMZN, 10000'); pg.reload(); unfold(pg, '#dv'); pg.wait_for_selector('#dv .stats'); t = pg.inner_text('#dv'); check('About $0' in t and '1 pay none' in t, 'a company that pays nothing counts as zero')
    hold(pg, 'V, 10000'); pg.reload(); pg.wait_for_selector('#dv h2'); pg.wait_for_timeout(1500); unfold(pg, '#dv'); t = pg.inner_text('#dv'); check('No company here has a confirmed' in t and 'a year' not in t.split('How is')[0], 'an unconfirmed company shows no figure')
    print('company')
    hold(pg, 'VOO, 60000\nKO, 10000')
    pg.reload(); unfold(pg, '#dv'); pg.wait_for_selector('#dv .bars')
    for tick, want in (('KO', ['$2.04', '2.37%', 'Your share a year']), ('AMZN', ['shows no dividend for the year']), ('HD', ['worked out from the total paid']), ('APH', ['no price that is safe'])):
        pg.goto(BASE + '#finder=' + tick); pg.wait_for_selector('#co-fin h3:has-text("Dividends")', timeout=15000); pg.wait_for_timeout(300); t = pg.inner_text('#co-fin'); check(all(w in t for w in want), f'{tick}: {", ".join(want)}')
        if SHOTS and tick == 'KO': pg.locator('#co-fin').screenshot(path=SHOTS + '/dv-co.png')
    print('explore')
    pg.goto(BASE + '#stocks'); pg.wait_for_selector('.picks'); n0 = pg.inner_text('#pk-note'); pg.click('[data-f="pays"]'); pg.wait_for_timeout(500); n1 = pg.inner_text('#pk-note'); num = lambda x: int(re.search(r'[\d,]+', x)[0].replace(',', ''))
    check(0 < num(n1) < num(n0), f'pays a dividend: {num(n1)} of {num(n0)}')
    pg.evaluate("()=>{const s=document.getElementById('ex-sort'); s.value='dy'; s.dispatchEvent(new Event('change'))}"); pg.wait_for_timeout(500)
    ys = [float(m) for m in re.findall(r'([\d.]+)%\s*dividend', pg.inner_text('#pk-list'))]; check(len(ys) > 10 and ys == sorted(ys, reverse=True), f'sorted by yield, from {ys[0] if ys else None}%')
    print('fund, compare, report')
    pg.goto(BASE + '#add=SCHD'); pg.wait_for_selector('#fd-out .stats'); pg.wait_for_timeout(800); t = pg.inner_text('#fd-out .stats'); s, k, a, _ = work([('SCHD', '', 100)]); got = float(re.search(r'([\d.]+)%\s*before', t)[1]); check(abs(got - s / k * 100) < .04, f'SCHD companies yield {got}%, by hand {s / k * 100:.2f}%')
    pg.goto(BASE + '#compare=VOO,VXUS'); pg.wait_for_selector('.cm-facts'); t = pg.inner_text('.cm-facts tr:has-text("Dividend yield")'); s, k, a, _ = work([('VFIAX', '', 100)])
    check(f'{s / k * 100:.2f}%' in t and 'Not enough data' in t, f'VOO {s / k * 100:.2f}%, VXUS says not enough data'); check('Dividend yield' in pg.inner_text('#cm-blend'), 'both held together')
    pg.goto(BASE + '#report'); pg.wait_for_selector('.rep'); pg.wait_for_timeout(800); check('Dividends a year from your companies' in pg.inner_text('.rep'), 'the monthly report has a line')
    print('phone')
    q = new(viewport={'width': 390, 'height': 800}, is_mobile=True, has_touch=True); hold(q, 'VOO, 60000\nVXUS, 30000\nKO, 10000'); q.goto(BASE + '#dashboard'); q.reload(); unfold(q, '#dv'); q.wait_for_selector('#dv .bars', timeout=20000)
    if SHOTS: q.locator('#dv').screenshot(path=SHOTS + '/dv-phone.png')
    wide = lambda: q.evaluate('document.documentElement.scrollWidth-innerWidth'); a = wide(); q.goto(BASE + '#finder=KO'); q.wait_for_selector('#co-fin h3:has-text("Dividends")'); check(a <= 0 and wide() <= 0, 'no sideways scroll')
    check(not errs, f'no page errors {errs[:2]}'); b.close()
print('RESULT:', 'FAIL' if fails else 'PASS'); sys.exit(bool(fails))

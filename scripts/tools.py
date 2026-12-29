"""Risk after adding money, the stress test, the monthly report and stock discovery.
Every figure is worked out again here from the raw filings, returns.json and reverse-index.json."""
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
NV = '549300S4KLFTLO7GSQ80'                                   # NVIDIA's legal ID
def nv(kind, f): return sum(h['pct_value'] or 0 for h in json.loads((ROOT / f'data/{kind}/{f}.json').read_text())['holdings'] if h.get('lei') == NV)
FILE = {'VOO': 'VFIAX', 'QQQM': 'QQQM'}



HEAD = {f: nv('holdings', FILE[f]) for f in FILE}
ROWS = 'VOO, 10000\nQQQM, 5000\nNVDA, 1000\nBND, 4000'
usd = lambda v: f'${abs(v):,.0f}'
near = lambda t, v, tol=1.01: any(abs(float(x.replace(',', '')) - abs(v)) <= tol for x in re.findall(r'\$([\d,]+(?:\.\d+)?)', t))
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def context(w=1280): return b.new_context(viewport={'width': w, 'height': 900})
    def tab(cx, day, rows=None, page='#dashboard'):
        pg = cx.new_page(); pg.set_default_timeout(9000); pg.on('pageerror', lambda e: errs.append(str(e))); pg.clock.set_fixed_time(day + 'T12:00:00')
        if rows is not None:
            pg.goto(BASE + 'compare/style.css'); pg.evaluate("t=>localStorage.setItem('look-through-holdings', JSON.stringify({picked:[],pasted:t}))", rows)
        pg.goto(BASE + page); pg.wait_for_timeout(1800); return pg
    have = (10000 * HEAD['VOO'] + 5000 * HEAD['QQQM']) / 100 + 1000; total = 20000
    cx = context(); pg = tab(cx, '2026-10-05', ROWS, '#finder=NVDA'); pg.wait_for_selector('#co-fall li')
    print('risk after adding')
    t = pg.locator('#co-fall li').all_inner_texts(); L = have * .25; M = (have + 1000) * .25
    check(near(t[1], L) and near(t[1], M) and f'{L / total * 100:.2f}%' in t[1] and f'{M / (total + 1000) * 100:.2f}%' in t[1], f'falls 25%: {usd(L)} now, {usd(M)} after adding $1,000')
    pg.fill('#co-amt', '5,000'); t = pg.locator('#co-fall li').all_inner_texts(); check(near(t[2], (have + 5000) / 2), 'typing another amount'); pg.click('[data-coamt="0"]')
    t = pg.locator('#co-fall li').all_inner_texts(); check('\u2192' not in t[0] and near(t[0], have / 10), 'nothing added shows today alone'); pg.click('[data-coamt="1000"]')
    if SHOTS: pg.locator('#co-out .spot').screenshot(path=SHOTS + '/risk.png')
    pg.goto(BASE + '#stocks'); pg.wait_for_selector('#pk-list li'); pg.fill('#pk-q', 'WMT'); pg.press('#pk-q', 'Enter'); pg.wait_for_selector('#pk-fall li')
    print('discovery')
    r = json.loads((ROOT / 'data/reverse-index.json').read_text()); ix = next(i for i, c in enumerate(r['co']) if c[0] == 'WMT')
    # a target-date fund is stored as the funds inside it; a weight that rounds to nothing is left out, as on the page
    def held(f):
        if 'w' in f: return set(f['w'][::2])
        m = {}
        for k, p in f['k']:
            w = r['funds'][k]['w']
            for i, v in zip(w[::2], w[1::2]): m[i] = m.get(i, 0) + v * p / 100
        return {i for i, v in m.items() if int(v * 1000 + 0.5) > 0}
    S = [held(f) for f in r['funds'].values()]
    names = pg.locator('#pk-peers button').evaluate_all('e=>e.map(x=>x.dataset.peer)'); figs = pg.locator('#pk-peers b').all_inner_texts()
    want = [(sum(ix in s and j in s for s in S), sum(ix in s or j in s for s in S)) for j in (next(i for i, c in enumerate(r['co']) if c[0] == n) for n in names)]
    check(len(names) == 6 and figs == [f'{x} of {y} funds' for x, y in want] and [x / y for x, y in want] == sorted((x / y for x, y in want), reverse=True), f'held by the same funds: {names}')
    st = [(sum(ix in s and j in s for s in S), sum(j in s for s in S), j) for j, c in enumerate(r['co']) if re.fullmatch(r'[A-Z]{1,5}( \+ [A-Z]{1,5})?', c[0]) and j != ix]; n0 = sum(ix in s for s in S)
    check(abs(max(x / (n0 + n - x) for x, n, j in st if n >= 5) - want[0][0] / want[0][1]) < 1e-9, 'and the closest one is first')
    before = pg.inner_text('#pk-note'); pg.click('[data-f="debt"]'); pg.click('[data-f="fcf"]'); after = pg.inner_text('#pk-note'); cnt = lambda s: int(re.match(r'[\d,]+', s)[0].replace(',', ''))
    check(0 < cnt(after) < cnt(before), f'two new filters narrow the list: {cnt(before)} to {cnt(after)}')
    F = json.loads((ROOT / 'data/fundamentals.json').read_text()); bad = 0
    for k in pg.locator('#pk-list [data-k]').evaluate_all('e=>e.map(x=>x.dataset.k)'):
        c = F['c'][F['t'][k.split(' + ')[0]]] if isinstance(F['c'], list) else F['c'][str(F['t'][k.split(' + ')[0]])]
        bad += not (c['liab'] / c['assets'] < .4 and c['ocf'][0] > c['capex'][0])
    check(bad == 0, 'every stock shown passes both, from the 10-K figures')
    for v in ('size', 'roe'):
        pg.select_option('#ex-sort', v); pg.wait_for_timeout(150); check(pg.locator('#pk-list li').count() > 5 and 'NaN' not in pg.inner_text('#pk-list'), f'sort by {v}')
    if SHOTS: pg.locator('#pk-detail').screenshot(path=SHOTS + '/peers.png')

    print('stress test')
    pg.click('#nav-str'); pg.wait_for_selector('#str-out .stats')
    out = lambda: pg.inner_text('#str-out')
    pg.click('[data-all="50"]'); stat = pg.locator('#str-out .stat').all_inner_texts(); moves = float(re.search(r'\$([\d,]+)', stat[3])[1].replace(',', '')); check(near(stat[0], moves / 2, 1.5) and '-' in stat[0], 'all stock 50%: half of the stock money')
    check(moves < 16001 and moves > 15000, f'bonds do not move: {usd(moves)} of $20,000')
    pg.select_option('#str-k0', 'co:' + pg.evaluate("[...document.querySelectorAll('#str-k0 option')].filter(o=>/^NVIDIA/.test(o.textContent))[0].value.slice(3)")); pg.fill('#str-v0', '40')
    stat = pg.locator('#str-out .stat').all_inner_texts(); check(near(stat[0], have * .4), f'one company alone: NVIDIA 40% costs {usd(have * .4)}')
    rows = {x.split('\n')[0]: x for x in pg.locator('#str-out .grid section').nth(1).locator('li').all_inner_texts()}
    check(near(rows['VOO'], 10000 * HEAD['VOO'] / 100 * .4) and near(rows['Stock you hold directly'], 400), 'split by holding')
    pg.click('[data-more-str]'); pg.select_option('#str-k1', 'sec:Information Technology'); pg.fill('#str-v1', '10'); s2 = pg.locator('#str-out .stat').first.inner_text()
    pg.click('[data-more-str]'); pg.select_option('#str-k2', 'all'); pg.fill('#str-v2', '0'); check(pg.locator('#str-out .stat').first.inner_text() == s2, 'a line of 0% changes nothing')
    pg.fill('#str-v2', '10'); s3 = pg.locator('#str-out .stat').first.inner_text(); check(near(s3, have * .4 + (moves - have) * .1, 2), 'own line, then sector, then all: no company counted twice')
    pg.fill('#str-v2', '101'); check('0 to 100' in out() and '$' not in out(), 'a fall over 100% is refused')
    pg.fill('#str-v2', '5'); pg.select_option('#str-k2', 'sec:Information Technology'); check('same thing' in out(), 'two lines for one sector are refused')
    pg.click('[data-mode="year"]'); pg.wait_for_selector('#str-y'); pg.wait_for_selector('#str-out .stats'); R = json.loads((ROOT / 'data/returns.json').read_text()); i = R['years'].index(2022)
    H = json.loads(pg.evaluate("localStorage.getItem('underlay-history')"))['p'][''][0]['s']; one = {f['b']: f['r'][i] for f in reversed(R['funds'].values())}; spx = R['funds']['VOO']['r'][i]
    exp = sum(w * (one[s] if s in one else spx) / 100 for s, w in H); got = float(re.search(r'-([\d.]+)%', pg.locator('#str-out .stat').nth(1).inner_text())[1])
    check(abs(got + exp) < .02, f'and the total agrees: {exp:.2f}% of the portfolio')
    t = out(); check(f"{R['funds']['XLK']['r'][i]:.2f}%" in t and f"+{R['funds']['XLE']['r'][i]:.2f}%" in t and 'S&P 500 fund' in t, 'a real year names each fund and its return')
    if SHOTS: pg.screenshot(path=SHOTS + '/stressyear.png', full_page=True)
    pg.click('[data-mode="own"]'); 
    if SHOTS: pg.fill('#str-v2', '20'); pg.select_option('#str-k2', 'all'); pg.screenshot(path=SHOTS + '/stress.png', full_page=True)
    pg.close()

    print('monthly report')
    pg = tab(cx, '2026-10-05', None, '#report'); t = pg.inner_text('#rep-out'); check('October 2026' in t and 'first entry' in t and 'moved' not in t, 'first month: no changes claimed'); pg.close()
    pg = tab(cx, '2026-11-12', 'VOO, 10000\nQQQM, 9000\nBND, 4000', '#report'); t = pg.inner_text('#rep-out')
    A, B = have / 20000 * 100, (10000 * HEAD['VOO'] + 9000 * HEAD['QQQM']) / 23000
    check('You changed 2 holdings' in t and '$20,000 to $23,000' in t and 'No fund filed' in t and re.search(rf'{A:.1f}% \u2192 {B:.1f}%', t), f'the next month: NVIDIA {A:.1f}% to {B:.1f}%')
    check('Yearly fund fees' in t and 'None set' in t, 'fees and limits sit in the current month')
    pg.select_option('#rep-m', '2026-10'); t = pg.inner_text('#rep-out'); check('$20,000' in t and 'Yearly fund fees' not in t and 'first entry' in t, 'an earlier month keeps its own figures, with nothing from today')
    pg.select_option('#rep-m', '2026-11'); printed = pg.evaluate("()=>{window.__p=0;window.print=()=>{window.__p=1};document.querySelector('[data-print]').click();return window.__p}"); check(printed == 1, 'the button prints')
    pg.emulate_media(media='print'); check(not pg.is_visible('.top') and not pg.is_visible('.rep-bar') and pg.is_visible('.rep'), 'paper holds the report alone')
    if SHOTS: pg.set_viewport_size({'width': 760, 'height': 1000}); pg.screenshot(path=SHOTS + '/print.png', full_page=True); pg.set_viewport_size({'width': 1280, 'height': 900})
    pg.emulate_media(media='screen')
    if SHOTS: pg.screenshot(path=SHOTS + '/report.png', full_page=True)
    pg.close(); pg = tab(cx, '2026-12-03', None, '#report'); t = pg.inner_text('#rep-out'); check('December 2026' in t and 'did not change this month' in t, 'a quiet month says so')

    print('coverage, insights, phone')
    pg.click('#nav-dash'); pg.wait_for_selector('.insights'); t = pg.inner_text('.insights'); check('falls 25%' in t and near(t, 23000 * B / 100 * .25) and 'Not in company stock' in t, 'the new insights')
    if SHOTS: pg.screenshot(path=SHOTS + '/dash.png')
    pg.click('#nav-how'); m = json.loads((ROOT / 'data/holdings/manifest.json').read_text())['funds']; al = json.loads((ROOT / 'pipeline/series_aliases.json').read_text()); n = len(m); k = n + sum(v in m and a not in m for a, v in al.items())
    check(f'{n:,} fund portfolios' in pg.inner_text('#cov') and f'{k:,} tickers' in pg.inner_text('#cov'), f'coverage is counted live: {n} portfolios, {k:,} tickers')
    pg.set_viewport_size({'width': 390, 'height': 844})
    for h in ('#stress', '#report', '#finder=NVDA', '#dashboard', '#stocks'):
        pg.goto(BASE + h); pg.wait_for_timeout(500); w = pg.evaluate("document.documentElement.scrollWidth"); check(w <= 390, f'{h} fits a phone')
        if SHOTS and h == '#stress': pg.screenshot(path=SHOTS + '/stressph.png')
    words = ' '.join(pg.evaluate("[...document.querySelectorAll('#view-str,#view-rep')].map(e=>e.textContent)"))
    check(not re.search(r'\b(should|recommend|too much|sell|buy|rebalance|overweight)\b', words, re.I), 'no advice words')
    check(not errs, f'no page errors {errs[:2]}'); b.close()
print('RESULT:', 'PASS' if ok else 'FAIL'); sys.exit(not ok)

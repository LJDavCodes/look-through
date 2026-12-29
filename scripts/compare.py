"""Compare funds: both pickers, then every figure worked out again here from the raw filings.
Matching follows the site: a company is one legal ID, or one ticker when a filing leaves the ID out. Optional argument: a folder for screenshots."""
import functools, http.server, json, re, sys, threading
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
BASE = f'http://127.0.0.1:{srv.server_port}/index.html'
FEES = json.loads((ROOT / 'data/fees.json').read_text())['fees']; RET = json.loads((ROOT / 'data/past.json').read_text())['funds']
IDS = {}
for f in ('VFIAX', 'QQQ'):
    for h in json.loads((ROOT / f'data/holdings/{f}.json').read_text())['holdings']:
        if h['lei'] and h['ticker']: IDS[h['ticker']] = h['lei']
def fund(f):
    w = {}
    for h in json.loads((ROOT / f'data/holdings/{f}.json').read_text())['holdings']: k = h['lei'] or IDS.get(h['ticker']) or h['name']; w[k] = w.get(k, 0) + (h['pct_value'] or 0)
    return w
V, Q = fund('VFIAX'), fund('QQQ')
top = lambda w, n: sum(sorted(w.values(), reverse=True)[:n])
near = lambda text, v, tol=.051: any(abs(float(x.replace(',', '')) - v) <= tol for x in re.findall(r'(\d[\d,]*(?:\.\d+)?)%', text))
def half(w):
    n = got = 0
    for x in sorted(w.values(), reverse=True):
        got += x; n += 1
        if got >= sum(w.values()) / 2: return n

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def new(**k):
        g = b.new_context(**k).new_page(); g.on('pageerror', lambda e: errs.append(str(e))); return g
    pg = new(viewport={'width': 1280, 'height': 900}); pg.goto(BASE + '#compare'); pg.wait_for_timeout(600)
    on = lambda: pg.evaluate("document.activeElement.id"); url = lambda: pg.evaluate('location.hash')
    print('pickers')
    check(pg.is_visible('#cm-a') and pg.is_visible('#cm-b') and pg.is_disabled('#cm-swap'), 'two empty sides')
    pg.click('#cm-a'); check('QQQ' in pg.inner_text('#cm-list-a'), 'an empty box offers funds'); pg.keyboard.type('vanguard 500'); check(pg.locator('#cm-list-a li').count() > 0, 'a name finds funds')
    pg.fill('#cm-a', 'VOO'); pg.press('#cm-a', 'Enter'); check('VOO' in pg.inner_text('#cm-card-a') and on() == 'cm-b' and url() == '#compare=VOO', 'the first pick moves you to the other side')
    pg.fill('#cm-b', 'invsco'); check('closest spellings' in pg.inner_text('#cm-note-b'), 'a close spelling is named'); pg.press('#cm-b', 'Enter'); check(url() == '#compare=VOO', 'and Enter does not take one')
    pg.fill('#cm-b', 'zzzzq'); check('No fund in the data' in pg.inner_text('#cm-note-b'), 'nothing found says so')
    pg.fill('#cm-b', 'QQQ'); pg.locator('#cm-list-b li').first.click(); pg.wait_for_selector('.cm-hero'); check(url() == '#compare=VOO,QQQ', 'the second pick starts the comparison')

    print('figures')
    t = pg.locator('.cm-facts tbody tr').all_inner_texts(); row = lambda k: next(x for x in t if k in x)
    L = lambda k: pg.locator('.cm-facts tr', has=pg.locator(f'th:text("{k}")')).locator('td').all_inner_texts()
    f = L('Yearly fee'); check(f[0].startswith(f"{FEES['VOO'][0]:.2f}%") and f[1].startswith(f"{FEES['QQQ'][0]:.2f}%"), f'fees {f}')
    f = L('Companies that'); check([int(x) for x in f] == [half(V), half(Q)], f'companies that make up half: {f}')
    f = pg.locator('.cm-facts tr:has(th:text-matches("^Companies$|^CompaniesQ|^Companies[A-Z]{3} "))').first.locator('td').all_inner_texts(); check([int(x.replace(',', '')) for x in f] == [len(V), len(Q)], f'companies {f}')
    f = L('Largest company'); check(near(f[0], top(V, 1), .006) and near(f[1], top(Q, 1), .006), f'largest company {f}')
    f = L('Ten largest'); check(near(f[0], top(V, 10)) and near(f[1], top(Q, 10)), f'ten largest {f}')
    f = L('In company stock'); check(near(f[0], sum(V.values())) and near(f[1], sum(Q.values())), f'company stock {f}')
    lap = sum(min(V[k] / sum(V.values()), Q[k] / sum(Q.values())) for k in V if k in Q) * 100; check(near(pg.inner_text('.cm-hero h2'), lap), f'overlap {lap:.1f}%')
    gaps = sorted((abs(V.get(k, 0) - Q.get(k, 0)) for k in {*V, *Q}), reverse=True)[:12]
    got = [float(x.split('+')[1]) for x in pg.locator('#cm-rows .m-d').all_inner_texts()]; check(all(abs(x - y) < .006 for x, y in zip(gaps, got)) and len(got) == 12, 'the twelve biggest differences, in order')
    pg.click('[data-tab=both]'); check(pg.inner_text('[data-tab=both]').endswith(str(len(V.keys() & Q.keys()))), 'companies in both')
    pg.click('[data-tab=b]'); check(all(x == 'none' for x in pg.locator('#cm-rows li > b:nth-of-type(1)').all_inner_texts()), 'only in the second fund')
    pg.click('[data-tab=a]'); n = pg.locator('#cm-rows li').count(); pg.click('[data-rows-more]'); check(pg.locator('#cm-rows li').count() == n + 25, 'more rows on request')
    pg.fill('#cm-find', 'berkshire'); check(pg.locator('#cm-rows li').count() == 1 and 'none' in pg.inner_text('#cm-rows'), 'find one company'); pg.fill('#cm-find', '<b>zz'); check('Neither fund' in pg.inner_text('#cm-rows'), 'a miss says so')

    print('held both')
    def blend(s): return {k: V.get(k, 0) * s / 100 + Q.get(k, 0) * (1 - s / 100) for k in {*(V if s else {}), *(Q if s < 100 else {})}}
    pg.fill('#cm-amt', '40,000')
    for s in (50, 80, 100, 0):
        pg.evaluate("s=>{const e=document.getElementById('cm-mix');e.value=s;e.dispatchEvent(new Event('input',{bubbles:true}))}", s); w = blend(s); d = pg.locator('#cm-blend dd').all_inner_texts()
        fee = (FEES['VOO'][0] * s + FEES['QQQ'][0] * (100 - s)) / 100
        check(int(d[0].replace(',', '')) == len(w) and near(d[1], top(w, 1)) and near(d[2], top(w, 10)) and near(d[4], fee, .0006) and f'${round(400 * fee):,} a year' in d[4], f'{s}% first fund: {d[0]} companies, {d[1].split(chr(10))[0]}, fee {d[4].split(chr(10))[0]}')
    if SHOTS: pg.screenshot(path=SHOTS + '/compare.png', full_page=True)

    print('changing sides')
    pg.click('#cm-swap'); pg.wait_for_timeout(200); check(url() == '#compare=QQQ,VOO' and pg.locator('.cm-facts thead th').first.inner_text() == 'QQQ', 'swap')
    pg.click('[data-change="0"]'); check(on() == 'cm-a', 'Change opens the box'); pg.keyboard.press('Escape'); check('QQQ' in pg.inner_text('#cm-card-a'), 'Escape keeps the fund')
    pg.click('[data-change="0"]'); pg.fill('#cm-a', 'VOO'); pg.press('#cm-a', 'Enter'); check(url() == '#compare=VOO,QQQ', 'picking the other side\u2019s fund trades places')
    pg.click('[data-change="1"]'); pg.fill('#cm-b', 'VXUS'); pg.press('#cm-b', 'Enter'); pg.wait_for_selector('#cm-past svg'); check(url() == '#compare=VOO,VXUS' and 'has no sector on file' in pg.inner_text('.cm-facts'), 'a large share with no sector is said beside the sector')
    g = 10000
    for r in RET['VXUS'][1]: g *= 1 + r / 100
    check(f'${round(g):,}' in pg.inner_text('#cm-past .key'), f'ten years of returns match the file (${round(g):,})')
    def grew(t, a, z):
        e, r = RET[t]; g = 1e4
        for y in range(a, z + 1): g *= 1 + r[len(r) - 1 - (e - y)] / 100
        return f'${round(g):,}'
    see = lambda l: (pg.goto(BASE + '#compare=' + l), pg.wait_for_selector('#cm-past .cm-facts, #cm-past .note'), pg.inner_text('#cm-past'))[2]
    t = see('VOO,QQQ'); check(grew('VOO', 2015, 2024) not in t and grew('VOO', 2016, 2024) in t and grew('QQQ', 2016, 2024) in t and 'QQQ’s latest prospectus stops at 2024' in t and 'years on file' not in t, 'VOO and QQQ use only the nine years both have')
    a = RET['VOO'][1][:9]; q9 = RET['QQQ'][1][1:]; n = sum(x > y for x, y in zip(a, q9)); check(f'{n} of 9' in t and f'{9 - n} of 9' in t, f'years with the higher return: {n} and {9 - n}')
    pg.click('[data-years="3"]'); t = pg.inner_text('#cm-past'); check(grew('VOO', 2022, 2024) in t and grew('QQQ', 2022, 2024) in t, 'three years'); pg.click('[data-years="9"]')
    t = see('QQQM,VOO'); check(grew('VOO', 2021, 2024) in t and 'QQQM has 4 years on file' in t, 'a young fund limits both')
    t = see('SPY,VOO'); check('No return history on file for SPY' in t and '$' not in t, 'a fund with no record shows no figure')
    t = see('AGTHX,VOO'); check('another share class' in t and '$' not in t, 'a share class never borrows returns, the page names the other class'); pg.click('[data-swap]'); pg.wait_for_selector('#cm-past .cm-facts'); check('AGTHX' not in url(), 'and one press compares that one')
    pg.goto(BASE + '#compare=VOO,QQQ'); pg.wait_for_selector('.cm-hero')
    pg.click('[data-change="1"]'); pg.fill('#cm-b', 'BND'); pg.press('#cm-b', 'Enter'); pg.wait_for_selector('#cm-out .flag'); check('no company stock' in pg.inner_text('#cm-out') and not pg.locator('.cm-hero').count(), 'a bond fund says why, with no figures')
    pg.goto(BASE + '#compare=VOO,QQQ,IWR,SCHD'); pg.wait_for_selector('.cm-pairs'); check(pg.locator('.cm-pairs button').count() == 6 and not pg.is_visible('#cm-plus'), 'four funds, six pairs'); pg.click('[data-see="IWR,SCHD"]'); check(url() == '#compare=IWR,SCHD,VOO,QQQ', 'a pair moves to the two sides')
    pg.goto(BASE + '#compare=VOO,VFIAX'); pg.wait_for_selector('.cm-hero'); check('share classes of one fund' in pg.inner_text('.cm-gaps') and '100.0%' in pg.inner_text('.cm-hero h2'), 'two share classes of one fund')
    txt = pg.inner_text('#view-cmp').lower(); check(not re.search(r'winner|better|you should|recommend|\bbuy\b|ideal', txt), 'no fund is called the better one')

    print('fund page')
    pg.evaluate("localStorage.setItem('look-through-holdings', JSON.stringify({picked:[],pasted:'VOO, 9000'}))"); pg.reload(); pg.wait_for_timeout(1500); pg.goto(BASE + '#add=SCHD'); pg.wait_for_selector('.fd-years', timeout=15000); t = pg.inner_text('#fd-out'); e, r = RET['SCHD']; g = 1
    for x in r: g *= 1 + x / 100
    check(f'+{(g ** .1 - 1) * 100:.1f}%' in t and f'{e - 9} to {e}' in t and pg.locator('.fd-years rect').count() == 10, 'ten bars and the average a year')
    if SHOTS: pg.locator('#fd-out').screenshot(path=SHOTS + '/fund.png')
    print('phone')
    q = new(viewport={'width': 390, 'height': 800}, has_touch=True, is_mobile=True); q.goto(BASE + '#compare=VOO,VXUS'); q.wait_for_selector('#cm-past svg')
    check(q.evaluate('document.documentElement.scrollWidth<=390'), 'no sideways scroll'); check(q.evaluate("(()=>{const r=document.querySelector('.cm-facts tbody tr').children;return r[0].getBoundingClientRect().top===r[2].getBoundingClientRect().top})()"), 'the two funds stay side by side')
    if SHOTS: q.screenshot(path=SHOTS + '/compare-phone.png', full_page=True)
    check(not errs, f'no page errors {errs[:3]}'); b.close()
print('RESULT:', 'PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)

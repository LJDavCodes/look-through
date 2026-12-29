"""The What changed page: figures recomputed here from the raw filings, then the page in Chromium."""
import functools, http.server, json, re, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from folds import unfold

ROOT = Path(__file__).resolve().parent.parent
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
ok = True
def check(good, what):
    global ok; ok = ok and bool(good); print('  ok  ' if good else 'FAIL  ', what)
load = lambda d, t: json.loads((ROOT / 'data' / d / f'{t}.json').read_text())
src = json.loads((ROOT / 'pipeline/series_aliases.json').read_text())
man = json.loads((ROOT / 'data/previous/manifest.json').read_text())['funds']
bad = [t for t in man if not (ROOT / f'data/previous/{t}.json').exists() or not man[t] < load('holdings', t)['as_of']]
check(not bad and len(man) > 300, f'{len(man)} funds have an earlier filing, each older than the current one')
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/'

def by_id(t):
    """weight by legal ID, one per company, for the companies with a clean ID in both filings"""
    out = []
    for d in ('previous', 'holdings'):
        w = {}
        for h in load(d, t)['holdings']:
            if h.get('lei') and h['pct_value'] is not None: w[h['lei']] = w.get(h['lei'], 0) + h['pct_value']
        out.append(w)
    return out

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={'width': 1280, 'height': 900}); pg.set_default_timeout(15000); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e))); pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'fonts' not in m.text else None)
    pg.goto(BASE + '#changed'); pg.wait_for_selector('#ch-own [data-k]')
    check('Pick a fund' in pg.inner_text('#ch-out'), 'opens without a portfolio')
    js = """async t => { const g=async d=>__LT__.fromPipeline(await (await fetch('data/'+d+'/'+t+'.json')).json(), t);
        const o=await g('previous'), n=await g('holdings'), c=__LT__.changesIn([{t:t,value:100,now:n,prev:o}],100), id={};
        [o,n].forEach(f=>f.equities.forEach(e=>{ if(e.lei) id[e.lei]=e.ticker; }));
        return {co:c.co.map(x=>[x.t,x.a,x.b]), id:id, per:c.per[0], sums:[o.equityPct,n.equityPct]}; }"""
    for t in ('VFIAX', 'QQQ', 'IWR', 'VTSAX', 'VTIAX', 'SMH'):
        if t not in man: check(False, t + ' has an earlier filing'); continue
        r = pg.evaluate(js, t); a, z = by_id(t); co = {k: (x, y) for k, x, y in r['co']}
        # companies the tool splits across several IDs are left to the other checks
        many = {}
        for lei, k in r['id'].items(): many.setdefault(k, []).append(lei)
        raw = {}                                   # every row of a company, IDs or not
        off = [(k, co.get(k)) for k, l in many.items() if len(l) == 1 and k in co and abs((co[k][1] - co[k][0]) - (z.get(l[0], 0) - a.get(l[0], 0))) > .02]
        n = sum(len(l) == 1 for l in many.values())
        check(len(off) <= max(1, n * .01), f'{t}: {n} companies move as the raw filings say, {len(off)} differ {off[:2]}')
        check(abs(sum(x[1] for x in r['co']) - r['sums'][0]) < .01 and abs(sum(x[2] for x in r['co']) - r['sums'][1]) < .01, f'{t}: no weight is lost on either side')
        print('       ', t, man[t], r['per'])
    # the page, for one fund
    pg.goto(BASE + '#changed=VOO'); pg.wait_for_selector('.ch-stats'); txt = pg.inner_text('#ch-out')
    check('NaN' not in txt and 'undefined' not in txt and 'when prices move' in txt, 'VOO shows its changes and says what a move means')
    check(not re.search(r'\b(bought|sold|buy|sell|should|better|worse|overweight)\b', txt, re.I), 'no trading language')
    check(pg.evaluate("!!(document.querySelector('#ch-out .cm-gaps').compareDocumentPosition(document.querySelector('.ch-stats'))&4)"), 'the notice sits above the figures')
    if SHOTS: pg.screenshot(path=SHOTS + '/g-fund.png', full_page=True)
    pg.fill('#ch-q', 'QQQ'); pg.press('#ch-q', 'Enter'); pg.wait_for_selector('#ch-own'); pg.wait_for_timeout(600)
    check(pg.url.endswith('#changed=QQQ') and 'QQQ' in pg.inner_text('#ch-out h2 >> nth=2'), 'the search opens a fund')
    pg.goto(BASE + '#changed=BND'); pg.wait_for_selector('#ch-out .flag'); check('no company stock' in pg.inner_text('#ch-out'), 'a bond fund says why there is nothing')
    # a portfolio, with a fund that has nothing to compare and a stock held directly
    pg.evaluate("localStorage.setItem('look-through-holdings', JSON.stringify({picked:[],pasted:'VOO, 14000\\nQQQ, 6000\\nBND, 2000\\nAAPL, 3000'}))")
    pg.goto(BASE + '#dashboard'); pg.reload(); unfold(pg); pg.wait_for_selector('#ch-mini .ch-mini'); check('joined' in pg.inner_text('#ch-mini .ch-mini') and '2 of 3 funds' in pg.inner_text('#p-new > summary'), 'the dashboard shows the short version and counts what it left out')
    if SHOTS: pg.locator('#ch-mini .ch-mini').screenshot(path=SHOTS + '/g-mini.png')
    pg.click('#ch-mini .ghost-link'); pg.wait_for_selector('.ch-stats'); txt = pg.inner_text('#ch-out')
    check('1 fund is not compared' in txt and 'BND' in txt and 'Fund by fund' in txt, 'the portfolio page names the fund left out')
    # by hand: Nvidia across both funds, over the whole portfolio, dollars held still
    nv = '549300S4KLFTLO7GSQ80'; w = lambda i: sum(v / 25000 * by_id(src.get(t, t))[i].get(nv, 0) for t, v in (('VOO', 14000), ('QQQ', 6000)))
    rows = pg.evaluate("[...document.querySelectorAll('#ch-out .bars li')].map(l=>l.innerText)"); hit = [x for x in rows if x.lower().startswith('nvidia')]
    if abs(w(1) - w(0)) >= .3: check(hit and f'{w(0):.2f}%' in hit[0] and f'{w(1):.2f}%' in hit[0], f'Nvidia goes {w(0):.2f}% to {w(1):.2f}%, as worked out by hand')
    now = pg.evaluate("Object.fromEntries(__LT__.result().companies.map(c=>[c.ticker,c.pct]))"); print('        by hand', round(w(0), 3), round(w(1), 3), 'dashboard', round(now['NVDA'], 3), hit[:1])
    check(abs(now['NVDA'] - w(1)) < .01, 'and the newest figure equals the dashboard')
    if SHOTS: pg.screenshot(path=SHOTS + '/g-all.png', full_page=True)
    ph = b.new_page(viewport={'width': 375, 'height': 800}); ph.goto(BASE + '#changed=VOO'); ph.wait_for_selector('.ch-stats')
    check(ph.evaluate("document.documentElement.scrollWidth-innerWidth") <= 0, 'no sideways scroll on a phone')
    if SHOTS: ph.screenshot(path=SHOTS + '/g-phone.png', full_page=True)
print('page errors:', errs); print('RESULT:', 'PASS' if ok and not errs else 'FAIL'); sys.exit(0 if ok and not errs else 1)

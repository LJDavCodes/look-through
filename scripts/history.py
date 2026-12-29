"""Portfolio over time, with a stopped clock and real earlier filings. Run after any change to it.
Day one serves each fund's previous filing, day two the newest, so a real move is measured.
Every split between "your changes" and "new filings" is worked out again here from the raw files."""
import functools, http.server, json, re, sys, threading
from collections import defaultdict
from pathlib import Path
from playwright.sync_api import sync_playwright
from folds import unfold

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

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []; state = {'old': True}
    def context(w=1280, **k):
        cx = b.new_context(viewport={'width': w, 'height': 900}, accept_downloads=True, **k)
        def serve(route):
            old = ROOT / 'data/previous' / route.request.url.split('/')[-1]
            if state.get('fail') and state['fail'] in route.request.url: route.abort()
            elif state['old'] and old.exists() and 'manifest' not in route.request.url: route.fulfill(path=str(old), content_type='application/json')
            else: route.continue_()
        cx.route('**/data/holdings/*.json', serve); return cx
    def tab(cx, day, rows=None, page='#history'):
        pg = cx.new_page(); pg.set_default_timeout(9000); pg.on('pageerror', lambda e: errs.append(str(e))); pg.clock.set_fixed_time(day + 'T12:00:00')
        if rows is not None:
            pg.goto(BASE + 'compare/style.css')
            pg.evaluate("""t=>{ var b=JSON.parse(localStorage.getItem('underlay-portfolios')||'null'), d={picked:[],pasted:t};
                if(b){ b.all.filter(e=>e.id===b.on)[0].d=d; localStorage.setItem('underlay-portfolios', JSON.stringify(b)); }
                localStorage.setItem('look-through-holdings', JSON.stringify(d)); }""", rows)
        pg.goto(BASE + page); pg.wait_for_selector('#view-his:not([hidden]) h1' if page == '#history' else '#add-btn'); pg.wait_for_timeout(1500); return pg
    hist = lambda pg: json.loads(pg.evaluate("localStorage.getItem('underlay-history')") or '{"p":{},"f":{}}')
    dates = lambda pg: {k: [e['d'] for e in v] for k, v in hist(pg)['p'].items()}

    cx = context()
    pg = tab(cx, '2026-09-10', 'VOO, 10000\nQQQM, 5000\nNVDA, 1000')
    t = pg.inner_text('#hi-out'); check('Your history starts Sep 10, 2026' in t and '$16,000' in t, 'day one starts the history, with real figures only')
    check(dates(pg) == {'': ['2026-09-10']}, 'one entry')
    pg.close(); pg = tab(cx, '2026-10-01'); check(dates(pg) == {'': ['2026-09-10']}, 'a visit with nothing changed adds no entry'); pg.close()

    # the reader edits, then the funds file
    pg = tab(cx, '2026-10-20', 'VOO, 10000\nQQQM, 8000'); check(dates(pg)[''] == ['2026-09-10', '2026-10-20'], 'an edit adds an entry')
    old = {f: nv('previous', FILE[f]) for f in FILE}; new = {f: nv('holdings', FILE[f]) for f in FILE}
    w = lambda h, f, d=0: (sum(v * f[k] for k, v in h.items()) + d * 100) / (sum(h.values()) + d)
    A, B = w({'VOO': 10000, 'QQQM': 5000}, old, 1000), w({'VOO': 10000, 'QQQM': 8000}, old)
    fmt = lambda x: ('+' if x > 0 else '\u2212') + f'{abs(x):.1f}'
    line = next(x for x in pg.locator('#hi-out .bars li').all_inner_texts() if x.startswith('NVIDIA'))
    check(f'{A:.1f}%' in line and f'{B:.1f}%' in line and f'you {fmt(B - A)}' in line and 'filings' not in line, f'an edit alone is all yours: NVIDIA {A:.1f}% to {B:.1f}%')
    t = pg.inner_text('#hi-out'); check('$5,000 \u2192 $8,000' in t and 'Removed, was $1,000' in t and 'No fund filed new holdings' in t, 'the edits are listed')
    pg.close(); state['old'] = False
    pg = tab(cx, '2026-12-05'); C = w({'VOO': 10000, 'QQQM': 8000}, new)
    line = next(x for x in pg.locator('#hi-out .bars li').all_inner_texts() if x.startswith('NVIDIA'))
    check(f'{B:.1f}%' in line and f'{C:.1f}%' in line and f'filings {fmt(C - B)}' in line and 'you' not in line, f'new filings alone: NVIDIA {B:.1f}% to {C:.1f}%')
    t = pg.inner_text('#hi-out'); check('Jun 2026 \u2192 Sep 2026' in t and 'You changed no amounts' in t, 'the filings are listed with their dates')
    pg.select_option('#hi-from', '2026-09-10'); line = next(x for x in pg.locator('#hi-out .bars li').all_inner_texts() if x.startswith('NVIDIA'))
    check(f'{A:.1f}%' in line and f'{C:.1f}%' in line and f'you {fmt(B - A)}' in line and f'filings {fmt(C - B)}' in line, 'both causes split, and they add up')
    both = pg.evaluate("""()=>{var h=JSON.parse(localStorage.getItem('underlay-history')),L=h.p[''],m=__LT__.betweenDates(h.f,L[0],L[2]);
        return [Math.max(...m.sec.concat(m.co).map(x=>Math.abs(x.b-x.a-x.you-x.fund))), m.sec.reduce((n,x)=>n+x.b-x.a,0)]}""")
    check(both[0] < 1e-9, 'every move equals its two causes')
    # a company whose main ticker moved between two entries stays one company
    moved = pg.evaluate("""()=>{ var a=window.LT_COMPANIES.alias, k=Object.keys(a).filter(x=>/^[A-Z]{2,5}$/.test(x)&&!/ /.test(a[x]))[0], n=a[k], e=(d,t)=>({d:d,h:[['F',100]],a:{F:d},x:[],s:[['Energy',50]],c:[[t,'Moved Co',50]]});
        var m=__LT__.betweenDates({a:{s:{Energy:50},c:{[k]:50}}, b:{s:{Energy:60},c:{[n]:60}}}, Object.assign(e('a',k)), Object.assign(e('b',n),{c:[[n,'Moved Co',60]],s:[['Energy',60]]})); return m.co.map(x=>[x.a,x.b]); }""")
    check(moved == [[50, 60]], 'a company whose main ticker moved stays one company')
    # chart
    check(pg.locator('.hi-field path').count() == 5 and 'NaN' not in pg.inner_html('#hi-out'), 'five sector lines')
    pg.click('[data-show="co"]'); check('NVIDIA' in pg.inner_text('#hi-chart .key') and f'{C:.1f}%' in pg.inner_text('#hi-chart .key'), 'company lines')
    pg.click('#hi-chart summary'); rows = pg.inner_text('#hi-chart table'); check(all(x in rows for x in ('Sep 10, 2026', 'Oct 20, 2026', 'Dec 5, 2026')), 'the numbers behind the chart')
    pg.click('[data-show="con"]'); check('Ten largest' in pg.inner_text('#hi-chart .key'), 'totals'); pg.click('[data-show="sec"]')
    pg.hover('.hi-field'); check(pg.is_visible('#tip') and 'From ' in pg.inner_text('#tip'), 'the pointer reads one date'); pg.mouse.move(5, 5)
    if SHOTS: pg.screenshot(path=f'{SHOTS}/h-desk.png', full_page=True)
    check(not re.search(r'\b(buy|sell|bought|sold|should|too much|risky|better|worse)\b', pg.inner_text('#view-his'), re.I), 'no trading language')
    pg.click('#nav-dash'); unfold(pg); check('Since your last visit, Oct 20, 2026' in pg.inner_text('#visit') and 'Since Oct 20' not in pg.inner_text('#ch-mini'), 'the dashboard carries the last move, once')
    if SHOTS: pg.locator('#ch-mini').screenshot(path=f'{SHOTS}/h-mini.png')
    # nothing half read is kept
    before = hist(pg); pg.close(); state['fail'] = 'QQQM'
    pg = tab(cx, '2026-12-06'); check(hist(pg) == before and 'did not load, so today is not saved' in pg.inner_text('#hi-out'), 'a filing that fails to load saves nothing and says so'); pg.close(); state['fail'] = None
    pg = tab(cx, '2026-12-07', 'VOO, 10000\nQQQM, abc'); check(hist(pg) == before and 'could not be read' in pg.inner_text('#hi-out'), 'an unreadable line saves nothing and says so'); pg.close()
    pg = tab(cx, '2026-12-07', 'VOO, 10000\nQQQM, 8000'); check(hist(pg) == before, 'putting it back leaves no trace')
    # the example keeps no history
    pg.click('.brand'); pg.locator('#view-home [data-example]').first.click(); pg.wait_for_timeout(900); check(hist(pg) == before, 'the example is not recorded'); pg.close()
    # backup, second portfolio, delete
    pg = tab(cx, '2026-12-08', page='#dashboard'); pg.click('#fo-new'); pg.fill('#fo-name', 'Roth'); pg.click('#paste-toggle'); pg.fill('#port', 'VTI, 500'); pg.click('#drawer-close'); pg.wait_for_timeout(1500)
    d = dates(pg); check('' not in d and sorted(map(len, d.values())) == [1, 3], 'each portfolio has its own history')
    pg.click('#add-btn')
    with pg.expect_download() as dl: pg.click('#fo-save')
    path = dl.value.path(); saved = json.loads(Path(path).read_text()); check([len(x['history']) for x in saved['portfolios']] == [3, 1], 'a backup carries both')
    c2 = context(); q = tab(c2, '2026-12-08', page='#dashboard'); q.click('.cta#add-btn'); q.set_input_files('#fo-file', path); q.wait_for_timeout(1800)
    check(sorted(map(len, dates(q).values())) == [1, 3] and hist(q)['f'] == hist(pg)['f'], 'and a new browser gets both back')
    evil = json.loads(json.dumps(saved)); e = evil['portfolios'][0]['history'][0]; e['d'] = '2025-01-01'; e['c'][0][2] = '<img src=x onerror=alert(1)>'; evil['portfolios'][0]['history'][1]['d'] = '<b>'
    q.set_input_files('#fo-file', {'name': 'x.json', 'mimeType': 'application/json', 'buffer': json.dumps(evil).encode()}); q.wait_for_timeout(600)
    check(sorted(map(len, dates(q).values())) == [1, 3], 'damaged entries are refused'); c2.close()
    pg.click('#fo-del'); pg.click('#fo-del'); pg.wait_for_timeout(500); d = dates(pg); check(list(map(len, d.values())) == [3], 'deleting a portfolio deletes its history'); pg.close()
    pg = tab(cx, '2026-12-08'); pg.click('#hi-out summary:has-text("dates")'); r = pg.locator('[data-drop="2026-10-20"]'); r.click(); r.click()
    check(list(dates(pg).values()) == [['2026-09-10', '2026-12-05']] and 'Oct 20' not in pg.inner_text('#hi-out'), 'one date is removed on the second press'); pg.close()
    # phone
    ph = context(375); ph.add_init_script("if(!localStorage.getItem('underlay-history')) localStorage.setItem('underlay-history', %s)" % json.dumps(json.dumps(before)))
    q = tab(ph, '2026-12-09', 'VOO, 10000\nQQQM, 8000'); check(q.evaluate('document.documentElement.scrollWidth') <= 375, 'no sideways scroll on a phone')
    if SHOTS: q.screenshot(path=f'{SHOTS}/h-phone.png')
    tabs = [x.strip() for x in q.locator('.top nav .nav:visible').all_inner_texts()]; check(len(tabs) == 5, f'five tabs on a phone: {tabs}')
    q.click('#nav-more'); check(q.is_visible('#more'), 'Tools opens')
    if SHOTS: q.screenshot(path=f'{SHOTS}/h-tools.png')
    q.click('#more a[href="#mixes"]'); q.wait_for_timeout(300); check(q.is_visible('#view-mix') and not q.is_visible('#more'), 'and closes on a choice')
    b.close()
print('page errors:', errs); print('RESULT:', 'PASS' if ok and not errs else 'FAIL'); sys.exit(0 if ok and not errs else 1)

"""Limits the reader sets. Run after any change to them.
Shares are worked out again here from the raw filings, not read back from the page."""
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


HEAD = {f: nv('holdings', FILE[f]) for f in FILE}
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def context(w=1280, **k):
        cx = b.new_context(viewport={'width': w, 'height': 900}, accept_downloads=True, **k); state = {'fail': None}
        cx.route('**/data/holdings/*.json', lambda r: r.abort() if state['fail'] and state['fail'] in r.request.url else r.continue_()); return cx, state
    def tab(cx, day, rows=None, page='#dashboard'):
        pg = cx.new_page(); pg.set_default_timeout(9000); pg.on('pageerror', lambda e: errs.append(str(e))); pg.clock.set_fixed_time(day + 'T12:00:00')
        if rows is not None:
            pg.goto(BASE + 'compare/style.css')
            pg.evaluate("""t=>{ var b=JSON.parse(localStorage.getItem('underlay-portfolios')||'null'), d={picked:[],pasted:t};
                if(b){ b.all.filter(e=>e.id===b.on)[0].d=d; localStorage.setItem('underlay-portfolios', JSON.stringify(b)); }
                localStorage.setItem('look-through-holdings', JSON.stringify(d)); }""", rows)
        pg.goto(BASE + page); pg.wait_for_timeout(1700)
        if page == '#dashboard' and pg.locator('#lim-panel').count(): unfold(pg, '#lim')
        return pg
    saved = lambda pg: json.loads(pg.evaluate("localStorage.getItem('underlay-limits')") or '{}')
    def put(pg, what, v): pg.select_option('#lim-what', what); pg.fill('#lim-v', v); pg.click('[data-limit]')
    w = lambda h, d=0: (sum(v * HEAD[k] for k, v in h.items()) + d * 100) / (sum(h.values()) + d)
    KEY = {'Any one company': 'anyco', 'VOO': 'own:VOO', 'Ten largest': 'ten'}
    def line(pg, s):
        x = pg.locator('.lim-list li').filter(has=pg.locator(f'[data-unlimit="{KEY.get(s, key)}"]')); return x.inner_text() if x.count() else ''

    cx, st = context(); pg = tab(cx, '2026-12-10', 'VOO, 10000\nQQQM, 5000\nNVDA, 1000')
    A = w({'VOO': 10000, 'QQQM': 5000}, 1000); key = pg.evaluate("[...document.querySelectorAll('#lim-what option')].filter(o=>/^NVIDIA/.test(o.textContent))[0].value")
    check(pg.locator('.lim-list').count() == 0 and pg.input_value('#lim-v') == '' and pg.inner_text('#lim-top') == '', 'no limits to start, and no number suggested')
    for bad in ('', '0', '100', '-5', 'ten', '1e1', '5.555'):
        pg.fill('#lim-v', bad); pg.click('[data-limit]')
    check(saved(pg) == {} and 'above 0 and below 100' in pg.inner_text('#lim-say'), 'a number that makes no sense is refused')
    put(pg, key, '5%'); t = line(pg, 'NVIDIA')
    check(f'{A:.2f}%' in t and f'{A - 5:.2f} points over' in t and 'limit 5%' in t and 'First seen Dec 10, 2026' in t, f'NVIDIA {A:.1f}% is over 5%')
    check('Over your limit: NVIDIA' in pg.inner_text('#lim-top') and pg.input_value('#lim-v') == '', 'the notice is at the top of the dashboard')
    put(pg, key, '40'); check(line(pg, 'NVIDIA').count('under') == 1 and len(saved(pg)['']) == 1 and pg.inner_text('#lim-top') == '', 'a new number replaces the old one, and the notice goes')
    put(pg, key, '5'); put(pg, 'anyco', '3'); put(pg, 'anysec', '20'); put(pg, 'ten', '99'); put(pg, 'own:VOO', '60')
    check('of your limits crossed' in pg.inner_text('#lim-top') and '62.50%' in line(pg, 'VOO') and '2.50 points over' in line(pg, 'VOO'), 'one holding, from the amounts typed')
    check('largest: NVIDIA' in line(pg, 'Any one company') and 'more over' in line(pg, 'Any one company'), 'any one company names the largest and counts the rest')
    check([('over' in x) for x in pg.locator('.lim-list .pill').all_inner_texts()] == [True] * 4 + [False], 'crossed limits come first')
    if SHOTS: pg.locator('#lim-panel').screenshot(path=SHOTS + '/lim.png'); pg.evaluate('scrollTo(0,0)'); pg.wait_for_timeout(200); pg.screenshot(path=SHOTS + '/limtop.png')
    pg.click('#lim-panel > summary'); check(not pg.is_visible('#lim-what') and re.search(r'5 set, 4 crossed', pg.inner_text('#lim-panel > summary')), 'closed, the panel still counts the crossed limits')
    pg.click('[data-limits]'); check(pg.is_visible('#lim-what'), 'View opens the closed panel'); pg.wait_for_timeout(700); check(pg.evaluate("document.getElementById('lim-panel').getBoundingClientRect().top<300"), 'View goes to the panel')
    pg.close(); pg = tab(cx, '2026-12-20'); check('First seen Dec 10, 2026' in line(pg, 'NVIDIA'), 'the first day is kept on later visits')
    # Overlap: a changed amount
    pg.goto(BASE + '#overlap'); pg.wait_for_timeout(800); pg.select_option('#ov-t', 'NVDA'); pg.wait_for_timeout(200)
    pg.fill('#ov-amt', '0'); pg.wait_for_timeout(300); t = pg.inner_text('#ov-out')
    check('your limit' not in t, 'nothing is said while no limit is crossed or cleared')
    pg.fill('#ov-amt', '30000'); pg.wait_for_timeout(300); t = pg.inner_text('#ov-out'); own = 10000 / 45000 * 100
    check(f'62.50% to {own:.2f}%, under your limit of 60%' in t, 'Overlap says which limits a changed amount crosses')
    if SHOTS: pg.locator('#ov-out').screenshot(path=SHOTS + '/limov.png')
    pg.close()
    # a crossing that clears, then comes back, starts a new date
    pg = tab(cx, '2026-12-21', 'VOO, 10000\nBND, 90000'); check('o' in saved(pg)[''][0] and next(x for x in saved(pg)[''] if x['k'] == key)['o'] is None and 'under' in line(pg, 'NVIDIA'), 'back under clears the date'); pg.close()
    # one fund fails to load: never claim under
    st['fail'] = 'QQQM'; pg = tab(cx, '2026-12-22', 'VOO, 10000\nQQQM, 5000')
    t = line(pg, 'NVIDIA'); L = 10000 * HEAD['VOO'] / 15000
    check(f'{L:.2f}%' in t and ('Not certain' in t if L <= 5 else 'over' in t) and 'under' not in t, f'part of the money unread, {L:.1f}% read: {t.splitlines()[-2]!r}')
    check(next(x for x in saved(pg)[''] if x['k'] == key)['o'] is None, 'and a failed load records no date')
    check('under' in line(pg, 'Ten largest'), 'a limit of 99% is still called under: the unread third could not reach it')
    put(pg, 'ten', '45'); check('Not certain' in line(pg, 'Ten largest'), 'a limit of 45% is not called either way'); put(pg, 'ten', '99')
    pg.close(); st['fail'] = None
    # backup, a clean browser, restore
    pg = tab(cx, '2026-12-23', 'VOO, 10000\nQQQM, 5000\nNVDA, 1000')
    pg.click('#add-btn'); btn = pg.locator('#fo-save')
    with pg.expect_download() as d: btn.click()
    f = d.value.path(); j = json.loads(Path(f).read_text()); check(len(j['portfolios'][0].get('limits', [])) == 5, 'the backup file holds the limits')
    cy, _ = context(); pq = tab(cy, '2026-12-24', None, '#add'); j['portfolios'][0]['limits'] += [{'k': 'co:<img src=x onerror=alert(1)>', 'v': 5}, {'k': 'bad', 'v': 5}, {'k': 'five', 'v': 'x'}]
    pq.set_input_files('#fo-file', files=[{'name': 'b.json', 'mimeType': 'application/json', 'buffer': json.dumps(j).encode()}]); pq.wait_for_timeout(1500)
    s = [x for v in saved(pq).values() for x in v]; check(len(s) == 6 and not pq.locator('#lim img[src="x"]').count(), 'restore brings them back, drops bad ones, runs nothing')
    pq.close(); pg.close()
    # remove, keyboard, phone
    pg = tab(cx, '2026-12-25'); pg.locator('[data-unlimit="ten"]').click(); check(len(saved(pg)['']) == 4 and pg.evaluate("document.activeElement.id") == 'lim-what', 'remove works and keeps focus')
    pg.fill('#lim-v', '30'); pg.select_option('#lim-what', 'five'); pg.press('#lim-v', 'Enter'); check(any(x['k'] == 'five' and x['v'] == 30 for x in saved(pg)['']), 'Enter sets a limit')
    pg.set_viewport_size({'width': 390, 'height': 844}); pg.wait_for_timeout(300); check(pg.evaluate("document.documentElement.scrollWidth<=innerWidth"), 'fits a phone')
    if SHOTS: pg.locator('#lim-panel').screenshot(path=SHOTS + '/limph.png'); print([x for x in pg.evaluate("[...document.querySelectorAll('#lim *,#lim-top *')].filter(e=>e.getBoundingClientRect().right>391).map(e=>e.tagName+'.'+e.className+' '+Math.round(e.getBoundingClientRect().right))")][:12])
    check(not re.search(r'\b(should|recommend|too much|reduce|sell|buy|rebalance)\b', pg.inner_text('#lim-panel'), re.I), 'no advice words')
    check(not errs, f'no page errors {errs[:2]}'); b.close()
print('RESULT:', 'PASS' if ok else 'FAIL'); sys.exit(not ok)

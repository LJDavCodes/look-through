"""Since your last visit, and the calendar file, with a stopped clock and real earlier filings.
Usage: python3 scripts/visit.py [screenshot folder]"""
import calendar, datetime, functools, http.server, json, pathlib, re, sys, threading
from playwright.sync_api import sync_playwright
from folds import unfold

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
fails = 0
def check(ok, say):
    global fails; fails += not ok; print('  ok  ' if ok else '  FAIL', say)
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/'
P = json.loads((ROOT / 'data/prices.json').read_text())
def due(as_of, today):
    """60 days after the next quarter end, then the first 16th that follows an update on the 15th"""
    y, m = int(as_of[:4]), int(as_of[5:7]) + 3; y, m = y + (m > 12), (m - 1) % 12 + 1
    d = datetime.date(y, m, calendar.monthrange(y, m)[1]) + datetime.timedelta(60)
    while d.day != 16: d += datetime.timedelta(1)
    while d.isoformat() < today: m = d.month + 3; d = datetime.date(d.year + (m > 12), (m - 1) % 12 + 1, 16)
    return d.isoformat()
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []; st = {'old': True, 'fail': None}
    cx = b.new_context(viewport={'width': 1280, 'height': 900}, accept_downloads=True)
    def serve(r):
        old = ROOT / 'data/previous' / r.request.url.split('/')[-1]
        if st['fail'] and st['fail'] in r.request.url: r.abort()
        elif st['old'] and old.exists() and 'manifest' not in r.request.url: r.fulfill(path=str(old), content_type='application/json')
        else: r.continue_()
    def prices(r):
        j = json.loads(json.dumps(P))
        if st['old']: j['days'].pop(); j['t'] = {k: [v[0], v[1], v[2][:-1]] + v[3:] for k, v in j['t'].items() if len(v[2]) > 1}
        r.fulfill(body=json.dumps(j), content_type='application/json')
    cx.route('**/data/holdings/*.json', serve); cx.route('**/data/prices.json', prices)
    def tab(day, rows=None, limits=None, c=cx):
        pg = c.new_page(); pg.set_default_timeout(9000); pg.on('pageerror', lambda e: errs.append(str(e))); pg.clock.set_fixed_time(day + 'T12:00:00')
        pg.goto(BASE + 'compare/style.css')
        if rows: pg.evaluate("t=>localStorage.setItem('look-through-holdings',JSON.stringify({picked:[],pasted:t}))", rows)
        if limits: pg.evaluate("t=>localStorage.setItem('underlay-limits',t)", json.dumps({'': limits}))
        pg.goto(BASE + '#dashboard'); pg.wait_for_selector('#visit section', state='attached'); unfold(pg); pg.wait_for_timeout(1300); return pg
    seen = lambda pg: json.loads(pg.evaluate("localStorage.getItem('truefolio-visit')") or '{}').get('')
    text = lambda pg: pg.inner_text('#visit')

    pg = tab('2026-09-10', 'VOO, 10000\nQQQM, 5000\nNVDA, 1000')
    check('Since your last visit' not in text(pg) and 'since today' in text(pg), 'the first visit claims nothing'); check(seen(pg)['d'] == '2026-09-10' and 'p' not in seen(pg), 'and is recorded'); pg.reload(); pg.wait_for_timeout(1000); unfold(pg)
    check('Since your last visit' not in text(pg), 'the same day is the same visit'); pg.close()
    pg = tab('2026-10-01'); t = text(pg); check('Since your last visit, Sep 10, 2026' in t and 'Nothing changed' in t, 'a quiet stretch says nothing changed'); pg.close()
    st.update(old=False, fail='QQQM'); pg = tab('2026-12-01'); check(seen(pg)['d'] == '2026-10-01', 'a visit with a filing that failed does not count'); pg.close(); st['fail'] = None
    pg = tab('2026-12-05'); t = text(pg)
    check('Since your last visit, Oct 1, 2026' in t and '2 of your funds filed new holdings' in t and 'QQQM' in t and 'VOO' in t, 'new filings are named')
    m = pg.evaluate("()=>{var h=JSON.parse(localStorage.getItem('underlay-history')),L=h.p[''],m=__LT__.betweenDates(h.f,L[0],L[L.length-1]);return [m.sec[0].b-m.sec[0].a, m.co[0].b-m.co[0].a]}")
    f = lambda x: ('+' if x > 0 else '\u2212') + f'{abs(x):.1f}'; pills = pg.inner_text('#visit .ch-pills'); check(all(f(x) in pills for x in m), f'the largest moves match the saved entries ({pills.replace(chr(10), ", ")})')
    check('New prices to' in t and re.search(r'[+-]\$[\d,]+', t), 'new prices: ' + next((x for x in t.split('\n') if 'New prices' in x), 'none'))
    check('Since Sep 10' not in pg.inner_text('#ch-mini'), 'nothing is said twice')
    if SHOTS: pg.locator('#visit').screenshot(path=SHOTS + '/visit.png')
    pg.reload(); pg.wait_for_timeout(1300); unfold(pg); check(text(pg) == t, 'it stays all day')
    q = cx.new_page(); q.clock.set_fixed_time('2026-12-05T12:00:00'); q.route('**/data/prices.json', lambda r: r.abort()); q.goto(BASE + '#history'); q.wait_for_selector('#hi-out .panel'); q.wait_for_timeout(1300)
    q.click('#nav-dash'); unfold(q); check('Since your last visit, Oct 1' in text(q), 'the same when the day starts on another page and prices fail'); q.close()
    print('calendar'); funds = {'VOO': 'VFIAX', 'QQQM': 'QQQM'}
    want = sorted({due(json.loads((ROOT / f'data/holdings/{x}.json').read_text())['as_of'], '2026-12-05') for x in funds.values()})
    with pg.expect_download() as dl: pg.click('[data-ics]')
    raw = pathlib.Path(dl.value.path()).read_bytes(); ics = raw.decode()
    check(dl.value.suggested_filename == 'truefolio-filings.ics' and re.findall(r'DTSTART;VALUE=DATE:(\d+)', ics) == [d.replace('-', '') for d in want], f'dates {want}')
    check(raw.count(b'\n') == raw.count(b'\r\n') and max(map(len, ics.split('\r\n'))) <= 75 and ics.count('BEGIN:VEVENT') == ics.count('END:VEVENT') == ics.count('RRULE:FREQ=MONTHLY;INTERVAL=3'), 'a well-formed file that repeats')
    check(not re.search(r'VOO|QQQM|NVDA|\$|10000', ics), 'no fund and no amount in it'); pg.close()
    got = None; pg = tab('2026-12-05')
    for day in ('2026-12-05', '2027-03-16', '2027-03-17', '2027-11-20'):
        pg.clock.set_fixed_time(day + 'T12:00:00'); pg.reload(); pg.wait_for_timeout(900); unfold(pg)
        with pg.expect_download() as dl: pg.click('[data-ics]')
        d = re.findall(r'DTSTART;VALUE=DATE:(\d+)', pathlib.Path(dl.value.path()).read_text())
        w = sorted({due(json.loads((ROOT / f'data/holdings/{x}.json').read_text())['as_of'], day) for x in funds.values()}); check(d == [x.replace('-', '') for x in w], f'on {day}: {d}')
    pg.close()
    print('limits, edits, edges')
    pg = tab('2027-11-21', 'VOO, 10000\nQQQM, 5000\nNVDA, 4000', [{'k': 'co:NVDA', 'v': 20}]); t = text(pg)
    check('You changed 1 holding.' in t and 'Newly over your limit' in t and 'NVIDIA' in t, 'an edit and a crossed limit'); pg.close()
    pg = tab('2027-11-25'); t = text(pg); check('Nothing changed' in t and 'Newly over' not in t, 'a limit crossed before is not new again')
    check(not re.search(r'\b(buy|sell|should buy|risky|better|worse)\b', t, re.I), 'no trading language')
    pg.click('.brand'); pg.locator('#view-home [data-example]').first.click(); pg.wait_for_timeout(1200); was = seen(pg); check(not pg.locator('#visit section').count(), 'an example has no visits'); check(was['d'] == '2027-11-25', 'and leaves the record alone'); pg.close()
    ph = b.new_context(viewport={'width': 375, 'height': 800}, is_mobile=True, has_touch=True); q = tab('2026-12-05', 'VTI, 500', c=ph); check(q.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'no sideways scroll on a phone')
    if SHOTS: q.locator('#visit').screenshot(path=SHOTS + '/visit-phone.png')
    q.evaluate("localStorage.setItem('truefolio-visit','[broken')"); q.reload(); q.wait_for_timeout(1000); unfold(q); check('since today' in q.inner_text('#visit'), 'a damaged record starts over')
    check(not errs, f'no page errors {errs[:3]}'); b.close()
print('RESULT:', 'PASS' if not fails else f'FAIL ({fails})'); sys.exit(bool(fails))

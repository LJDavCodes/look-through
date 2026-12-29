"""Several portfolios, share links and backups, driven in Chromium. Run after any change to them."""
import base64, functools, http.server, json, re, sys, threading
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
with sync_playwright() as p:
    b = p.chromium.launch(); cx = b.new_context(viewport={'width': 1280, 'height': 900}, accept_downloads=True); errs = []
    def new(c=cx):
        pg = c.new_page(); pg.set_default_timeout(9000); pg.on('pageerror', lambda e: errs.append(str(e))); return pg
    total = lambda pg: pg.inner_text('#view-dash .stats dd >> nth=0')
    names = lambda pg: pg.evaluate("[...document.querySelectorAll('#fo-pick option')].map(o=>o.textContent)")
    book = lambda pg: json.loads(pg.evaluate("localStorage.getItem('underlay-portfolios')") or 'null')
    pg = new(); pg.goto(BASE)
    # a list saved before this feature existed
    pg.evaluate("localStorage.setItem('look-through-holdings', JSON.stringify({picked:[{t:'QQQ',n:'Invesco QQQ',k:'fund',v:'1,000'}],pasted:'VOO, 9000'}))")
    pg.goto(BASE + '#dashboard'); pg.reload(); pg.wait_for_selector('.treemap .cell', state='attached')
    check(names(pg) == ['My portfolio'] and book(pg) is None and total(pg) == '$10,000', 'an old saved list opens as before')
    pg.click('#fo-new'); pg.fill('#fo-name', 'Roth <b>IRA'); pg.click('#paste-toggle'); pg.fill('#port', 'IWR, 500'); pg.click('#drawer-close'); pg.wait_for_selector('.treemap .cell', state='attached')
    check(names(pg) == ['My portfolio', 'Roth <b>IRA'] and total(pg) == '$500', 'a second portfolio, named')
    pg.select_option('#fo-pick', label='My portfolio'); check(total(pg) == '$10,000', 'switching brings the first back')
    # two tabs: each saves only its own portfolio
    two = new(); two.goto(BASE + '#dashboard'); two.wait_for_selector('.treemap .cell', state='attached'); two.select_option('#fo-pick', label='Roth <b>IRA')
    pg.click('#add-btn'); pg.fill('#port', 'VOO, 19000'); pg.click('#drawer-close'); pg.wait_for_timeout(400)   # typing saves after a short pause
    d = {e['name']: e['d'] for e in book(pg)['all']}
    check(d['My portfolio']['pasted'] == 'VOO, 19000' and d['Roth <b>IRA']['pasted'] == 'IWR, 500', 'two tabs do not write over each other')
    two.close()
    pg.click('#fo-new'); pg.click('#drawer-close'); pg.wait_for_timeout(300); check(len(names(pg)) == 2 and total(pg) == '$20,000', 'an empty new portfolio is not kept')
    # backup
    pg.click('#add-btn')
    with pg.expect_download() as dl: pg.click('#fo-save')
    f = Path('/tmp') / 'underlay-test-backup.json'; dl.value.save_as(f)
    pg.set_input_files('#fo-file', f); pg.wait_for_selector('#fo-note:has-text("already here")')
    check(len(names(pg)) == 2 and 'Nothing new' in pg.inner_text('#fo-note'), 'restoring what is already here adds nothing')
    pg.set_input_files('#fo-file', {'name': 'x.json', 'mimeType': 'application/json', 'buffer': b'{"a":1}'}); pg.wait_for_selector('#fo-note:has-text("not a Truefolio backup")')
    check(len(names(pg)) == 2, 'another file changes nothing'); pg.click('#drawer-close')
    c2 = b.new_context(); q = new(c2); q.goto(BASE); q.click('#add-btn'); q.set_input_files('#fo-file', f); q.wait_for_selector('#fo-note:has-text("Added 2")'); q.click('#drawer-close')
    q.wait_for_selector('.treemap .cell', state='attached'); check(sorted(names(q)) == ['My portfolio', 'Roth <b>IRA'], 'a backup restores in a new browser, with no empty extra')
    q.select_option('#fo-pick', label='My portfolio'); check(total(q) == '$20,000', 'with the same amounts')
    # a backup saved while the site was called Underlay
    old = json.loads(f.read_text()); check(old['app'] == 'truefolio' and dl.value.suggested_filename.startswith('truefolio-backup-'), 'a new backup carries the new name')
    old['app'] = 'underlay'; old['portfolios'][0]['limits'] = [{'k': 'anyco', 'v': 5}]; days = sum(len(e['history']) for e in old['portfolios'])
    c3 = b.new_context(); r = new(c3); r.goto(BASE); r.click('#add-btn'); r.set_input_files('#fo-file', {'name': 'underlay-backup.json', 'mimeType': 'application/json', 'buffer': json.dumps(old).encode()})
    r.wait_for_timeout(600); note = r.inner_text('#fo-note')
    kept = lambda k: json.loads(r.evaluate("k=>localStorage.getItem(k)", k) or '{}')
    check('Added 2' in note and [x['v'] for v in kept('underlay-limits').values() for x in v] == [5] and days > 0 and sum(map(len, kept('underlay-history').get('p', {}).values())) >= days, f'a backup from the Underlay days restores, with limits and {days} saved dates')
    # share
    seen = []; pg.on('request', lambda r: seen.append(r.url))
    pg.click('#fo-share'); pg.click('[data-share="p"]'); pg.wait_for_selector('#fo-link:not([hidden])'); u = pg.input_value('#fo-url')
    code = u.split('#share=')[1]; raw = json.loads(base64.urlsafe_b64decode(code + '=' * (-len(code) % 4)))
    check(sum(x[1] for x in raw['h']) - 10000 < .01 and '19000' not in json.dumps(raw) and 'portfolio' not in json.dumps(raw).lower(), 'the percentage link holds no dollars and no name')
    if SHOTS: pg.screenshot(path=SHOTS + '/f-share.png')
    pg.click('[data-share="d"]'); full = pg.input_value('#fo-url')
    real = pg.evaluate("__LT__.result().top5")
    before = q.evaluate("JSON.stringify(localStorage)")
    q.goto(u); q.wait_for_selector('.treemap .cell', state='attached')
    check(q.is_visible('#preview') and 'Real amounts were left out' in q.inner_text('#preview') and total(q) == '$10,000', 'a percentage link opens as a preview and says so')
    check(abs(q.evaluate("__LT__.result().top5") - real) < .001 and q.evaluate("JSON.stringify(localStorage)") == before and '#share' not in q.url, 'same weights, nothing saved, address cleaned')
    if SHOTS: q.screenshot(path=SHOTS + '/f-open.png')
    q.click('#preview-close'); check(total(q) == '$20,000', 'Close brings your own back')
    q.goto(full); q.wait_for_selector('#preview:not([hidden])'); check(total(q) == '$20,000', 'a dollar link keeps the amounts')
    q.click('#preview-keep'); check(len(names(q)) == 3 and 'Shared portfolio' in names(q) and q.input_value('#fo-pick') == book(q)['on'], 'Keep adds it beside the others')
    q.goto(full[:-9]); q.wait_for_selector('#link-note:not([hidden])'); check(not q.is_visible('#preview') and 'damaged' in q.inner_text('#link-note'), 'a cut-off link opens nothing')
    check(all('share' not in x and '19000' not in x for x in seen), 'no request carries the portfolio')
    # delete takes two presses and leaves the rest
    q.goto(BASE + '#dashboard'); q.click('#add-btn'); q.click('#fo-del'); check(len(names(q)) == 3, 'one press deletes nothing'); 
    if SHOTS: q.screenshot(path=SHOTS + '/f-draw.png')
    q.click('#fo-del'); q.click('#drawer-close'); q.reload(); q.wait_for_selector('.treemap .cell', state='attached'); check(len(names(q)) == 2 and 'Shared portfolio' not in names(q), 'two presses delete one portfolio')
    ph = b.new_context(viewport={'width': 375, 'height': 800}); m = new(ph); m.goto(full); m.wait_for_selector('.treemap .cell', state='attached'); m.click('#preview-keep'); m.click('#fo-share')
    check(m.evaluate("document.documentElement.scrollWidth-innerWidth") <= 0, 'no sideways scroll on a phone')
    if SHOTS: m.screenshot(path=SHOTS + '/f-phone.png')
    f.unlink()
print('page errors:', errs)
print('RESULT:', 'PASS' if ok and not errs else 'FAIL'); sys.exit(0 if ok and not errs else 1)

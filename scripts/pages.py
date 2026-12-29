"""Drives the comparison pages and the security policy in Chromium over HTTP."""
import functools, http.server, json, random, re, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/'
SHOTS = sys.argv[sys.argv.index('--shots') + 1] if '--shots' in sys.argv else None
bad = []
def check(ok, what):
    print(('ok    ' if ok else 'FAIL  ') + what)
    if not ok: bad.append(what)
files = sorted(p.name for p in (ROOT / 'compare').glob('*.html'))
urls = re.findall(r'<loc>(.*?)</loc>', (ROOT / 'sitemap.xml').read_text())
check(sorted(u.split('/compare/')[1] or 'index.html' for u in urls if '/compare/' in u) == files, f'sitemap lists all {len(files)} pages')
idx = (ROOT / 'compare/index.html').read_text()
check(all(f'href="{f}"' in idx for f in files if f != 'index.html'), 'the comparison index links every page')
broken = [(f, h) for f in files for h in re.findall(r'href="([a-z0-9-]+\.html)"', (ROOT / 'compare' / f).read_text()) if h not in files]
check(not broken, 'no page links to a missing page')
words = re.compile(r'\b(better|best|consider|should|recommended|overweight|underweight|nobody|only tool|buy|sell)\b|\u2014', re.I)
said = [(f, m.group(0)) for f in files for m in [words.search(re.sub(r'<td>.*?</td>|<[^>]+>', ' ', (ROOT / 'compare' / f).read_text().split('<main')[1]))] if m]
check(not said, f'no advice, ranking or uniqueness wording {said[:3]}')
def until(pg, js):
    # polled from outside: the page's policy refuses Playwright's own in-page polling
    for _ in range(200):
        if pg.evaluate(js): return
        pg.wait_for_timeout(100)
    raise SystemExit('timed out waiting for ' + js)
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def new(w=1280, h=900):
        pg = b.new_page(viewport={'width': w, 'height': h}, device_scale_factor=2 if SHOTS else 1)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and 'ERR_' not in m.text and 'fonts.g' not in m.text else None)
        return pg
    pg = new(); ph = new(375, 800)
    for f in ['index.html', 'voo-vs-qqq.html', 'vti-vs-vxus.html'] + random.sample(files, 3):
        for q, n in ((pg, 'desk'), (ph, 'phone')):
            r = q.goto(BASE + 'compare/' + f, wait_until='load')   # the stylesheet has to be in before the colour check
            over = q.evaluate('document.documentElement.scrollWidth-innerWidth')
            check(r.ok and over <= 0 and q.evaluate("getComputedStyle(document.body).backgroundColor") == 'rgb(11, 15, 25)', f'{n} {f} loads, styled, no sideways scroll')
            if f != 'index.html':
                check(q.evaluate("document.querySelector('.gaps').compareDocumentPosition(document.querySelector('.hero'))&4") == 4, f'{n} {f} gaps come before the figures')
            if SHOTS: q.screenshot(path=f'{SHOTS}/{n}-{f}.png', full_page=True)
    # the link into the tool, with a portfolio already saved
    pg.goto(BASE); pg.evaluate("localStorage.setItem('look-through-holdings', JSON.stringify({picked:[],pasted:'IWF, 9000'}))")
    before = pg.evaluate("localStorage.getItem('look-through-holdings')")
    pg.goto(BASE + 'compare/voo-vs-qqq.html'); shown = float(pg.inner_text('.lede b').rstrip('%'))
    pg.click('main .cta'); pg.wait_for_selector('.matrix', timeout=20000)
    check(pg.locator('#preview').is_visible() and 'Not saved' in pg.inner_text('#preview'), 'the link opens both funds, marked as an unsaved example')
    ins = pg.evaluate("(()=>{const r=window.__LT__.result();return window.__LT__.pairs(r).shared('VOO','QQQ')})()")
    check(abs(ins - shown) <= .051, f'the tool shows the same overlap as the page: {ins:.1f} and {shown}')
    check(pg.evaluate("localStorage.getItem('look-through-holdings')") == before, 'the saved portfolio is untouched')
    check('#load' not in pg.url, 'the address is cleaned, so a reload does not repeat the example')
    if SHOTS: pg.screenshot(path=f'{SHOTS}/desk-tool.png')
    pg.click('#nav-dash'); txt = pg.inner_text('#view-dash .insights'); how = pg.inner_text('#view-dash')
    check('Largest overlapping pair' in txt and 'True fund overlap' not in txt, 'the overlap figure is named as one pair')
    check(not re.search(r'over \d+%', txt) and pg.locator('#view-dash .insights .pill.amber').count() == 0, 'no threshold beside a figure')
    if SHOTS: pg.locator('#view-dash .insights').screenshot(path=f'{SHOTS}/insights.png')
    pg.click('#preview-close'); until(pg, "window.__LT__.result()&&window.__LT__.result().fundRows.length===1&&window.__LT__.result().fundRows[0].t==='IWF'")
    check(pg.evaluate("localStorage.getItem('look-through-holdings')") == before and not pg.locator('#preview').is_visible(), 'Close brings the saved portfolio back')
    pg.goto(BASE + '#load=VTI,VXUS'); until(pg, "window.__LT__.result()&&window.__LT__.result().fundRows.length===2")
    pg.click('#preview-keep')
    check('VTI' in pg.evaluate("localStorage.getItem('look-through-holdings')"), 'Keep saves the example')
    pg.evaluate("location.hash='#load=<img src=x>,1'"); pg.wait_for_timeout(200)
    check(not pg.locator('#preview').is_visible(), 'a malformed link is ignored')
    # the policy: an outside request and an injected script are both refused
    out = pg.evaluate("fetch('https://example.com/?h=VOO').then(()=>'sent',()=>'blocked')")
    pg.evaluate("(()=>{const s=document.createElement('script');s.textContent='window.pwned=1';document.body.append(s)})()")
    check(out == 'blocked' and pg.evaluate('window.pwned') is None, 'the policy blocks an outside request and an added script')
    errs = [e for e in errs if 'example.com' not in e and 'Content Security Policy' not in e or 'fonts' in e]
    check(not errs, f'no page or console errors {errs[:3]}')
    b.close()
print('RESULT:', 'FAIL' if bad else 'PASS'); sys.exit(bool(bad))

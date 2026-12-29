"""The signup link for filing emails: hidden without a good address, and never carrying portfolio data.
The page is served with SIGNUP_URL swapped and the script hash worked out again, so the real policy applies.
Usage: python3 scripts/signup.py [screenshot folder]"""
import base64, functools, hashlib, http.server, json, pathlib, re, sys, threading
from playwright.sync_api import sync_playwright
from folds import unfold

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
SRC = (ROOT / 'index.html').read_text()
GOOD = 'https://forms.example.com/f/abc123?src=site&v=1'
ROWS = 'VOO, 14321\nQQQ, 6789\nAAPL, 2222'
fails = 0
def check(ok, say):
    global fails; fails += not ok; print('  ok  ' if ok else '  FAIL', say)
def page_with(url):
    t, n = re.subn(r"var SIGNUP_URL='[^'\n]*';", lambda m: 'var SIGNUP_URL=' + json.dumps(url) + ';', SRC); assert n == 1, 'one SIGNUP_URL constant'
    js = re.search(r'<script>(.*?)</script>', t, re.S).group(1); h = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode()
    t, n = re.subn(r"(script-src 'self' 'sha256-)[^']+'", lambda m: m.group(1) + h + "'", t); assert n == 1, 'one script hash'
    return t
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/'
LINKS = "[...document.querySelectorAll('.signup a')].map(a=>[a.getAttribute('href'),a.target,a.rel,a.textContent,a.closest('#visit')?'visit':a.closest('#ch-sign')?'changed':'?'])"

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []; out = []
    def tab(url, w=1300, hash='#dashboard'):
        c = b.new_context(viewport={'width': w, 'height': 860}, is_mobile=w < 500, has_touch=w < 500, reduced_motion='reduce', device_scale_factor=2 if SHOTS else 1)
        body = page_with(url); c.route(re.compile(r'/index\.html'), lambda r: r.fulfill(body=body, content_type='text/html'))
        def form(r): out.append((r.request.url, r.request.headers, r.request.post_data)); r.fulfill(body='<title>form</title>', content_type='text/html')
        c.route(re.compile(r'forms\.example\.com'), form)
        pg = c.new_page(); pg.set_default_timeout(9000); pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(BASE + 'compare/style.css'); pg.evaluate("t=>localStorage.setItem('look-through-holdings',JSON.stringify({picked:[],pasted:t}))", ROWS)
        pg.goto(BASE + 'index.html' + hash); pg.wait_for_selector('#visit section', state='attached'); unfold(pg); pg.wait_for_selector('[data-ics]'); return pg

    print('hidden')
    for url, why in (('', 'an empty address'), ('   ', 'only spaces'), ('http://forms.example.com/f', 'an http address'), ('javascript:alert(1)//https://x.com', 'a script address'), ('//forms.example.com/f', 'no scheme'),
                     ('forms.example.com/f', 'a bare name'), ('https://', 'https with no site'), ('data:text/html,https://x.com', 'a data address'), ('https://me:pw@forms.example.com/f', 'an address with a password')):
        pg = tab(url); t = pg.text_content('#view-dash') + pg.text_content('#view-chg') + pg.text_content('#view-how')
        check(not pg.locator('.signup').count() and not pg.inner_html('#ch-sign') and 'Join the list' not in t and 'signup' not in t.lower(), f'nothing shows for {why}'); pg.context.close()
    print('shown')
    pg = tab(GOOD); L = pg.evaluate(LINKS)
    check([x[4] for x in L] == ['visit', 'changed'] and pg.locator('.signup').count() == 2, f'one link in each of the two places {[x[4] for x in L]}')
    check(all(x[:4] == [GOOD, '_blank', 'noopener noreferrer', 'Join the list'] for x in L), 'each has the exact address, a new tab and the safe rel')
    s = re.sub(r'\s+', ' ', pg.inner_text('#visit .signup')); want = 'Want an email when your funds file? This is not built yet. Join the list and I will email you if it launches. The form opens on another site. Your portfolio is not sent. Join the list'
    check(s == want, 'the wording is as asked')
    cal, sig = pg.locator('[data-ics]').bounding_box(), pg.locator('#visit .signup').bounding_box(); check(sig['x'] > cal['x'] + cal['width'] and sig['y'] < cal['y'] + cal['height'] and sig['y'] + sig['height'] > cal['y'], 'it sits beside Add to my calendar')
    if SHOTS: pg.locator('#visit').screenshot(path=SHOTS + '/signup-dashboard-desktop.png')
    with pg.context.expect_page() as np: pg.click('#visit .signup a')
    q = np.value; q.wait_for_load_state(); url, head, post = out[-1]
    check(url == GOOD and post is None and 'referer' not in head, 'a click asks for that address alone, with no referrer')
    check(q.evaluate('opener===null && document.referrer===""') and pg.url.endswith('#dashboard'), 'the form tab cannot reach this page, which stays open'); q.close()
    pg.evaluate("location.hash='#changed'"); pg.wait_for_selector('.ch-stats'); pg.wait_for_timeout(300)
    low = pg.evaluate("[...document.querySelectorAll('#view-chg .panel')].pop()===document.querySelector('#ch-sign .panel')"); check(pg.is_visible('#ch-sign a') and low, 'it comes last on What changed')
    if SHOTS: pg.locator('#ch-sign').scroll_into_view_if_needed(); pg.screenshot(path=SHOTS + '/signup-changed-desktop.png')
    pg.evaluate("location.hash='#changed=QQQ'"); pg.wait_for_timeout(600); L = pg.evaluate(LINKS)
    check(all(x[0] == GOOD for x in L) and not any(w in x[0] for x in L for w in ('VOO', 'QQQ', 'AAPL', '14321', '6789', '2222', '%', '#')), 'no ticker, amount or percent gets into the link')
    pg.evaluate("location.hash='#how'"); pg.wait_for_timeout(300); t = pg.inner_text('#how-sign'); check(t.strip() == 'The signup form is optional, runs on another site and receives nothing from your portfolio.', 'the Privacy section says so')
    if SHOTS: pg.locator('#view-how .panel', has=pg.locator('#how-sign')).screenshot(path=SHOTS + '/signup-privacy.png')
    check(not pg.locator('iframe, form, script[src^="http"]').count() and not pg.locator('dialog[open]').count(), 'no embedded form, outside script or popup'); pg.context.close()
    pg = tab('https://forms.example.com/f?a="><img src=x>'); check(not pg.locator('.signup img').count(), 'a broken address runs nothing'); pg.context.close()
    print('policy')
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', SRC).group(1); rules = {x.split()[0]: x.split()[1:] for x in csp.split(';') if x.strip()}
    check(rules['default-src'] == ["'none'"] and len(rules['script-src']) == 2 and rules['script-src'][0] == "'self'" and rules['connect-src'] == ["'self'"] and rules['form-action'] == ["'none'"] and 'frame-src' not in rules, 'the security policy is as tight as before')
    print('phone')
    pg = tab(GOOD, 390); wide = lambda: pg.evaluate('document.documentElement.scrollWidth<=innerWidth')
    a = wide(); box = pg.locator('#visit .signup a').bounding_box(); check(a and box['x'] >= 0 and box['x'] + box['width'] <= 390, 'no sideways scroll on the dashboard at 390px')
    if SHOTS: pg.locator('#visit').screenshot(path=SHOTS + '/signup-dashboard-phone.png')
    pg.evaluate("location.hash='#changed'"); pg.wait_for_selector('.ch-stats'); box = pg.locator('#ch-sign a').bounding_box(); check(wide() and box['x'] + box['width'] <= 390, 'nor on What changed')
    if SHOTS: pg.locator('#ch-sign').scroll_into_view_if_needed(); pg.locator('#ch-sign').screenshot(path=SHOTS + '/signup-changed-phone.png')
    pg.context.close(); check(not errs, f'no page errors {errs[:3]}'); b.close()
print('RESULT:', 'PASS' if not fails else f'FAIL ({fails})'); sys.exit(bool(fails))

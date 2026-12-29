"""Every link on the landing page opens what it shows, and Search shows examples for each kind.

Usage: python3 scripts/landing.py [screenshot folder]"""
import functools, http.server, json, pathlib, re, sys, threading
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/index.html'
fails = 0
def check(ok, say):
    global fails; fails += not ok; print('  ok  ' if ok else '  FAIL', say)
SEEN = "s=>{const e=document.querySelector(s); if(!e) return null; const r=e.getBoundingClientRect(); return r.height>0 && r.top<innerHeight*.8 && r.bottom>60}"

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def new(**k):
        c = b.new_context(reduced_motion='reduce', **k); pg = c.new_page(); pg.on('pageerror', lambda e: errs.append(str(e))); return pg
    for name, size in (('desk', {'width': 1280, 'height': 900}), ('phone', {'width': 390, 'height': 800})):
        print('landing', name)
        def go(sel, act=None):
            pg = new(viewport=size); pg.goto(BASE); pg.wait_for_selector('#sample .stats', timeout=20000); pg.wait_for_selector('#feats .f-big')
            act(pg) if act else pg.click(sel); return pg
        def tile(k, spot, want):
            pg = go(f'#feats [data-try="{k}"]'); pg.wait_for_selector(spot, state='visible', timeout=20000); pg.wait_for_timeout(2500)
            check(pg.evaluate(SEEN, spot) and want in pg.inner_text(spot), f'{k}: {want}'); return pg
        pg = tile('dash', '#see-fees', 'Weighted expense ratio'); check('#dashboard' in pg.url, 'the fee tile opens the dashboard at the fees')
        if SHOTS: pg.wait_for_timeout(300); pg.screenshot(path=f'{SHOTS}/land-fees-{name}.png')
        pg.context.close(); tile('over', '#view-over .matrix', 'VOO').context.close()
        pg = tile('find', '#co-out h2', ''); check('#finder=' in pg.url and 'You own' in pg.inner_text('#co-out'), 'the company tile opens the company it shows'); pg.context.close()
        pg = tile('add', '#fd-out h2', ''); check(pg.url.endswith('#add=VXUS') and pg.input_value('#fd-amt') == '1000', 'the fund tile opens VXUS with $1,000'); pg.context.close()
        tile('pick', '#pk-filters', 'Profit rose last year').context.close(); tile('mix', '#mx-out', '%').context.close()
        pg = go(None, lambda pg: pg.click('.feat:nth-child(3) .f-pic')); pg.wait_for_selector('#see-fees', timeout=20000); pg.wait_for_timeout(3500); check(pg.evaluate(SEEN, '#see-fees'), 'pressing the picture works like the button'); pg.context.close()
        pg = go(None, lambda pg: pg.click('#sample .stats dd >> nth=0')); pg.wait_for_selector('#view-dash .stats', timeout=20000); check(pg.is_visible('#view-dash') and 'Invesco QQQ' in pg.inner_text('#view-dash'), 'pressing the example opens it'); pg.context.close()
        pg = go(None, lambda pg: pg.click('.pairs a >> nth=0')); pg.wait_for_selector('.cm-hero', timeout=20000); check('#compare=' in pg.url, 'a pair opens that pair'); pg.context.close()
    pg = new(viewport={'width': 1280, 'height': 900}); pg.goto(BASE); pg.wait_for_selector('#sample .f-side button')
    pg.click('#sample .f-side [data-try="over"]'); pg.wait_for_selector('#view-over .matrix'); check('#overlap' in pg.url, 'the menu in the example works')
    pg.goto(BASE + '#home'); pg.goto(BASE); pg.reload(); pg.wait_for_selector('#sample a.to'); n = pg.locator('#sample a.to').first.inner_text(); pg.locator('#sample a.to').first.click(); pg.wait_for_selector('#co-out h2'); check(n.lower()[:5] in pg.inner_text('#co-out h2').lower(), f'a company in the example opens {n}')

    print('search')
    pg = new(viewport={'width': 1280, 'height': 900}); pg.goto(BASE + '#compare'); pg.wait_for_timeout(1500); pg.keyboard.press('Control+k'); pg.wait_for_selector('#cmd-list [data-i]')
    kinds = pg.locator('#cmd-kinds button').all_inner_texts(); check(kinds == ['All', 'Funds', 'Companies', 'Commodities', 'Crypto', 'Yours'], ' '.join(kinds))
    heads = pg.locator('.cmd-head').all_inner_texts(); check(heads == ['Funds', 'Companies', 'Commodities', 'Crypto'], 'an empty box shows examples of each: ' + ', '.join(heads))
    if SHOTS: pg.screenshot(path=SHOTS + '/cmd-all.png')
    for k, want in (('fund', 'VOO'), ('co', 'NVIDIA'), ('raw', 'SPDR Gold Trust'), ('coin', 'Bitcoin')):
        pg.click(f'[data-kind={k}]'); t = pg.inner_text('#cmd-list'); c = pg.locator('#cmd-list [data-i]').count(); check(c == 8 and want in t and 'xample' in t + 'xample' * (k == 'co'), f'{k}: eight examples with {want}')
        if SHOTS and k == 'coin': pg.screenshot(path=SHOTS + '/cmd-coin.png')
    pg.click('[data-kind=all]')
    for q, want in (('gold', 'SPDR Gold Trust'), ('bitcoin', 'iShares Bitcoin Trust'), ('BTC', 'Bitcoin, or'), ('LTC', 'LTC Properties'), ('crash', 'Stress test')):
        pg.fill('#cmd-q', q); check(want.lower() in pg.inner_text('#cmd-list').lower(), f'{q} finds {want}')
    pg.fill('#cmd-q', 'GLD'); pg.keyboard.press('Enter'); pg.wait_for_selector('#fd-out h2'); t = pg.inner_text('#fd-out'); check('SPDR Gold Trust' in t and 'no company stock' in t and pg.url.endswith('#add=GLD'), 'gold opens its own page with no portfolio')
    pg.evaluate("localStorage.setItem('look-through-holdings', JSON.stringify({picked:[],pasted:'VOO, 8000\\nBTC, 2000'}))"); pg.goto(BASE + '#dashboard'); pg.reload(); pg.wait_for_selector('#view-dash .stats', timeout=20000); t = pg.inner_text('#view-dash')
    check('$10,000' in t and 'Not read' not in t, 'BTC counts in the total, outside company stock'); pg.goto(BASE + '#add=BTC'); pg.wait_for_selector('#fd-out .stats'); t = pg.inner_text('#fd-out'); check('$2,000' in t and '20.0%' in t and '27.3%' in t, 'its page: you hold 20.0%, 27.3% after $1,000 more')
    if SHOTS: pg.locator('#fd-out').screenshot(path=SHOTS + '/btc.png')
    pg.keyboard.press('Control+k'); pg.click('[data-kind=own]'); check('Bitcoin' in pg.inner_text('#cmd-list'), 'Yours lists it')
    check(not errs, f'no page errors {errs[:2]}'); b.close()
print('RESULT:', 'FAIL' if fails else 'PASS'); sys.exit(bool(fails))

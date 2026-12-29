"""Typed tickers, the picker, fund types, direct links and the landing comparison.
Usage: python3 scripts/entry.py [screenshot folder]"""
import functools, http.server, json, pathlib, re, sys, threading
from playwright.sync_api import sync_playwright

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
FEES = json.loads((ROOT / 'data/fees.json').read_text())['fees']
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def ctx(w=1280, **k): return b.new_context(viewport={'width': w, 'height': 900}, **k)
    def tab(hash='#dashboard', rows=None, c=None, slow=None, wait=1300):
        pg = (c or ctx()).new_page(); pg.set_default_timeout(9000); pg.on('pageerror', lambda e: errs.append(str(e)))
        if slow: pg.route('**/data/search-index.json', slow)
        if rows: pg.goto(BASE + 'compare/style.css'); pg.evaluate("t=>localStorage.setItem('look-through-holdings',JSON.stringify({picked:[],pasted:t}))", rows)
        pg.goto(BASE + hash); pg.wait_for_timeout(wait); return pg
    res = lambda pg: pg.evaluate("(()=>{var r=__LT__.result();return {co:r.companies.map(c=>c.ticker),p:r.pending.map(x=>[x.ticker,x.value]),t:r.total,sum:r.companies.reduce((a,c)=>a+c.dollars,0)+r.nonEquity+r.noStock+r.throughFunds+r.pending.reduce((a,c)=>a+c.value,0)}})()")

    print('typed tickers')
    pg = tab(rows='VOO, 9000\nAPPL, 1000\nZZZZQ, 500\nBRK.B, 300\nMSFT, 200'); r = res(pg); t = pg.inner_text('.unk')
    check('APPL' not in r['co'] and 'ZZZZQ' not in r['co'] and r['p'] == [['APPL', 1000], ['ZZZZQ', 500]], 'two unknown tickers are not companies')
    check(abs(r['sum'] - r['t']) < .5 and r['t'] == 11000, f"every dollar is still counted once: {r['sum']:.2f} of {r['t']}")
    check('Did you mean AAPL?' in t and t.count('Did you mean') == 1 and 'BRK' not in t, 'a close spelling is offered only when there is one')
    check('do not recognize' in pg.inner_text('.gap-pill'), 'the notice names the problem')
    if SHOTS: pg.screenshot(path=SHOTS + '/e-typo.png')
    h = pg.evaluate("localStorage.getItem('underlay-history')"); check(h and json.loads(h)['p'][''][-1]['x'] == ['APPL', 'ZZZZQ'], 'the saved day marks them as not read')
    pg.click('[data-swap-t=APPL]'); pg.wait_for_timeout(500); r = res(pg); check('AAPL' in r['co'] and 'AAPL, 1000' in pg.evaluate("JSON.parse(localStorage.getItem('look-through-holdings')).pasted"), 'one press corrects the spelling')
    pg.click('[data-vouch=ZZZZQ]'); pg.wait_for_timeout(400); check('ZZZZQ' in res(pg)['co'] and not pg.locator('.unk').count(), 'your word makes it a company')
    pg.reload(); pg.wait_for_timeout(1300); check('ZZZZQ' in res(pg)['co'], 'and is remembered'); pg.context.close()
    pg = tab(rows='VOO, 9000\nMSFT, 200\nTSM, 100\nGLD, 50\n$CASH, 40\nVFIAX, 30\nBF.B, 20\nGOOG, 10'); check(not pg.locator('.unk').count() and not res(pg)['p'], 'real tickers are never questioned'); pg.context.close()
    held = []; pg = tab(rows='VOO, 9000\nAPPL, 1000', slow=lambda x: held.append(x)); check(not pg.evaluate("localStorage.getItem('underlay-history')"), 'no day is saved before the lists arrive')
    held[0].continue_(); pg.wait_for_timeout(1000); check(pg.locator('.unk').count() == 1 and json.loads(pg.evaluate("localStorage.getItem('underlay-history')"))['p'][''][-1]['x'] == ['APPL'], 'late lists still catch the typo'); pg.context.close()
    pg = tab(rows='VOO, 9000\nAPPL, 1000', slow=lambda x: x.abort()); check(not pg.locator('.unk').count(), 'without the lists nothing is called a typo'); pg.context.close()
    pg = tab(rows='APPL, 1000'); check(not res(pg)['co'] and pg.is_visible('.unk'), 'a portfolio of one typo claims no company'); pg.context.close()

    print('the picker')
    pg = tab('#home'); pg.click('#add-btn')
    for q in ('VOO', 'VTI', 'VXUS', 'SPY', 'QQQ'):
        pg.fill('#find', q); pg.wait_for_timeout(60); x = pg.locator('#find-list li').first.inner_text().split('\n'); check(x[0] == q and x[2] == 'ETF', f'{q} comes first, as an ETF')
    pg.fill('#find', 'VFIAX'); check(pg.locator('#find-list li').first.inner_text().split('\n')[::2] == ['VFIAX', 'Mutual fund'], 'VFIAX is a mutual fund')
    pg.fill('#find', 'nvidia'); check('NVDA' in pg.locator('#find-list li').first.inner_text(), 'companies still match'); pg.context.close()

    print('explore')
    c = ctx(); pg = tab('#stocks', c=c); check(pg.is_visible('#view-pick .start') and not pg.is_visible('#pk-filters') and not pg.is_visible('#view-home'), '#stocks with no portfolio asks for one')
    pg.goto(BASE + '#add'); pg.wait_for_timeout(300); check(pg.is_visible('#view-add .start') and not pg.is_visible('#fd-table'), 'so does Explore funds')
    pg.click('#view-add [data-start]'); pg.wait_for_selector('#fd-table li'); check(pg.url.endswith('#add') and not pg.is_visible('#view-add .start'), 'the example fills it'); c.close()
    pg = tab('#add', rows='SCHD, 5000'); pg.wait_for_selector('#fd-table li'); pg.click('#sort-high')
    pg.fill('#fd-q', 'VOO'); chip = pg.locator('#fd-hits [data-k]').first; check(chip.inner_text().startswith('VOO '), 'a search for VOO offers VOO')
    chip.click(); pg.wait_for_timeout(500); t = pg.inner_text('#fd-out'); check('VOO ETF' in re.sub(r'\s+', ' ', t) and 'also VFIAX' in t and f"{FEES['VOO'][0]:.2f}%" in t, "and shows VOO's own fee")
    pg.fill('#fd-q', 'VFIAX'); pg.locator('#fd-hits [data-k]').first.click(); pg.wait_for_timeout(300); t = pg.inner_text('#fd-out'); check(f"{FEES['VFIAX'][0]:.2f}%" in t and 'Mutual fund' in t, "VFIAX shows its own fee")
    n = lambda: int(pg.inner_text('#fd-note').split()[0]); alln = n(); pg.click('[data-kind=ETF]'); e = n(); k1 = set(pg.locator('#fd-table .ftype').all_inner_texts()); pg.click('[data-kind="Mutual fund"]'); m = n(); k2 = set(pg.locator('#fd-table .ftype').all_inner_texts())
    check(k1 == {'ETF'} and k2 == {'Mutual fund'} and max(e, m) < alln <= e + m, f'the filter splits {alln} funds into {e} ETFs and {m} mutual funds, some both')
    if SHOTS: pg.screenshot(path=SHOTS + '/e-funds.png')
    pg.goto(BASE + '#stocks'); pg.wait_for_selector('#pk-list li'); check(pg.input_value('#ex-sector') == 'all', 'stocks start on all sectors'); pg.context.close()
    print('company lookup')
    pg = tab('#finder=TSLA', rows='VOO, 5000'); pg.wait_for_selector('#co-fin .stats'); pg.wait_for_timeout(500); t = pg.inner_text('#co-out'); check('Low risk' not in t and 'P/E' not in t and re.search(r'Liabilities\s+\d+\.\d%', t), 'no verdict, no empty tile, one decimal on liabilities'); pg.context.close()

    print('landing')
    pg = tab('#home', wait=300); pg.wait_for_selector('#h-fact:has-text("share")'); f = pg.inner_text('#h-fact'); t = re.search(r'<title>.*?([\d.]+%)', (ROOT / 'compare/voo-vs-qqq.html').read_text())[1]; check(t in f, f'the headline figure is the one on the comparison page: {t}')
    kids = pg.locator('.home-hero .actions button').all(); check('cta' in kids[0].get_attribute('class') and kids[0].bounding_box()['x'] < kids[1].bounding_box()['x'], 'the main button comes first')
    pg.click('#nav-more'); check(pg.is_visible('#more [href="#stress"]') and not pg.is_visible('#nav-str'), 'Tools opens a list'); pg.keyboard.press('Escape'); check(not pg.is_visible('#more'), 'and Escape closes it')
    top = lambda s: pg.locator(s).first.bounding_box()['y']; check(top('.home-hero h1') < top('#sample') < top('.h-row') < top('#feats') and pg.locator('.pairs').count() == 1, 'one comparison spot, right below the example')
    pg.fill('#h-b', 'schd'); pg.keyboard.press('Enter'); pg.wait_for_selector('.cm-hero'); check(pg.url.endswith('#compare=VOO,SCHD'), 'the comparison opens in one step')
    check(pg.locator('.cm-who .ftype').all_inner_texts() == ['ETF', 'ETF'], 'and labels both funds'); pg.context.close()
    q = tab('#home', c=ctx(375, is_mobile=True)); check(q.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'no sideways scroll on a phone')
    x = q.locator('[data-hcmp]').bounding_box(); check(x['x'] + x['width'] <= 367 and x['height'] < 50, 'the comparison fits a phone')
    q.locator('.h-row').scroll_into_view_if_needed(); q.wait_for_timeout(1200)
    if SHOTS: q.screenshot(path=SHOTS + '/e-phone.png', full_page=True)
    q.context.close(); src = (ROOT / 'index.html').read_text(); check('og:image' in src and (ROOT / 'share.png').read_bytes()[16:24] == (1200).to_bytes(4, 'big') + (630).to_bytes(4, 'big'), 'a share picture of 1200 by 630')
    check(not errs, f'no page errors {errs[:3]}'); b.close()
print('RESULT:', 'PASS' if not fails else f'FAIL ({fails})'); sys.exit(bool(fails))

"""Drive the page over HTTP against the committed pipeline data.

shot.py loads the page from file://, which cannot fetch data/holdings, so it
only ever exercises the uploaded-file path. This serves the repo and types
real tickers, which is the only way to test share-class aliases: typing VTI
must load VTSAX's file and say so, rather than silently reporting the fund
as unresolved or quietly relabelling the holding.

Usage: python3 scripts/served.py
Exits non-zero on any failed expectation, page error or console error.
"""
import functools
import http.server
import json
import pathlib
import re
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright
from folds import unfold

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = 8077

# ticker typed -> (file it must come from, must the page disclose a redirect)
CASES = [
    ('VTI',   'VTSAX', True),    # ETF share class of a fund filed under the mutual fund
    ('VXUS',  'VTIAX', True),
    ('VOO',   'VFIAX', True),
    ('QQQM',  'QQQM',  False),   # holds its own file
    ('BND',   'BND',   False),   # bond fund: valid, holds no company stock
    ('GLD',   'GLD',   False),   # commodity: hand-maintained, no N-PORT filing
]


def main():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(('127.0.0.1', PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    failures, errors, console = [], [], []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={'width': 1100, 'height': 1400})
            pg.on('pageerror', lambda e: errors.append(str(e)))
            pg.on('console', lambda m: console.append(f'{m.type}: {m.text}')
                  if m.type in ('error', 'warning') else None)

            pg.goto(f'http://127.0.0.1:{PORT}/index.html')
            pg.wait_for_timeout(1500)

            # The index must have loaded over HTTP, or every case below is vacuous.
            n = pg.evaluate("() => window.__LT__ ? window.__LT__.indexSize() : 0")
            a = pg.evaluate("() => window.__LT__ ? window.__LT__.aliasCount() : 0")
            print(f'fund index entries loaded: {n}; aliases loaded: {a}')
            if not n:
                failures.append('fund index did not load over HTTP; '
                                'the alias cases below prove nothing')

            for typed, want_file, want_disclosure in CASES:
                series = pg.evaluate(
                    "(t) => window.__LT__.seriesOf(t)", typed)
                ok = series == want_file
                print(f'  {typed:6} -> {series!r:10} expected {want_file!r}'
                      f'  {"ok" if ok else "FAIL"}')
                if not ok:
                    failures.append(f'{typed}: resolved to {series!r}, '
                                    f'expected {want_file!r}')
            b.close()

        # Resolution is only half of it: the page must SAY where the figures
        # came from. A silently relabelled holding is the confident wrong
        # answer this project exists to avoid.
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={'width': 1100, 'height': 1400})
            pg.on('pageerror', lambda e: errors.append(str(e)))
            pg.on('console', lambda m: console.append(f'{m.type}: {m.text}')
                  if m.type in ('error', 'warning') else None)
            pg.goto(f'http://127.0.0.1:{PORT}/index.html')
            pg.wait_for_timeout(1500)
            pg.click('#add-btn')
            pg.click('#paste-toggle')
            # There is no submit button: compute() runs on input.
            pg.fill('#port', 'VTI, 60000\nQQQM, 40000')
            pg.wait_for_timeout(5000)
            body = pg.inner_text('body')

            print('\n--- disclosure ---')
            for must, why in [
                ('VTSAX', 'names the fund the portfolio was filed under'),
                ('another share class of the same fund',
                 'explains why another ticker was read'),
            ]:
                ok = must in body
                print(f'  {"ok  " if ok else "FAIL"} {why}')
                if not ok:
                    failures.append(f'page never says "{must}" after typing VTI')

            # It must not quietly rename the user's holding.
            if 'VTI' not in body:
                failures.append('page dropped the ticker the user typed (VTI)')
                print('  FAIL keeps the ticker the user typed')
            else:
                print('  ok   keeps the ticker the user typed')

            # Sectors are grouped from SEC data, and the page must say so.
            dash = pg.inner_text('#view-dash')
            for must, why in [
                ('not the GICS sectors', 'says these are not GICS sectors'),
                ('Communication Services', 'files Alphabet and Meta under Communication Services'),
            ]:
                ok = must in dash
                print(f'  {"ok  " if ok else "FAIL"} {why}')
                if not ok:
                    failures.append(f'dashboard never says "{must}"')

            # A fund that holds other funds must not turn them into companies.
            # VGSTX holds nine funds. VTTSX, opened since (scripts/target.py), held four and the page called them four
            # companies with a 54.6% largest position and a concentration
            # index of 4,350, one of them a bond fund. It holds thousands of
            # companies in reality, so that was close to the opposite of true.
            print('\n--- a fund of funds is not a set of companies ---')
            pg.fill('#port', 'VGSTX, 100000')
            pg.wait_for_timeout(5000)
            body = pg.inner_text('body')

            for bad, why in [
                ('9 companies', 'does not report the child funds as companies'),
                ('Concentration index 1,9',
                 'does not compute concentration over child funds'),
            ]:
                if bad in body:
                    failures.append(f'VGSTX page still shows "{bad}"')
                    print(f'  FAIL {why}')
                else:
                    print(f'  ok   {why}')

            for must, why in [
                ('held in funds that your funds own', 'reports the weight as a gap'),
                ('Vanguard Windsor II Fund',
                 'names the child funds it could not see through'),
            ]:
                if must in body:
                    print(f'  ok   {why}')
                else:
                    failures.append(f'VGSTX page never says "{must}"')
                    print(f'  FAIL {why}')

            def check(ok, why):
                print(f'  {"ok  " if ok else "FAIL"} {why}')
                if not ok:
                    failures.append(why)

            # American Funds target date filings DO give each child fund a ticker.
            pg.fill('#port', 'AALTX, 100000')
            pg.wait_for_timeout(4000)
            body = pg.inner_text('body')
            check('held in funds that your funds own' in body and 'NEW PERSPECTIVE FUND' in body,
                  'child funds with tickers are a gap too')
            check('RNPGX' not in pg.text_content('#view-over'), 'a child fund with a ticker is not a company')
            kept = pg.evaluate("""() => {
                const f = window.__LT__.fromPipeline({holdings:[
                  {ticker:'ONTEX',name:'Ontex Group NV',pct_value:1},{ticker:'DODEX',name:'Dodge & Cox Emerging Markets Stock Fund',pct_value:2},
                  {ticker:'NVDA',name:'NVIDIA Corp',pct_value:97}]}, 'T');
                return f.equities.map(e => e.ticker).join() + '|' + f.childFunds.length; }""")
            check(kept == 'ONTEX,NVDA|1', 'a company with a fund-shaped ticker stays a company')
            kept = pg.evaluate("""() => {
                const f = window.__LT__.fromPipeline({holdings:[
                  {ticker:'AMZN US',name:'Amazon.com Inc.',pct_value:50},{ticker:null,name:'TRP VALUE FD-Z',pct_value:10},
                  {ticker:null,name:'Fidelity Devonshire Trust',pct_value:10},{ticker:null,name:'SBI Funds Management Pvt. Ltd.',pct_value:10},
                  {ticker:'FNF',name:'Fidelity National Financial Inc',pct_value:20}]}, 'T');
                return f.equities.map(e => e.ticker).join() + '|' + f.childFunds.length; }""")
            check(kept == 'AMZN,SBI FUNDS MANAGEMENT PVT. LTD.,FNF|2', 'short fund names are funds, exchange codes are dropped')

            # A ticker is not a company. The LEI decides, and no LEI means no guess.
            print('\n--- companies are matched by legal ID ---')
            def lei_of(fund, ticker, word):
                rows = json.loads((ROOT / 'data' / 'holdings' / f'{fund}.json').read_text())['holdings']
                return next(h['lei'] for h in rows if h.get('lei') and h.get('ticker') == ticker and word in h['name'].upper())
            linde = lei_of('VFIAX', 'LIN', 'LINDE')
            keys = pg.evaluate("""(linde) => {
                const f = window.__LT__.fromPipeline({holdings:[
                  [null,'LINDE PLC SHS',linde],['SAN','Banco Santander SA',null],['SAN','Sanofi SA',null],
                  ['AIR','AAR Corp',null],['AIR','Airbus SE',null],['T','AT&T Inc',null],
                  ['PRU','Prudential Financial Inc',null],['MRK','Merck & Co Inc',null],['MRK','Merck KGaA',null],
                  ['2330','Taiwan Semiconductor',null],['IBCP','Independent Bank Corp',null],['ZZZZ','Unknown Co','NOTALEI']
                ].map(r => ({ticker:r[0],name:r[1],lei:r[2],pct_value:1}))}, 'T');
                return f.equities.map(e => e.ticker).join('|'); }""", linde)
            check(keys == 'LIN|SAN|SNY|AIR|AIRBUS SE|T|PRU|MRK|MERCK KGAA|TSM|IBCP|ZZZZ', f'same company joined, different ones apart: {keys}')
            pg.fill('#port', 'VOO, 50000\nXLB, 50000')
            pg.wait_for_timeout(4000)
            table = pg.text_content('#view-over')
            check('LINDE PLC</span><span class' not in table and table.upper().count('LINDE') <= 3, 'Linde is one company across VOO and XLB')
            pg.fill('#port', 'BRK.B, 5000\nVOO, 50000')
            pg.wait_for_timeout(3000)
            n = pg.text_content('#view-over').split('Everything you own')[-1].upper().count('BERKSHIRE')
            check(n == 1, f'typed BRK.B joins the Berkshire inside VOO ({n})')

            # Partial case: VNQ holds 140 companies and 14.61% of a sister
            # fund, which was showing up as its third largest company.
            print('\n--- a partly-fund-of-funds keeps its real companies ---')
            pg.fill('#port', 'VNQ, 100000')
            pg.wait_for_timeout(5000)
            body = pg.inner_text('body')
            listed = pg.text_content('#view-over')
            if 'Everything you own' not in listed:
                failures.append('overlap checker has no company list to check')
            if 'Vanguard Real Estate II Index Fund' in listed.split('Everything you own')[-1]:
                failures.append('VNQ still lists its sister fund among companies')
                print('  FAIL sister fund kept out of the company table')
            else:
                print('  ok   sister fund kept out of the company table')
            if 'is held in other funds' in body or 'held in funds that your funds own' in body:
                print('  ok   reports the 14.6% as a gap')
            else:
                failures.append('VNQ page does not report its child-fund weight')
                print('  FAIL reports the 14.6% as a gap')

            # Tabs group the findings, but the hero and the gaps panel must
            # never sit inside one. A gap behind a tab nobody opens is the
            # same as no gap at all.
            print('\n--- pages ---')
            # VGSTX is held, so this portfolio always has a real gap: it is a
            # fund of funds and cannot be unwrapped. The earlier VOO + QQQM
            # portfolio only ever produced a gap because non-equity was being
            # overstated: the page reported $639 of non-equity on $100,000
            # when the holder's actual non-company money was $126, which
            # pushed it over the 0.5% threshold. Once that was fixed the
            # portfolio had no gap and this check lost what it was looking
            # for. A gap check needs a portfolio with a gap that is real.
            pg.fill('#port', 'VOO, 60000\nQQQM, 40000\nVGSTX, 20000')
            pg.wait_for_timeout(6000)

            pg.click('#drawer-close')
            check(not pg.is_visible('#port'), 'Done closes the add panel')
            check(pg.is_visible('#view-dash') and not pg.is_visible('#view-over'),
                  'dashboard is the first page')

            # a sector opens, after several re-renders of the results
            unfold(pg)
            btn = pg.locator('#view-dash button.disclose').first
            btn.click()
            check(btn.get_attribute('aria-expanded') == 'true', 'a sector opens on one click')

            # gaps come before the numbers, on both pages
            order = pg.evaluate(
                "()=>['view-dash','view-over'].map(id=>{var v=document.getElementById(id);"
                "var f=v.querySelector('.gap-pill'), n=v.querySelector('.stats, table');"
                "return !!(f && n && (f.compareDocumentPosition(n)&4));})")
            check(all(order), 'a gap notice sits above the figures on both pages')

            # Every dollar belongs to exactly one of: a company, non-equity,
            # a fund holding no company stock, or money held through another
            # fund. If those do not sum to the portfolio, the page is showing
            # figures it cannot support. This caught non-equity being counted
            # gross while the holder's money is net: a filing's percentages
            # sum to over 100 (VFIAX 100.12, QQQ 100.48, IWR 102.88) because
            # lending collateral sits against a matching payable.
            acct = pg.evaluate(
                "()=>{var r=window.__LT__.result();"
                "var c=r.companies.reduce((a,x)=>a+x.dollars,0);"
                "return {total:r.total, sum:c+r.nonEquity+r.noStock+(r.throughFunds||0)};}")
            off = abs(acct['total'] - acct['sum'])
            check(off < 1.0,
                  f"the figures sum to the portfolio (off by ${off:,.2f})")

            pg.click('#nav-over')
            check(pg.is_visible('#view-over') and not pg.is_visible('#view-dash'),
                  'Overlap checker is its own page')
            check('Where your funds overlap' in pg.inner_text('#view-over'), 'overlap table is there')
            pg.click('#view-over [data-gaps]')
            pg.wait_for_timeout(1500)
            check(pg.is_visible('#gaps') and pg.evaluate('document.getElementById("gaps").getBoundingClientRect().top < innerHeight'),
                  'the gap notice scrolls to what is missing, from the other page too')

            # the list survives a reload, and can be cleared
            pg.reload()
            pg.wait_for_timeout(5000)
            check('Portfolio value' in pg.inner_text('#view-dash'), 'the saved list comes back')
            check(pg.inner_text('#add-btn') == 'Edit portfolio', 'the button says Edit portfolio once there is one')
            pg.click('#add-btn')
            pg.click('#clear')
            check(pg.text_content('#add-btn') == 'Add your portfolio', 'the button goes back when the list is cleared')
            pg.click('#drawer-close')
            pg.reload()
            pg.wait_for_timeout(2000)
            check('See what you actually own' in pg.inner_text('#view-home'), 'Clear forgets the list')

            print('\n--- home and how it works ---')
            check(not pg.is_visible('#nav-over'), 'tabs stay hidden until there is a portfolio')
            check(pg.locator('.top nav #nav-how').count() == 0 and pg.locator('#nav-how').bounding_box()['width'] <= 34, 'How it works is a small button, not a tab')
            cta = pg.locator('#add-btn').bounding_box()
            pg.hover('#nav-how'); pg.wait_for_timeout(400)
            check(pg.locator('#nav-how').bounding_box()['width'] > 120 and pg.locator('#add-btn').bounding_box() == cta, 'it opens on hover and moves nothing else')
            pg.click('#nav-how')
            check(pg.is_visible('#view-how'), 'a click opens its page')
            pg.click('.foot a[href="#how"]')
            pg.wait_for_timeout(500)
            check(pg.is_visible('#view-how') and not pg.is_visible('#out'), 'How it works is its own page')
            pg.go_back()
            pg.wait_for_timeout(500)
            check(pg.is_visible('#view-home') and not pg.is_visible('#view-how'), 'back returns home')
            pg.click('[data-example]:visible')
            pg.wait_for_timeout(5000)
            check('Portfolio value' in pg.inner_text('#view-dash'), 'the example fills the dashboard')
            shown = pg.evaluate("[...document.querySelectorAll('#view-dash .stats dd')].slice(0,3).map(x=>x.textContent)")
            kept = pg.evaluate("localStorage.getItem('look-through-holdings')")
            nav = pg.locator('.top').bounding_box()
            check(nav['width'] < 260 and nav['height'] > 500, 'the app has a sidebar')
            pg.click('#home-link'); pg.wait_for_timeout(400)
            check(pg.is_visible('.home-hero') and not pg.is_visible('#out') and pg.locator('.top').bounding_box()['width'] > 1000, 'the logo opens the landing page')
            check(pg.evaluate("[...document.querySelectorAll('#sample .stats dd')].slice(0,3).map(x=>x.textContent)") == shown, 'its preview shows the figures the dashboard computes')
            pg.reload()                      # a returning visitor, list saved, straight to the landing page
            try: pg.wait_for_selector('#sample .stats', timeout=8000)
            except Exception: pass
            check(pg.locator('#sample .stats').count() == 1 and pg.is_visible('#nav-dash') and '%' in pg.text_content('#h-big'), 'the preview also loads with a saved portfolio')
            pg.click('.home-hero [data-example]'); pg.wait_for_timeout(800)
            check('Not saved' in pg.inner_text('#preview') and pg.evaluate("localStorage.getItem('look-through-holdings')") == kept, 'an example leaves the saved list alone')
            pg.click('#preview-close'); pg.wait_for_timeout(500)
            pg.click('#home-link'); pg.wait_for_timeout(300)
            want = {'over': '#overlap', 'find': '#finder', 'dash': '#dashboard', 'add': '#add', 'pick': '#stocks', 'mix': '#mixes'}
            got = {}
            for k in want:
                pg.click('#home-link'); pg.click(f'[data-try="{k}"]'); pg.wait_for_timeout(150); got[k] = '#' + pg.url.split('#')[-1].split('=')[0]
            check(got == want and not pg.is_visible('#preview'), 'each feature tile opens its tool on your own list')
            pg.click('#home-link'); pg.click('#home-main'); pg.wait_for_timeout(400)
            check(pg.is_visible('#view-dash') and 'Portfolio value' in pg.inner_text('#view-dash'), 'and leads back to the dashboard')
            ring = pg.inner_text('#view-dash .donut')
            check('undefined' not in pg.inner_text('body') and 'Information Technology' in ring, 'sector ring names its sectors')
            check(pg.locator('.treemap .cell').count() > 5 and pg.is_visible('#view-dash .donut'), 'company map and sector ring draw')
            pg.click('#nav-find')
            pg.wait_for_timeout(3000)
            pg.fill('#co-q', 'NVDA')
            pg.click('#co-hits [data-k="NVDA"]')
            found = pg.inner_text('#co-out')
            check('How you own it' in found and 'Funds that hold it' in found and 'NaN' not in found, 'company lookup shows your exposure and holders')
            pg.click('#nav-pick')
            pg.wait_for_timeout(1500)
            check(pg.locator('#pk-list .picks li').count() == 25, 'stock picker lists top stocks')
            pg.select_option('#ex-sector', 'less'); pg.wait_for_timeout(300)
            # the screen: every row must pass the filters shown, checked against the files
            fj = json.loads((ROOT / 'data' / 'fundamentals.json').read_text())
            rows = pg.evaluate("[...document.querySelectorAll('#pk-list [data-k]')].map(b=>[b.dataset.k, b.querySelector('.ticker').textContent])")
            own = pg.evaluate("Object.fromEntries(__LT__.result().companies.map(c=>[c.ticker,c.pct]))")
            less = set(pg.evaluate("[...document.querySelectorAll('#pk-sectors li')].filter(l=>l.textContent.includes('less than')).map(l=>l.querySelector('button').dataset.sector)"))
            def fits(k):
                ni = fj['c'][str(fj['t'][re.sub('[^A-Z0-9]', '', k.split(' + ')[0])])]['ni']
                return own.get(k, 0) < 0.1 and ni[0] > ni[1] and min(ni) >= 0
            check(rows and less and all(fits(k) and s in less for k, s in rows), 'every stock listed passes every filter that is on')
            check('not advice' in pg.inner_text('#pk-note'), 'the list says it is a filter')
            pg.locator('#pk-sectors [data-sector="Utilities"]').click()
            secs = set(pg.evaluate("[...document.querySelectorAll('#pk-list .ticker')].map(e=>e.textContent)"))
            check(secs == {'Utilities'} and pg.input_value('#ex-sector') == 'Utilities', 'a sector click lists that sector')
            pg.select_option('#ex-sector', 'all')
            for f in ('own', 'up', 'clean'): pg.click(f'[data-f="{f}"]')
            check(pg.locator('#pk-list [data-k]').first.get_attribute('data-k') in ('MSFT', 'NVDA', 'AAPL') and pg.inner_text('#pk-title') == 'All stocks', 'with filters off it lists every stock')
            pg.locator('#pk-list [data-k]').first.click()
            pg.fill('#pk-amt', '5000')
            d = pg.inner_text('#pk-detail')
            check('How it fits' in d and 'after adding $5,000' in d and 'Funds with the most of it' in d,
                  'a stock opens with its fit and holders')
            pg.wait_for_selector('#pk-fin .plot', state='attached', timeout=20000)
            d = pg.inner_text('#pk-detail')
            check('Revenue' in d and 'Annual report for the year ended' in d and 'YoY' in d and 'Risk: the company' in d, 'a stock shows its 10-K figures')
            check('Falls 25%' in d and 'not a forecast' in d, 'the fall calculator is labelled as arithmetic')
            check('NaN' not in d and 'undefined' not in d, 'no broken figures in a stock')
            # badges are earned from the figures, never decoration
            def open_stock(q):
                pg.fill('#pk-q', q)
                pg.wait_for_selector(f'#pk-hits [data-k="{q}"]'); pg.locator(f'#pk-hits [data-k="{q}"]').click()
                return pg.inner_text('#pk-detail')
            check('Liabilities' in open_stock('NVDA') and pg.is_visible('#pk-active'), 'NVDA earns Active and shows its liabilities')
            check('Low risk' not in open_stock('JPM'), 'no company gets a risk verdict')
            check('Low risk' not in open_stock('INTC'), 'nor does one with loss years')
            pg.fill('#pk-amt', '$5,000')
            check('adding $5,000' in pg.inner_text('#pk-after'), 'an amount with a dollar sign is read')
            # presets add to the box, Clear empties it, and the own-now split adds up
            pg.click('[data-plus="0"]')
            check(pg.input_value('#pk-amt') == '' and pg.inner_text('#pk-after') == '', 'Clear empties the simulator')
            pg.click('[data-plus="500"]'); pg.click('[data-plus="1000"]')
            check('adding $1,500' in pg.inner_text('#pk-after'), 'preset buttons add up')
            check('S&P 500 fund' in pg.inner_text('#pk-bench'), 'the simulator shows the S&P 500 weight')
            # INTC lost money the year before: no growth figure exists for net income
            check('YoY' not in pg.locator('#pk-fin .chart').nth(1).inner_text(), 'no YoY on a prior-year loss')
            # optional fields: honest when absent, shown when present
            check('P/E' not in pg.inner_text('#pk-fin'), 'no P/E tile when the field is absent')
            split = pg.evaluate("""async()=>{
              var j=await (await fetch('data/fundamentals.json')).json(); var c=j.c[j.t.INTC]; c.pe=21.4; c.fwd_pe=18; return JSON.stringify(j);}""")
            pg.route('**/data/fundamentals.json', lambda r: r.fulfill(body=split, content_type='application/json'))
            pg.reload(); pg.wait_for_timeout(4000)
            open_stock('INTC'); pg.wait_for_selector('#pk-fin .plot')
            check('21.4' in pg.inner_text('#pk-fin') and 'No data' not in pg.inner_text('#pk-fin'), 'P/E lights up when the field is present')
            pg.click('#nav-dash')
            ins = pg.inner_text('#view-dash .insights')
            # fees: worked out here from the file, then compared with the page
            fj = json.loads((ROOT / 'data' / 'fees.json').read_text())['fees']
            mine = pg.evaluate("__LT__.result().fundRows.map(r=>[r.t, r.value])")
            cost = sum(v * fj[t][0] / 100 for t, v in mine); held = sum(v for t, v in mine)
            check(f'{cost / held * 100:.2f}%' in ins and f'${round(cost):,} a year' in ins, f'the blended fee matches the fee file ({cost / held * 100:.2f}%)')
            check(fj['VOO'][0] == 0.03 and fj['VFIAX'][0] == 0.04, 'each share class keeps its own fee')
            check(pg.locator('#view-dash td[data-label="Yearly fee"]').count() == len(mine), 'each fund shows its fee')
            cut = {k: v for k, v in fj.items() if k != mine[0][0]}
            pg.route('**/data/fees.json', lambda r: r.fulfill(body=json.dumps({'fees': cut}), content_type='application/json'))
            pg.reload(); pg.wait_for_timeout(3000)
            check(f'{len(mine) - 1} of {len(mine)} funds have a fee' in pg.inner_text('#view-dash .insights') and
                  'no data' in pg.inner_text('#view-dash'), 'a fund with no fee is left out and counted, not guessed')
            pg.unroute('**/data/fees.json')
            check(pg.locator('#view-dash .bars .badge svg').count() > 0, 'a listed company shows its logo')
            check(pg.evaluate("!document.querySelector('#view-dash .bars .badge svg image') && [...document.scripts].every(x=>!x.src || x.src.startsWith(location.origin))"), 'logos come from this site only')
            check('share' in ins and 'by weight' in ins and 'Top 10 holdings' in ins, 'insights show overlap and concentration')
            unfold(pg)
            cell = pg.locator('.treemap .cell').first
            cell.scroll_into_view_if_needed(); pg.wait_for_timeout(300)   # a scroll closes the tooltip
            cell.hover()
            check(pg.is_visible('#tip') and 'Your dollars' in pg.inner_text('#tip') and 'Via ' in pg.inner_text('#tip'), 'the map tooltip shows dollars and funds')
            pg.unroute('**/data/fundamentals.json')
            pg.click('#nav-pick')
            pg.wait_for_selector('#pk-list .picks li'); pg.locator('#pk-list [data-k]').first.click(); pg.wait_for_selector('#pk-fin .plot')
            # a foreign filer has no 10-K: say so, never borrow another company's
            pg.fill('#pk-q', 'Nestle')
            pg.press('#pk-q', 'Enter')          # Enter takes the first match
            check('No annual report (10-K) was read' in pg.inner_text('#pk-fin') and not pg.is_visible('#pk-active'),
                  'a company without a 10-K shows a gap and no Active pill')
            pg.fill('#pk-q', 'costco')
            check('COST' in pg.inner_text('#pk-hits') and pg.locator('#pk-list .picks li').count() == 25, 'picker search finds a company by name and leaves the list alone')
            # every company leads to its overview, and Back returns to the same place
            pg.click('#nav-dash'); pg.wait_for_timeout(300)
            link = pg.locator('#view-dash .bars a.to').nth(3); want = link.get_attribute('href'); link.scroll_into_view_if_needed(); at = pg.evaluate('scrollY'); link.click(); pg.wait_for_timeout(300)
            check(pg.url.endswith(want) and pg.is_visible('#co-out .stock-head') and pg.evaluate('scrollY') == 0, 'a company name opens its overview')
            pg.go_back(); pg.wait_for_timeout(300)
            check(pg.is_visible('#view-dash') and abs(pg.evaluate('scrollY') - at) < 5, 'and Back returns to the same place')
            pg.locator('.treemap .cell').first.click(); pg.wait_for_selector('#co-fin .plot')
            t = pg.inner_text('#co-out')
            check(all(x in t for x in ('You own', 'How you own it', 'Funds that hold it', 'Annual report for the year ended', 'Risk: the company', 'Falls 25%')) and 'NaN' not in t, 'a map tile opens the overview, with company figures and risk')
            pg.locator('#co-out .bars.funds a.to').first.click(); pg.wait_for_timeout(300)
            check(pg.is_visible('#fd-out .stock-head'), 'a fund name opens the fund')
            # Compare: any funds, no portfolio needed, the same overlap as the page written for that pair
            kept = pg.evaluate("localStorage.getItem('look-through-holdings')")
            pg.click('#nav-cmp'); pg.fill('#cm-a', 'VOO'); pg.press('#cm-a', 'Enter'); pg.fill('#cm-b', 'QQQ'); pg.click('#cm-list-b [data-t="QQQ"]')
            pg.wait_for_selector('.cm-hero')
            page = re.search(r'share <b>(.*?)</b> by weight', (ROOT / 'compare/voo-vs-qqq.html').read_text()).group(1)
            check(page in pg.inner_text('.cm-hero h2') and pg.url.endswith('#compare=VOO,QQQ'), f'Compare agrees with the pair page ({page})')
            check(pg.evaluate("!!(document.querySelector('.cm-gaps').compareDocumentPosition(document.querySelector('.cm-hero'))&4)"), 'gaps sit above the comparison')
            pg.click('#cm-plus'); pg.fill('#cm-q', 'IWR'); pg.press('#cm-q', 'Enter'); pg.wait_for_selector('.cm-pairs')
            check(pg.locator('.cm-pairs button').count() == 3, 'three funds give three pairs')
            pg.click('.cm-on[data-off="IWR"]'); pg.click('#cm-plus'); pg.fill('#cm-q', 'BND'); pg.press('#cm-q', 'Enter'); pg.wait_for_selector('#cm-out .flag')
            check('no company stock' in pg.inner_text('#cm-out .flag') and pg.is_visible('.cm-hero'), 'a bond fund says why it is left out')
            check(pg.evaluate("localStorage.getItem('look-through-holdings')") == kept, 'comparing leaves the saved list alone')
            # Mixes: every figure is worked out again here from the data file
            rj = json.loads((ROOT / 'data' / 'returns.json').read_text())
            fe = json.loads((ROOT / 'data' / 'fees.json').read_text())['fees']
            read = """() => [...document.querySelectorAll('.mix')].map(m => ({n: m.dataset.mix,
                w: [...m.querySelectorAll('.parts li')].map(l => [l.querySelector('.tag').textContent, parseFloat(l.querySelector('b').textContent)]),
                f: [...m.querySelectorAll('.facts dd')].map(d => d.firstChild.textContent.trim()), t: m.innerText}))"""
            def agrees(m):
                yr = [sum(w / 100 * rj['funds'][t]['r'][i] for t, w in m['w']) for i in range(10)]
                g = 1
                for v in yr: g *= 1 + v / 100
                want = [(g ** 0.1 - 1) * 100, min(yr), max(yr)]
                got = [float(x.strip('+%')) for x in m['f'][:3]]
                fee = sum(w / 100 * fe[t][0] for t, w in m['w'])
                return (sum(w for _, w in m['w']) == 100 and all(abs(a - b) < 0.051 for a, b in zip(want, got))
                        and abs(fee - float(m['f'][4].strip('%'))) < 0.0006)
            pg.click('#nav-mix'); pg.wait_for_selector('.mix')
            ms = pg.evaluate(read)
            check([m['n'] for m in ms] == ['40% stocks', '60% stocks', '80% stocks'] and all(map(agrees, ms)), 'three mixes add to 100% and match the return and fee files')
            pg.click('[data-q="goal"][data-v="2"]'); pg.click('[data-q="drop"][data-v="15"]')
            for x in ('Energy', 'Utilities', 'Health Care'): pg.click(f'[data-q="sec"][data-v="{x}"]')
            ms = pg.evaluate(read)
            check(ms[2]['n'] == '100% stocks' and all(map(agrees, ms)) and all(('Fell more than 15%' in m['t']) == (float(m['f'][1].strip('%')) < -15) for m in ms), 'the drop you accept marks the right mixes')
            check(pg.is_disabled('[data-q="sec"][data-v="Materials"]') and len(ms[2]['w']) == 8, 'sectors stop at three and each one is in the mix')
            pg.click('[data-q="fee"][data-v="0.05"]')
            ms = pg.evaluate(read)
            check(all(fe[t][0] <= 0.05 for m in ms for t, _ in m['w']) and all(map(agrees, ms)) and 'Energy' in pg.inner_text('#mx-out .flag'), 'a fee limit holds for every fund and names what it left out')
            pg.fill('#mx-w-large', '1')
            check('Set the total to 100%' in pg.inner_text('#mx-total') and pg.locator('.mix').count() == 3, 'your own mix waits for a total of 100%')
            left = 100 - sum(float(v) for v in pg.evaluate("[...document.querySelectorAll('[data-w]')].map(x=>x.value)")) + 1
            pg.fill('#mx-w-large', str(int(left)))
            ms = pg.evaluate(read)
            check(ms[-1]['n'] == 'Your own' and agrees(ms[-1]), 'your own mix joins the charts and matches the files')
            txt = pg.inner_text('#view-mix').lower()
            check('not advice' in txt and '2008' in txt and not re.search(r'ideal|recommend|best (mix|for you)|suits you', txt), 'the mixes page states its limits and picks no winner')
            for x in ('large', 'mid', 'small', 'intl', 'em'): pg.click(f'[data-q="size"][data-v="{x}"]')
            check('No stock fund' in pg.inner_text('#mx-out') or 'Include at least one' in pg.inner_text('#mx-out'), 'no stocks chosen says so')
            pg.click('#nav-pick')
            pg.click('#view-pick [data-go="add"]')
            pg.wait_for_timeout(1500)
            check(pg.locator('#fd-table li').count() == 25, 'fund table lists by overlap')
            pg.fill('#fd-q', 'AALTX')
            check('No match' in pg.inner_text('#fd-hits'), 'a fund of funds is not offered as 0% shared')
            pg.fill('#fd-q', 'VXUS')
            pg.locator('#fd-hits [data-k]').first.click()
            trial = pg.inner_text('#fd-out')
            now = pg.eval_on_selector('#fd-out .bars li b', 'e=>e.textContent')
            check(now not in ('0.00%', ''), 'sectors now are read from your portfolio')
            check('Shared with you' in trial and 'after adding' in trial.lower(), 'trying a fund compares it')
            pg.reload()
            pg.wait_for_timeout(6000)
            check(pg.is_visible('#view-add'), 'a tool page survives a reload')
            pg.click('#nav-over')
            ov = pg.inner_text('#view-over')
            check('Closest pair' in ov and 'NaN' not in ov and 'undefined' not in ov, 'overlap page leads with its figures')
            check(pg.locator('#view-over .matrix .mc').count() >= 4 and pg.locator('#view-over .bars li').count() > 0,
                  'overlap draws the fund grid and bars')

            b.close()
    finally:
        srv.shutdown()

    print(f'--- page errors: {len(errors)} ---')
    for e in errors:
        print('   ', e)
    print(f'--- console errors/warnings: {len(console)} ---')
    for c in console:
        print('   ', c)

    if failures or errors or console:
        print('\nRESULT: FAIL')
        for f in failures:
            print('  -', f)
        return 1
    print('\nRESULT: PASS - aliases resolve against the committed data')
    return 0


if __name__ == '__main__':
    sys.exit(main())

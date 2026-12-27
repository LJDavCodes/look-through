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
import pathlib
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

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
            # The note sits in a tab panel, so open it before reading.
            pg.get_by_role('tab', name='Sectors').click()
            sectors = pg.inner_text('[role="tabpanel"]:not([hidden])')
            for must, why in [
                ('not the GICS sectors', 'says these are not GICS sectors'),
                ('Communication Services', 'files Alphabet and Meta under Communication Services'),
            ]:
                ok = must in sectors
                print(f'  {"ok  " if ok else "FAIL"} {why}')
                if not ok:
                    failures.append(f'Sectors tab never says "{must}"')
            pg.get_by_role('tab', name='What you own').click()

            # A fund that holds other funds must not turn them into companies.
            # VTTSX held four child funds and the page called them four
            # companies with a 54.6% largest position and a concentration
            # index of 4,350, one of them a bond fund. It holds thousands of
            # companies in reality, so that was close to the opposite of true.
            print('\n--- a fund of funds is not a set of companies ---')
            pg.fill('#port', 'VTTSX, 100000')
            pg.wait_for_timeout(5000)
            body = pg.inner_text('body')

            for bad, why in [
                ('4 companies', 'does not report the child funds as companies'),
                ('Concentration index 4,350',
                 'does not compute concentration over child funds'),
            ]:
                if bad in body:
                    failures.append(f'VTTSX page still shows "{bad}"')
                    print(f'  FAIL {why}')
                else:
                    print(f'  ok   {why}')

            for must, why in [
                ('held in funds that your funds own', 'reports the weight as a gap'),
                ('Vanguard Total International Stock Index Fund',
                 'names the child funds it could not see through'),
            ]:
                if must in body:
                    print(f'  ok   {why}')
                else:
                    failures.append(f'VTTSX page never says "{must}"')
                    print(f'  FAIL {why}')

            # Partial case: VNQ holds 140 companies and 14.61% of a sister
            # fund, which was showing up as its third largest company.
            print('\n--- a partly-fund-of-funds keeps its real companies ---')
            pg.fill('#port', 'VNQ, 100000')
            pg.wait_for_timeout(5000)
            body = pg.inner_text('body')
            if 'Vanguard Real Estate II Index Fund' in body.split('Everything you own')[-1]:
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
            print('\n--- tabs ---')
            pg.fill('#port', 'VOO, 60000\nQQQM, 40000')
            pg.wait_for_timeout(5000)

            labels = pg.eval_on_selector_all('[role="tab"]', 't=>t.map(x=>x.innerText)')
            print(f'  tabs: {labels}')
            if len(labels) < 2:
                failures.append(f'expected a tablist, got {labels}')

            vis = pg.eval_on_selector_all('[role="tabpanel"]', 'p=>p.map(x=>!x.hidden)')
            if sum(1 for v in vis if v) == 1:
                print('  ok   exactly one panel visible')
            else:
                failures.append(f'panels visible: {vis}, expected exactly one')
                print(f'  FAIL exactly one panel visible ({vis})')

            for el, why in [
                ('hero-true', 'hero is not inside a tab'),
                ('gaps', 'gaps panel is not inside a tab'),
            ]:
                inside = pg.evaluate(
                    "(id)=>{var e=document.getElementById(id);"
                    "return !!(e && e.closest('[role=tabpanel]'));}", el)
                if inside:
                    failures.append(f'{el} is inside a tab panel')
                    print(f'  FAIL {why}')
                else:
                    print(f'  ok   {why}')

            # keyboard: a tablist a keyboard user cannot move through is broken
            pg.eval_on_selector_all('[role="tab"]', 't=>t[t.length-1].focus()')
            pg.keyboard.press('ArrowRight')
            pg.wait_for_timeout(300)
            sel = pg.eval_on_selector_all('[role="tab"]',
                                          't=>t.map(x=>x.getAttribute("aria-selected"))')
            if sel and sel[0] == 'true':
                print('  ok   ArrowRight wraps to the first tab')
            else:
                failures.append(f'ArrowRight did not wrap: {sel}')
                print(f'  FAIL ArrowRight wraps to the first tab ({sel})')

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

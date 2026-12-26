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

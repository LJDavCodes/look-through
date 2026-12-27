"""Negative test: supply a file whose ticker matches nothing.
The page must say so loudly, not report success."""
from playwright.sync_api import sync_playwright
ROOT=str(__import__('pathlib').Path(__file__).resolve().parent.parent)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page()
    errs=[]; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(f'file://{ROOT}/index.html'); pg.wait_for_timeout(900)
    # holdings name VOO, but the file supplied is IVV -> must not silently pass
    pg.click('#add-btn')
    pg.click('#paste-toggle')
    pg.fill('#port','VOO, 40000\nCO001, 5000')
    pg.set_input_files('#file', [f'{ROOT}/testfiles/BROAD_holdings.csv'])
    pg.wait_for_timeout(1200)
    pg.wait_for_timeout(900)  # results update as holdings are typed
    out=pg.inner_text('#out')
    print('--- first 700 chars ---'); print(out[:700])
    print('\nCHECK did not match any holding :', 'did not match any holding' in out)
    print('CHECK no false success          :', 'Everything resolved' not in out)
    print('page errors:', len(errs))
    b.close()

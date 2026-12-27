"""Drive the real page in a browser: type holdings, upload real issuer files
through the actual file input, press the button, capture console errors."""
import sys
from playwright.sync_api import sync_playwright

ROOT = str(__import__('pathlib').Path(__file__).resolve().parent.parent)
FILES = [f'{ROOT}/testfiles/{t}_holdings.csv' for t in ('BROAD', 'GROWTH', 'TECH', 'NARROW')]

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={'width': 1100, 'height': 1400})
    errors, console = [], []
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.on('console', lambda m: console.append(f'{m.type}: {m.text}') if m.type in ('error', 'warning') else None)

    pg.goto(f'file://{ROOT}/index.html')
    pg.wait_for_timeout(1200)

    pg.click('#add-btn')

    pg.click('#paste-toggle')

    pg.fill('#port', 'BROAD, 40000\nGROWTH, 25000\nTECH, 12000\nNARROW, 8000\nCO001, 5000')
    pg.set_input_files('#file', FILES)
    pg.wait_for_timeout(1500)

    # results update as holdings are typed; no button to click
    pg.wait_for_timeout(1200)

    out = pg.inner_text('#out')
    print('--- rendered output length:', len(out), 'chars ---')
    print(out[:1400])
    print('\n--- file list shown ---')
    print(pg.inner_text('#filelist')[:500])

    pg.screenshot(path=f'{ROOT}/render.png', full_page=True)

    print('\n--- page errors:', len(errors), '---')
    for e in errors: print('  ', e[:200])
    print('--- console errors/warnings:', len(console), '---')
    for c in console[:10]: print('  ', c[:200])
    b.close()
    sys.exit(1 if errors else 0)

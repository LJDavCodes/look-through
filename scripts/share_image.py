"""Draw share.png, the picture shown when someone posts a link. Figures come from the committed filings.
Usage: python3 scripts/share_image.py"""
import json, pathlib, re
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
page = (ROOT / 'compare/voo-vs-qqq.html').read_text()
share = re.search(r'<title>.*?([\d.]+%)', page)[1]
dates = sorted(json.loads((ROOT / f'data/holdings/{t}.json').read_text())['as_of'] for t in ('VFIAX', 'QQQ'))
month = lambda d: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][int(d[5:7]) - 1] + ' ' + d[:4]
when = month(dates[0]) if month(dates[0]) == month(dates[1]) else f'{month(dates[0])} and {month(dates[1])}'
logo = re.search(r'id="home-link"[^>]*>(<svg.*?</svg>)', (ROOT / 'index.html').read_text(), re.S)[1]
html = f'''<!DOCTYPE html><meta charset="utf-8"><link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&display=block" rel="stylesheet">
<style>*{{margin:0;box-sizing:border-box}}body{{width:1200px;height:630px;background:radial-gradient(70% 90% at 78% 50%,#1a2d52,#0B0F19 70%);color:#E2E8F0;font-family:"IBM Plex Sans",sans-serif;padding:64px 72px;position:relative}}
.b{{display:flex;align-items:center;gap:16px;font-size:34px;font-weight:600}}.b svg{{width:48px;height:48px}}h1{{font-size:76px;line-height:1.05;letter-spacing:-.03em;width:560px;margin-top:84px}}p{{font-size:28px;color:#A6B3C6;margin-top:28px;width:540px;line-height:1.4}}
.v{{position:absolute;right:56px;top:135px}}text{{font-family:"IBM Plex Sans";fill:#E2E8F0;text-anchor:middle}}</style>
<div class="b">{logo}Truefolio</div><h1>See what you actually own.</h1><p>VOO and QQQ share {share} by weight. SEC filings from {when}.</p>
<svg class="v" width="500" height="360" viewBox="0 0 500 360"><circle cx="180" cy="180" r="160" fill="#588CDA" fill-opacity=".3" stroke="#588CDA" stroke-width="3"/><circle cx="320" cy="180" r="160" fill="#8471C4" fill-opacity=".3" stroke="#8471C4" stroke-width="3"/>
<text x="92" y="192" font-size="34" font-weight="600">VOO</text><text x="410" y="192" font-size="34" font-weight="600">QQQ</text><text x="250" y="198" font-size="54" font-weight="700">{share}</text></svg>'''
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={'width': 1200, 'height': 630}); pg.set_content(html); pg.evaluate('document.fonts.ready'); pg.wait_for_timeout(500)
    pg.screenshot(path=str(ROOT / 'share.png')); b.close()
print('share.png:', share, when)

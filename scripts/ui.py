"""Search, dropdowns and loading screens, driven the way a person drives them.
Optional argument: a folder for screenshots."""
import functools, http.server, json, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from folds import unfold

ROOT = Path(__file__).resolve().parent.parent
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
ok = True
def check(good, what):
    global ok; ok = ok and bool(good); print('  ok  ' if good else 'FAIL  ', what)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_port}/index.html'
MINE = 'VOO, 40000\nQQQ, 20000\nSCHD, 15000\nNVDA, 5000\nVXUS, 20000'
ROWS = '#cmd-list [data-i]'

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def watch(pg): pg.on('pageerror', lambda e: errs.append(str(e))); return pg
    def fill(pg):
        pg.goto(BASE + '#dashboard'); pg.wait_for_timeout(500); pg.click('#home-main'); pg.click('#paste-toggle') if not pg.is_visible('#port') else None
        pg.fill('#port', MINE); pg.wait_for_selector('.treemap .cell', state='attached'); pg.click('#drawer-close'); pg.wait_for_timeout(200)
    c = b.new_context(viewport={'width': 1280, 'height': 860}); pg = watch(c.new_page()); fill(pg)
    def hits(q):
        pg.fill('#cmd-q', q); pg.wait_for_timeout(60)
        return [x.split('\n') for x in pg.locator(ROWS).all_inner_texts()]
    def tags(q): hits(q); return pg.locator(ROWS + ' .tag').all_inner_texts()

    print('dashboard top')
    import re
    pg.wait_for_timeout(700)   # the figure counts up for half a second
    f = pg.inner_text('#view-dash .finding'); n = [float(x) for x in re.findall(r'(\d+\.\d+)%', f)]; w = json.loads((ROOT / 'data/holdings/VFIAX.json').read_text())['holdings']; q = json.loads((ROOT / 'data/holdings/QQQ.json').read_text())['holdings']
    nv = lambda l: sum(h['pct_value'] for h in l if h['ticker'] == 'NVDA'); want = 5 + nv(w) * .4 + nv(q) * .2
    check('NVIDIA' in f and abs(n[0] - want) < .006 and n[1] == 5 and abs(n[1] + n[2] - n[0]) < 1e-9, f'the finding adds up: {n[1]} direct and {n[2]} through funds make {n[0]}')
    order = pg.evaluate("[...document.querySelectorAll('#view-dash .stats.lead, #view-dash .finding, #view-dash .jump, #view-dash .part, #view-dash #gaps')].filter(x=>x.offsetHeight).sort((a,b)=>a.getBoundingClientRect().top-b.getBoundingClientRect().top).map(x=>x.id||x.classList[x.classList.length>1&&x.classList[0]==='panel'?1:0])")
    check(order == ['stats', 'finding', 'jump', 'p-new', 'p-own', 'p-risk', 'p-cost', 'p-full', 'gaps'], f'the dashboard runs value, finding, news, holdings, concentration, funds, detail, gaps {order}')
    shut = {'p-new', 'f-split', 'lim-panel', 'f-div', 'p-full'}; state = lambda g: {d.get_attribute('id'): d.get_attribute('open') is not None for d in g.locator('#view-dash details.fold').all()}
    st = state(pg); check(set(st) == shut and not any(st.values()), f'secondary panels start closed on a desktop {st}')
    check(all(pg.is_visible(x) for x in ('#view-dash .stats', '#view-dash .finding', '#p-own .bars', '#p-own .donut', '#p-risk .insights', '#p-cost table')), 'summary, finding, companies, sectors, overlap and fees stay open')
    check(not pg.is_visible('.treemap') and pg.locator('.treemap .cell').count() > 5 and pg.locator('#dv .bars li').count() and '$' in pg.text_content('#gn-mini'), 'closed panels keep their figures in the page')
    check(pg.is_visible('.dv-gap') and 'Not counted' in pg.inner_text('.dv-gap'), 'the dividend gap shows while its panel is closed')
    for x in ('new', 'own', 'risk', 'cost', 'full'):
        pg.click(f'[data-jump={x}]')
        if x in ('new', 'full'): check(pg.get_attribute('#p-' + x, 'open') is not None and pg.locator(f'#p-{x} .panel').first.is_visible(), f'the {x} button opens its closed section')
        pg.wait_for_timeout(700); y = pg.evaluate(f"document.querySelector('#p-{x} h2').getBoundingClientRect().top")
        if not 0 <= y < 300: check(False, f'the {x} button lands at {y}')
    check(pg.is_visible('#view-dash'), 'the jump buttons land on their parts'); pg.evaluate('scrollTo(0,0)')
    st = state(pg); check(all(st.values()), f'a jump opens the panels inside its section {st}'); pg.click('#f-div > summary'); pg.click('#nav-over'); pg.click('#nav-dash'); pg.wait_for_timeout(300); st = state(pg); check(st['p-full'] and not st['f-div'], 'your choice of open and closed is kept')
    pg.focus('#f-div > summary'); pg.keyboard.press('Enter'); check(pg.is_visible('#dv .bars'), 'the keyboard opens a panel')
    check(re.search(r'Data \d+ to \d+ days old', pg.inner_text('#view-dash .stats')) and 'not live' in pg.inner_text('.page-head'), 'the age of the data is at the top')
    s = [float(x.strip('%')) for x in pg.locator('.split-l b').all_inner_texts()]; check(s[1] == 5 and sum(s) <= 100.1, f'direct and through funds {s}')
    print('search everything')
    pg.keyboard.press('/'); check(pg.is_visible('#cmd') and pg.evaluate("document.activeElement.id") == 'cmd-q', 'slash opens it with the cursor in the box')
    pg.keyboard.press('Escape'); check(not pg.is_visible('#cmd'), 'Escape closes it')
    pg.keyboard.press('Control+k'); check(pg.is_visible('#cmd'), 'Ctrl K opens it')
    t = pg.inner_text('#cmd-list'); check('Your funds' in t and 'Your largest companies' in t and 'SPDR Gold Trust' in t and 'Bitcoin' in t, 'before typing it lists your funds, companies and examples of each kind')
    check(tags('nvda')[0] == 'NVDA' and 'You own' in pg.locator(ROWS).first.inner_text(), 'a ticker comes first, with your share')
    check(tags('VTSAX')[0] == 'VTSAX', 'a share class is found by its own ticker')
    check(set(tags('google')) >= {'GOOGL', 'GOOG'}, 'Google finds Alphabet')
    g = hits('growth vanguard'); check(len(g) > 2 and all('VANGUARD' in ' '.join(x).upper() and 'GROWTH' in ' '.join(x).upper() for x in g), 'words match in any order')
    check(tags('nvidea')[0] == 'NVDA' and 'Closest spelling' in pg.inner_text('#cmd-say'), 'a misspelling finds NVIDIA and is called a close spelling')
    check(pg.locator(ROWS + '[aria-selected=true]').count() == 0, 'a close spelling is not chosen for you')
    h = pg.evaluate('location.hash'); pg.press('#cmd-q', 'Enter'); check(pg.is_visible('#cmd') and pg.evaluate('location.hash') == h, 'so Enter alone does nothing')
    check(not hits('qzxjwv') and 'No match' in pg.inner_text('#cmd-say'), 'nonsense finds nothing and says so')
    hits('<img src=x onerror=alert(1)>'); check(pg.locator('#cmd-list img[src="x"]').count() == 0, 'typed markup stays text')
    check(any('Stress test' in x[-1] for x in hits('crash')), 'a page is found by what it does')
    pg.fill('#cmd-q', ''); pg.click('[data-kind=co]'); check(all('Funds' not in x for x in pg.locator('#cmd-list .cmd-head').all_inner_texts()), 'the kinds filter the list')
    check(len(hits('bank')) > 5, 'one kind lists more than five'); pg.click('[data-kind=all]')
    pg.fill('#cmd-q', 'apple'); first = pg.locator(ROWS).first.inner_text(); pg.press('#cmd-q', 'ArrowDown')
    check(pg.locator(ROWS + '[aria-selected=true]').inner_text() != first, 'arrows move'); pg.press('#cmd-q', 'ArrowUp'); pg.press('#cmd-q', 'Enter'); pg.wait_for_timeout(300)
    check(pg.evaluate('location.hash') == '#finder=AAPL' and not pg.is_visible('#cmd'), 'Enter opens the company')
    pg.keyboard.press('Control+k'); check('Recent' in pg.inner_text('#cmd-list') and 'AAPL' in pg.locator(ROWS).first.inner_text(), 'the choice is kept under Recent')
    if SHOTS: pg.wait_for_timeout(300); pg.screenshot(path=SHOTS + '/search.png')
    boxes = pg.evaluate("[...document.querySelectorAll('#cmd-kinds .chip')].every(x=>x.getBoundingClientRect().bottom<=document.getElementById('cmd-kinds').getBoundingClientRect().bottom)"); check(boxes, 'the kind buttons are not cut off')
    pg.evaluate("localStorage.setItem('truefolio-recent','{bad')"); pg.keyboard.press('Escape'); pg.keyboard.press('Control+k'); check('Your funds' in pg.inner_text('#cmd-list'), 'a damaged recent list is ignored'); pg.keyboard.press('Escape')

    print('the other search boxes')
    pg.goto(BASE + '#compare=VOO,QQQ'); pg.wait_for_selector('.cm-hero'); pg.click('#cm-plus'); pg.fill('#cm-q', 'invesco'); pg.wait_for_selector('#cm-hits [data-k]'); pg.press('#cm-q', 'ArrowDown'); check(pg.evaluate("!!document.activeElement.dataset.k"), 'the down arrow walks into the results')
    pg.keyboard.press('ArrowUp'); check(pg.evaluate("document.activeElement.id") == 'cm-q', 'the up arrow walks back')
    pg.fill('#cm-q', 'vangaurd'); check('Closest spelling' in pg.inner_text('#cm-hits'), 'Compare names a close spelling'); n = pg.evaluate('location.hash'); pg.press('#cm-q', 'Enter'); check(pg.evaluate('location.hash') == n, 'and Enter does not add one')
    pg.goto(BASE + '#finder'); pg.wait_for_timeout(700); pg.fill('#co-q', 'nvidea'); check('Closest spelling' in pg.inner_text('#co-hits') and pg.locator('#co-hits [data-k="NVDA"]').count(), 'Company lookup does the same')

    print('dropdowns')
    pg.goto(BASE + '#stress'); pg.wait_for_selector('#str-k0'); before = pg.inner_text('#str-out')
    pg.click('#str-k0'); check(pg.locator('.menu-pop [role=option]').count() == pg.locator('#str-k0 option').count(), 'the menu lists every choice')
    pg.keyboard.type('nvid'); check(pg.locator('.menu-pop [role=option]').count() == 1, 'typing filters a long list')
    if SHOTS: pg.wait_for_timeout(250); pg.screenshot(path=SHOTS + '/dropdown.png')
    pg.keyboard.press('Enter'); check(pg.locator('.menu-pop').count() == 0 and pg.input_value('#str-k0').startswith('co:') and pg.inner_text('#str-out') != before, 'Enter picks it and the figures follow')
    check(pg.evaluate("document.activeElement.id") == 'str-k0', 'the cursor returns to the field')
    v = pg.input_value('#str-k0'); pg.keyboard.press('ArrowDown'); check(pg.locator('.menu-pop').count() == 1, 'the keyboard opens it'); pg.keyboard.press('Escape'); check(pg.locator('.menu-pop').count() == 0 and pg.input_value('#str-k0') == v, 'Escape changes nothing')
    pg.click('#str-k0'); pg.mouse.click(900, 40); check(pg.locator('.menu-pop').count() == 0, 'a click elsewhere closes it')
    pg.goto(BASE + '#stocks'); pg.wait_for_selector('#pk-list .picks li'); pg.click('#ex-sector'); pg.wait_for_timeout(250); check(pg.locator('.menu-pop').count() == 1, 'it stays open after the page scrolls it into view')
    if SHOTS: pg.screenshot(path=SHOTS + '/sector.png')
    pg.locator('.menu-pop [role=option]', has_text='All sectors').click(); check(pg.input_value('#ex-sector') == 'all', 'a click picks')

    print('loading')
    s = watch(c.new_page()); held = []; s.route('**/data/holdings/*.json', lambda r: held.append(r) if 'manifest' not in r.request.url else r.continue_())
    s.goto(BASE + '#dashboard'); s.wait_for_selector('#out .skel'); s.wait_for_timeout(500); t = s.inner_text('#out')
    check('$' not in t and '%' not in t and 'Reading 0 of 4 filings' in t, 'no figures show until every filing is in')
    check(s.evaluate("document.getElementById('bar').className") == 'on', 'the bar runs while files are on the way')
    if SHOTS: s.screenshot(path=SHOTS + '/loading.png')
    held.pop(0).continue_(); s.wait_for_timeout(400); check('Reading 1 of 4' in s.inner_text('#out') and s.locator('.reading .pill.good:visible').count() == 1, 'each filing is counted as it lands')
    held.pop(0).abort(); [r.continue_() for r in held]; s.wait_for_selector('#out .stat, #out .stats'); t = s.inner_text('#out')
    check(s.locator('#out .skel').count() == 0 and '3 of 4' in t.replace('\n', ' '), 'a failed file ends the wait and is named as a gap'); s.wait_for_timeout(700)
    check(s.evaluate("getComputedStyle(document.getElementById('bar')).opacity") == '0', 'the bar goes away'); s.close()
    s = watch(c.new_page()); s.route('**/data/holdings/VFIAX.json', lambda r: None); s.goto(BASE + '#dashboard'); s.wait_for_selector('#out .skel'); s.wait_for_selector('#out .stats', timeout=20000)
    check('3 of 4' in s.inner_text('#out').replace('\n', ' '), 'a file that never answers does not hold the page for ever'); s.close(); c.close()

    print('phone and reduced motion')
    m = b.new_context(viewport={'width': 390, 'height': 800}, has_touch=True, is_mobile=True, reduced_motion='reduce'); q = watch(m.new_page()); fill(q)
    st = state(q); check(set(st) == shut and not any(st.values()), 'secondary panels start closed on a phone')
    e = watch(b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True, reduced_motion='reduce').new_page()); e.goto(BASE); e.wait_for_selector('#sample .stats'); e.locator('#view-home [data-example]').first.click(); e.wait_for_timeout(2500); tall = e.evaluate('document.documentElement.scrollHeight')
    check(e.is_visible('#view-dash .stats') and 3000 < tall < 6000, f'the example dashboard is {tall:,}px tall on a phone'); e.close()
    q.evaluate("localStorage.setItem('look-through-holdings',JSON.stringify({picked:[],pasted:'VOO, 5000\\nVGSTX, 3000\\nAPPL, 900\\nVXUS, 900'}))"); q.reload(); q.wait_for_timeout(1500)
    y = lambda s: q.evaluate("s=>{const e=document.querySelector(s);return e&&e.offsetHeight?Math.round(e.getBoundingClientRect().top+scrollY):null}", s); g, u, s1 = y('#view-dash .gap-pill'), y('#view-dash .unk'), y('#view-dash .stats')
    check(g and u and g < s1 and u < s1 and q.is_visible('.dv-gap') and re.search(r'Gains cover \$[\d,]+ of \$', q.inner_text('#p-new > summary')) and re.search(r'compared for \d of \d funds', q.inner_text('#p-new > summary')) and not q.locator('details.fold[open]').count(), f'with every panel closed the gap notices sit above the numbers ({g}, {u}, then {s1})')
    q.click('.gap-pill button, button.gap-pill'); q.wait_for_timeout(300); check(q.is_visible('#gaps'), 'and lead to the details'); q.evaluate('scrollTo(0,0)')
    q.tap('#cmd-btn'); q.wait_for_timeout(150); check(q.is_visible('#cmd'), 'the search button works by touch')
    check(q.evaluate("(()=>{const r=document.getElementById('cmd').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight})()"), 'the panel fits the screen')
    check(q.evaluate("getComputedStyle(document.getElementById('cmd')).animationName") == 'none', 'no motion when the device asks for none')
    if SHOTS: q.screenshot(path=SHOTS + '/phone.png')
    q.tap('#cmd-x'); q.goto(BASE + '#stress'); q.wait_for_selector('#str-k0'); q.tap('#str-k0'); q.wait_for_timeout(150); check(q.locator('.menu-pop').count() == 0, 'a phone keeps its own picker')
    check(q.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'no sideways scroll')
    for w in (320, 344, 360, 375, 390):
        for rows in ('', 'VOO, 1000'):
            h = watch(b.new_context(viewport={'width': w, 'height': 800}, has_touch=True, is_mobile=True).new_page()); h.goto(BASE.replace('index.html', 'compare/style.css'))
            if rows: h.evaluate("t=>localStorage.setItem('look-through-holdings',JSON.stringify({picked:[],pasted:t}))", rows)
            bad = []
            for tab in ('#home', '#finder=NVDA', '#dashboard'):
                h.goto(BASE + tab); h.wait_for_timeout(350); r = h.evaluate("(()=>{const r=document.getElementById('add-btn').getBoundingClientRect(),q=document.querySelector('.top .brand').getBoundingClientRect();return [r.right,r.height,q.left,document.documentElement.scrollWidth]})()")
                if r[0] > w - 12 or r[1] > 48 or r[2] < 0 or r[3] > w: bad.append((tab, r))
            check(not bad, f'the header fits {w}px, {"with" if rows else "without"} a portfolio {bad}'); h.context.close()
    check(not errs, f'no page errors {errs[:3]}'); b.close()
print('RESULT:', 'PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)

"""The Mixes page: ages, monthly money, drift and saved answers.
Every figure is worked out again here from returns.json. Optional argument: a folder for screenshots."""
import functools, http.server, json, re, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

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
R = {t: f['r'] for t, f in json.loads((ROOT / 'data/returns.json').read_text())['funds'].items()}

def run(w, amt, a, n, yearly=0, drift=False):
    """Holding by holding. Half a year's money is treated as invested for the whole year."""
    v = {t: amt * p / 100 for t, p in w}
    for i in range(a, a + n):
        tot = sum(v.values())
        if tot <= 0: return 0
        share = {t: v[t] / tot for t in v} if yearly < 0 else {t: p / 100 for t, p in w}
        v = {t: v[t] * (1 + R[t][i] / 100) + yearly * share[t] + yearly * share[t] / 2 * R[t][i] / 100 for t in v}
        tot = sum(v.values())
        if tot <= 0: return 0
        if not drift: v = {t: tot * p / 100 for t, p in w}
    return sum(v.values())
def waits(w, drift):
    g = [run(w, 100, 0, n, 0, drift) for n in range(11)]; best = 0; i = 0
    while i < 10:
        back = next((j for j in range(i + 1, 11) if g[j] >= g[i]), None)
        if back is None: best = max(best, 10 - i); break
        if back - i > 1: best = max(best, back - i)
        i = back
    return best
READ = """() => { const rows=[...document.querySelectorAll('.mx-table tbody tr')];
  return [...document.querySelectorAll('.mix')].map((m,i)=>({n:m.dataset.mix, w:[...m.querySelectorAll('.parts li')].map(l=>[l.querySelector('.tag').textContent,parseFloat(l.querySelector('b').textContent)]),
    c:[...rows[i].children].map(d=>d.innerText)}))}"""
cash = lambda t: [float(x.replace(',', '')) for x in re.findall(r'\$([\d,]+)', t)]

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def new(**k):
        g = b.new_context(viewport={'width': 1280, 'height': 900}, **k).new_page(); g.on('pageerror', lambda e: errs.append(str(e))); return g
    pg = new(); pg.goto(BASE + '#mixes'); pg.wait_for_selector('.mix')
    def right(amt, span, yearly=0, drift=False):
        for m in pg.evaluate(READ):
            ends = [run(m['w'], amt, a, span, yearly, drift) for a in range(11 - span)]
            line = [run(m['w'], 100, 0, n, 0, drift) for n in range(11)]; worst = min(line[i + 1] / line[i] - 1 for i in range(10))
            got = cash(m['c'][3].split('\n')[0]); lo, hi = got[0], got[-1]
            bad = sum(1 for e in ends if (e <= 0 if yearly < 0 else e < amt + yearly * span - 0.005))
            c1 = cash(m['c'][1])[0] if worst < 0 else 0
            if abs(lo - min(ends)) > 1 or abs(hi - max(ends)) > 1 or abs(c1 + min(0, worst) * amt) > 1 or not m['c'][4].startswith(f'{bad} of {11 - span}') or int((re.match(r'\d+', m['c'][2]) or [0])[0]) != waits(m['w'], drift):
                print('      ', m, min(ends), max(ends), worst * amt, bad, waits(m['w'], drift)); return False
        return True
    names = lambda: [m['n'] for m in pg.evaluate(READ)]
    check(names() == ['40% stocks', '60% stocks', '80% stocks'] and right(10000, 5), 'with no answers: the same three mixes, and the table is right')
    pg.fill('#mx-age', '35'); check(names() == ['65% stocks', '75% stocks', '85% stocks'], 'age 35 brings up 100, 110 and 120 minus age')
    t = pg.inner_text('.mx-sum'); check('disagree by 20 points' in t and 'none of them knows' in t, 'and says the rules disagree')
    pg.fill('#mx-need', '65'); t = pg.inner_text('.mx-sum'); check('in 30 years' in t and 'stop at ten' in t and right(10000, 10), 'thirty years away stops at the ten in the record')
    pg.fill('#mx-need', '38'); check('After 3 years' in pg.inner_text('.mx-sum') and right(10000, 3), 'three years away uses every three-year stretch')
    pg.fill('#mx-need', '30'); check('comes after your age now' in pg.inner_text('#mx-out'), 'an earlier age is refused')
    pg.click('[data-q=yrs][data-v="5"]'); check(pg.input_value('#mx-need') == '', 'picking years clears the age')
    pg.click('[data-q=flow][data-v="1"]'); check('Enter an amount' in pg.inner_text('#mx-out') and pg.evaluate("document.activeElement.id") == 'mx-month', 'adding money asks how much')
    pg.fill('#mx-month', '500'); check(right(10000, 5, 6000) and '$40,000 put in' in pg.inner_text('.mx-sum'), 'money added each month')
    if SHOTS: pg.screenshot(path=SHOTS + '/mix-desk.png', full_page=True)
    pg.click('[data-q=hold][data-v=drift]'); check(right(10000, 5, 6000, True) and 'Stocks by the end' in pg.inner_text('.mix >> nth=0'), 'left alone each January')
    pg.click('[data-q=flow][data-v="-1"]'); pg.fill('#mx-month', '100'); check(right(10000, 5, -1200, True), 'money taken out, left alone')
    pg.click('[data-q=hold][data-v=reset]'); check(right(10000, 5, -1200), 'money taken out, reset each January')
    pg.fill('#mx-month', '400'); check(right(10000, 5, -4800) and '6 of 6' in pg.inner_text('.mx-table'), 'money that runs out is counted')
    pg.click('[data-q=yrs][data-v="1"]'); check(right(10000, 1, -4800), 'one year'); pg.click('[data-q=goal][data-v="2"]'); check(names()[2] == '100% stocks' and right(10000, 1, -4800), 'you can turn the age rules off')
    pg.fill('#mx-age', '36'); check(names()[2] == '100% stocks', 'a mix you chose stays when the age changes')
    for v in ('17', '101', '35.5', 'abc'): pg.fill('#mx-age', v); check('Ages run from 18 to 100' in pg.inner_text('#mx-out'), f'age {v} is refused')
    pg.click('[data-q=goal][data-v="3"]')
    for v in ('18', '100'): pg.fill('#mx-age', v); check(right(10000, 1, -4800) and all(sum(x for _, x in m['w']) == 100 for m in pg.evaluate(READ)), f'age {v} works')
    pg.reload(); pg.wait_for_selector('.mix'); check(pg.input_value('#mx-age') == '100' and pg.input_value('#mx-month') == '400' and names() == ['0% stocks', '10% stocks', '20% stocks'], 'answers come back after a reload')
    txt = pg.inner_text('#view-mix').lower(); check('not advice' in txt and '2008' in txt and not re.search(r'ideal|recommend|best (mix|for you)|suits you|you should|right for you|likely', txt), 'no mix is called the right one')
    pg.click('#mx-clear'); check(names()[0] == '40% stocks' and pg.input_value('#mx-age') == '' and pg.evaluate("localStorage.getItem('truefolio-mix')") is None, 'Clear answers removes them from the browser')
    pg.evaluate("""localStorage.setItem('truefolio-mix', '{"a":{"goal":"<b>","size":["zz"],"yrs":"99","sec":7},"b":{"mx-age":"<img src=x>"}}')"""); pg.reload(); pg.wait_for_selector('#mx-out .flag'); check(not pg.locator('#view-mix img').count(), 'damaged saved answers do no harm'); pg.evaluate("localStorage.removeItem('truefolio-mix')")
    check(not pg.is_visible('#mx-use') and not pg.is_visible('#mx-mine'), 'nothing about a portfolio before there is one')
    pg.evaluate("localStorage.setItem('look-through-holdings', JSON.stringify({picked:[{t:'VOO',n:'VOO',k:'fund',v:'30000'},{t:'BND',n:'BND',k:'fund',v:'10000'}],pasted:''}))")
    pg.reload(); pg.wait_for_selector('.mix'); pg.wait_for_timeout(1200); pg.goto(BASE + '#dashboard'); pg.wait_for_timeout(300); pg.goto(BASE + '#mixes'); pg.wait_for_timeout(300)
    if pg.is_visible('#mx-use'):
        pg.click('#mx-use'); check(pg.input_value('#mx-amt') == '40000', 'your portfolio value fills the amount'); pg.click('[data-q=mine][data-v="1"]')
        n = names()[-1]; check(re.match(r'Your stock share, 7[45]%', n) and right(40000, 5), f'your own stock share joins the mixes ({n})')
    else: check(False, 'the portfolio was not picked up')
    pg.click('#mx-clear'); pg.click('[data-q=bond][data-v=none]')
    parts = pg.inner_text('.mix .parts')
    check(pg.locator('.mix').count() == 1 and '100% stocks' in pg.inner_text('.mix h2') and 'onds' not in parts, 'no bonds leaves one mix, all in stocks')
    check(sum(int(x) for x in re.findall(r'(\d+)%', parts)) == 100, 'its parts add up to 100%')
    check(not pg.is_visible('#mx-goal') and 'onds' not in pg.inner_text('#mx-rows'), 'the stock-share question and the bond row go away')
    pg.reload(); pg.wait_for_selector('.mix'); check(pg.locator('.mix').count() == 1, 'None is kept after a reload')
    pg.click('[data-q=bond][data-v=bond]'); check(pg.locator('.mix').count() == 3 and pg.is_visible('#mx-goal'), 'bonds come back'); pg.click('#mx-clear')
    q = b.new_context(viewport={'width': 390, 'height': 800}, has_touch=True, is_mobile=True).new_page(); q.on('pageerror', lambda e: errs.append(str(e))); q.goto(BASE + '#mixes'); q.wait_for_selector('.mix'); q.fill('#mx-age', '58'); q.fill('#mx-need', '65')
    check(q.evaluate('document.documentElement.scrollWidth<=innerWidth'), 'no sideways scroll on a phone')
    if SHOTS: q.locator('.mx-sum').screenshot(path=SHOTS + '/mix-phone.png')
    check(not errs, f'no page errors {errs[:3]}'); b.close()
print('RESULT:', 'PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)

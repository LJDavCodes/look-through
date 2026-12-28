"""Checks the static comparison pages against the committed holdings files.

    python3 scripts/check_pages.py            three pages picked at random, every figure printed
    python3 scripts/check_pages.py --all      every page, one summary
    python3 scripts/check_pages.py --seed 7   repeat a random pick
    python3 scripts/check_pages.py --all --rough   what the monthly run uses: fails on a gross error only

Written separately from the generator on purpose. It never runs the page's
script. It groups rows into companies its own way, from the raw filing rows: the
same legal ID (LEI); the same ticker, unless the IDs or the names say otherwise;
a pair on the hand-kept share-class list; or one whole legal
name, unless two tickers carry it. It then
reads the numbers a visitor sees in the HTML and compares them.
"""
import glob, html, json, random, re, sys
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
ALIAS = json.loads((ROOT / 'pipeline/series_aliases.json').read_text())
STOP = set('INC CORP CO LTD PLC THE HOLDINGS HOLDING GROUP COMPANY CORPORATION INCORPORATED LLC NV SA AG AND NEW CLASS COM TRUST LIMITED INTERNATIONAL DE'.split())
FUNDISH = re.compile(r'\b(fund|etf|portfolio|ishares|vanguard|schwab|spdr|investment trust|street trust|series trust|fds?|funds)\b', re.I)

CLASSES = {t: n for n, g in enumerate(re.findall(r'\[([^\[\]]*)\]', (ROOT / 'data/share-classes.js').read_text())) for t in re.findall(r'"([^"]+)"', g)}

# Looked up by hand: one company under two tickers or two legal IDs.
CLASSES.update({'FWONA': 'liberty media', 'FWONK': 'liberty media', 'GLIBA': 'liberty capital', 'GLIBK': 'liberty capital',
                'HDFCB': 'hdfc bank', 'HDB': 'hdfc bank'})
ONE_ID = {'529900X2VMAQT2PE0V24': '213800YOEO5OQ72G2R82',          # Rio Tinto Ltd and Rio Tinto PLC
          'SS1TRMSN6BRNMOREEV51': '529900HVXOTLY61GL030',
          'F174K6FB0TWGSP17QZ32': '549300PKSLI6PT0ULL72'}          # above: Flagstar Bank and Flagstar Financial, both FLG. This line: Clarus, both CLAR
NO_ID = {'HDFCB': '335800ZQ6I4E2JXENC50', 'HDB': '335800ZQ6I4E2JXENC50', 'AMRX': '549300VV176ZO5WQHZ61',          # rows filed without an ID: HDFC Bank,
         'APTV': '254900HTTDFIJZ32GX53', 'DFDV': '25490034ZLUY8NYVGU64'}          # Amneal, Aptiv, and DeFi Development, once Janover

def norm(n):
    return ''.join(w for w in re.split(r'[^A-Z0-9]+', re.sub(r"[&.']", '', (n or '').upper())) if w and w not in STOP or w == 'NEW')
# Looked up by hand: other filings give this whole name together with this legal ID.
NAMED = {'TOHOCOLTD': '3H185', 'FUJICORP': 'BSX66', 'NIBHOLDINGSLTD': 'MJC07', 'VUSIONSA': '9M549', 'HEIWAHOLDINGSINC': 'U7W19'}
def whole(n):
    n = re.sub(r"[&.']", '', (n or '').upper())
    for a, b in (('CORPORATION', 'CORP'), ('LIMITED', 'LTD'), ('COMPANY', 'CO'), ('INCORPORATED', 'INC'), ('THE', ''), ('AND', '')):
        n = re.sub(rf'(?<![A-Z0-9]){a}(?![A-Z0-9])', b, n)
    return re.sub(r'[^A-Z0-9]', '', n)
def tick(t):
    return re.sub(r' U[SW]$', '', (t or '').strip().upper())
def load(t):
    p = ROOT / f'data/holdings/{t}.json'
    if not p.exists(): p = ROOT / f'data/holdings/{ALIAS[t]}.json'
    return json.loads(p.read_text())

def companies(files):
    """Union rows across both funds into companies. Returns {id: [weight per fund]}, row to id, child weight."""
    parent, full = {}, {}
    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    rows, info, child, spelled = [], [], [0, 0], {}
    for i, j in enumerate(files):
        for n, h in enumerate(j['holdings']):
            w, t, name, lei = h.get('pct_value') or 0, tick(h.get('ticker')), h.get('name') or '', ONE_ID.get(h.get('lei'), h.get('lei')) or NO_ID.get(tick(h.get('ticker')))
            if re.search(r'\betfs?\b', name, re.I) or not t and FUNDISH.search(name) and 'funds management' not in name.lower() and 'funds trust' not in name.lower():
                child[i] += w; continue
            me = ('row', i, n); find(me)
            if lei: parent[find(me)] = find(('lei', lei))
            rows.append((me, i, w, t, name)); info.append((me, t, norm(name), lei)); full[me] = name
    for key in (1, 2):                                   # by ticker, then by the published list of share-class pairs
        groups = {}
        for x in info:
            if x[1] and (key == 1 or x[1] in CLASSES): groups.setdefault(x[key] if key == 1 else CLASSES.get(x[1]), []).append(x)
        for g in groups.values():
            for a in range(len(g)):
                for b in range(a):
                    n = min(len(g[a][2]), len(g[b][2]), 10); same = g[a][2] == g[b][2] or n > 4 and g[a][2][:n] == g[b][2][:n]
                    clash = g[a][3] and g[b][3] and g[a][3] != g[b][3]
                    # one ticker, two names: a rename when neither row has an ID, else a reused ticker
                    if key == 2 or (g[a][2] == g[b][2] if clash else same or not (g[a][3] or g[b][3]) or 'NEWCO' in g[a][2] + g[b][2] or 'NEWISSUER' in g[a][2] + g[b][2]): parent[find(g[a][0])] = find(g[b][0])
    # One whole legal name is one company, unless two different tickers carry it.
    for me, t, _, lei in info:
        spelled.setdefault(whole(full[me]), []).append((me, lei, t))
    for g in spelled.values():
        if len({t for _, _, t in g if t and not re.fullmatch(r'\d{6,}[A-Z]+', t)}) > 1: g = [x for x in g if not x[1] and not x[2]]
        for x in g[1:]: parent[find(x[0])] = find(g[0][0])
    for name, tail in NAMED.items():
        g = [m for m, lei, t in spelled.get(name, []) if not lei and not t] + [m for m, _, _, lei in info if lei and lei.endswith(tail)]
        for m in g[1:]: parent[find(m)] = find(g[0])
    out, seen = {}, {}
    for me, i, w, t, name in rows:
        k = find(me); out.setdefault(k, [0, 0]); out[k][i] += w
        seen.setdefault(k, [set(), set()])[i].add((t, norm(name)))
    return out, seen, child

def text(s): return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()
def num(s): return 0.0 if 'under' in s else float(re.sub(r'[^0-9.]', '', s))
def table(block):
    out = []
    for r in re.findall(r'<tr>(.*?)</tr>', block.split('<tbody>')[1].split('</tbody>')[0]) if '<tbody>' in block else []:
        c = re.findall(r'<td[^>]*>(.*?)</td>', r)
        out.append((text(re.search(r'<b>(.*?)</b>', c[0]).group(1)), text(re.search(r'<span>(.*?)</span>', c[0]).group(1)), [text(x) for x in c[1:]]))
    return out

def check(path, show):
    s = Path(path).read_text(); A, B = re.search(r'<h1>(\S+) and (\S+) overlap</h1>', s).groups()
    fa, fb = load(A), load(B); comp, seen, child = companies([fa, fb])
    both = {k: v for k, v in comp.items() if all(seen[k][i] for i in (0, 1))}
    only = [{k: v for k, v in comp.items() if not seen[k][1 - i]} for i in (0, 1)]
    tot = [sum(v[i] for v in comp.values()) for i in (0, 1)]
    ov = sum(min(v[0] / tot[0], v[1] / tot[1]) for v in both.values()) * 100
    res = []
    def cmp(what, page, want, tol):
        if ROUGH: tol = max(tol, 0.5, 0 if '%' in what or 'weight' in what else want * .01 + 3)
        ok = abs(page - want) <= tol; res.append((ok, what))
        if show or not ok: print(f"  {'ok  ' if ok else 'DIFF'} {what:<44} page {page:>10,.2f}   filings {want:>10,.2f}")
    dd = lambda label: re.search(rf'<dt>{label}</dt><dd>([\d,]+)</dd><dd class="say">(.*?)</dd>', s)
    cmp('overlap %', num(re.search(r'share <b>(.*?)</b> by weight', s).group(1)), ov, .051)
    m = dd('In both funds'); share = re.findall(r'(under [\d.]+|[\d.]+)%', m.group(2))
    cmp('companies in both', num(m.group(1)), len(both), 0)
    for i, t in ((0, A), (1, B)):
        cmp(f'weight of shared companies in {t}', num(share[i]), sum(v[i] for v in both.values()), .051)
        cmp(f'companies only in {t}', num(dd(f'Only in {t}').group(1)), len(only[i]), 0)
        sec = s.split(f'<h2>Only in {t}</h2>')[1].split('</section>')[0]
        cmp(f'weight only in {t}', num(re.findall(r'<b>(.*?)</b>', sec)[1]), sum(v[i] for v in only[i].values()), .051)
        best = sorted((v[i] for v in only[i].values()), reverse=True); rows = table(sec)
        worst = max([abs(num(r[2][0]) - best[n] if n < len(best) else 99) for n, r in enumerate(rows)] or [0])
        cmp(f'{len(rows)} largest only in {t}, widest gap', worst, 0, .0051)
        j = (fa, fb)[i]; li = [x for x in re.findall(r'<li><b>(.*?)</li>', s.split('<h2>Filing details</h2>')[1]) if x.startswith(t + '</b>')][0]
        n = [num(x) for x in re.findall(r'<b>([\d,]+)</b>', li)]
        cmp(f'positions read in {t}', n[0], len(j['holdings']) + j['non_equity']['count'], 0)
        d = date.fromisoformat(j['as_of']); f = date.fromisoformat(j['filed']); fmt = lambda x: f'{x:%b} {x.day}, {x.year}'
        ok = f"as of <b>{fmt(d)}</b>, filed {fmt(f)}" in li; res.append((ok, f'dates {t}'))
        if show or not ok: print(f"  {'ok  ' if ok else 'DIFF'} dates of {t:<35} {fmt(d)}, filed {fmt(f)}")
        rest = 100 - tot[i] - child[i]; ok = (f'of {t} is not company stock' in s) == (rest > .5); res.append((ok, f'gap notice {t}'))
        if show or not ok: print(f"  {'ok  ' if ok else 'DIFF'} gap notice for {t}: {rest:.2f}% is not company stock")
    top = sorted(both.values(), key=lambda v: -(v[0] + v[1])); rows = table(s.split('<h2>Largest companies in both</h2>')[1].split('</section>')[0])
    for i, t in ((0, A), (1, B)):
        # rows tie at two decimals now and then, so compare the row's two shares added together
        worst = max([abs(sum(num(x) for x in r[2]) - sum(top[n]) if n < len(top) else 99) for n, r in enumerate(rows)] or [0])
    cmp(f'{len(rows)} largest shared rows, widest gap', worst, 0, .0101)
    ok = (fa['as_of'] != fb['as_of']) == ('apart.</strong>' in s); res.append((ok, 'date notice'))
    if show or not ok: print(f"  {'ok  ' if ok else 'DIFF'} date notice shown only when the dates differ")
    return f'{A}/{B}', res, ov

ROUGH = '--rough' in sys.argv      # the monthly run: new filings bring new one-offs, so catch only a gross error
pages = sorted(p for p in glob.glob(str(ROOT / 'compare/*-vs-*.html')))
arg = sys.argv[1:]; everything = '--all' in arg
seed = int(arg[arg.index('--seed') + 1]) if '--seed' in arg else random.randrange(10000)
pick = pages if everything else random.Random(seed).sample(pages, 3)
if not everything: print('seed', seed)
bad = n = 0
for p in pick:
    if not everything: print(Path(p).name)
    name, res, ov = check(p, not everything)
    miss = [w for ok, w in res if not ok]; n += len(res); bad += len(miss)
    if miss and everything: print('  on', name)
print(f'{len(pick)} pages, {n} checks, {bad} differences'); print('RESULT:', 'PASS' if not bad else 'FAIL'); sys.exit(bool(bad))

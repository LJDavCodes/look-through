"""Can a fund-of-funds actually be unwrapped with the coverage we have?

Count of resolvable children says little; weight is what matters. A parent
whose unresolvable children are all tiny can be unwrapped honestly. One whose
missing children carry half its value cannot, and showing a partial unwrap as
though it were complete is the confident wrong answer this project is built to
avoid.

Prints a summary only.
"""
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parent / 'data' / 'holdings'
universe = set(json.load(open(D / 'manifest.json'))['funds'])
alias = json.load(open(HERE / 'series_aliases.json'))
known = universe | set(alias)

FUNDWORDS = re.compile(
    r'\b(fund|etf|index|portfolio|trust|ishares|vanguard|schwab|spdr|'
    r'institutional|investor|admiral|select|series)\b', re.I)


def load(t):
    p = D / f'{t}.json'
    return json.loads(p.read_text()) if p.exists() else None


# Popular target-date and allocation funds people actually hold.
WATCH = ['VTTSX', 'VFIFX', 'VFFVX', 'VTHRX', 'VTWNX', 'FXIFX', 'FFFEX',
         'FDKLX', 'AACTX', 'VASGX', 'VSMGX', 'AOR', 'AOA']
print('is each in the universe, and does it hold funds?')
for t in WATCH:
    j = load(t)
    if j is None:
        src = alias.get(t)
        note = f'alias -> {src}' if src else 'no file'
        print(f'   {t:7} {note}')
        continue
    hs = j.get('holdings') or []
    namey = sum(1 for h in hs if FUNDWORDS.search(h.get('name') or h.get('title') or ''))
    print(f'   {t:7} {len(hs):>5} holdings, {namey} look like funds')

print('\nweight that can be resolved, per fund-of-funds')
print(f'{"parent":8} {"kids":>5} {"have":>5} {"wt have":>8} {"wt miss":>8}  biggest unresolved')
rows = []
for t in sorted(universe):
    j = load(t)
    if not j:
        continue
    hs = j.get('holdings') or []
    if not hs or len(hs) > 60:
        continue
    namey = sum(1 for h in hs if FUNDWORDS.search(h.get('name') or h.get('title') or ''))
    if namey / len(hs) < 0.5:
        continue

    have = miss = 0.0
    nhave = 0
    worst = ('', 0.0)
    for h in hs:
        w = h.get('pct_value')
        w = float(w) if w is not None else 0.0
        tk = (h.get('ticker') or '').upper()
        if tk and tk in known:
            have += w
            nhave += 1
        else:
            miss += w
            if w > worst[1]:
                worst = ((h.get('name') or h.get('title') or '?')[:34], w)
    rows.append((t, len(hs), nhave, have, miss, worst))

rows.sort(key=lambda r: -r[4])
for t, n, nh, have, miss, worst in rows[:25]:
    print(f'{t:8} {n:>5} {nh:>5} {have:>7.1f}% {miss:>7.1f}%  {worst[0]} ({worst[1]:.1f}%)')
print(f'   ... {len(rows)} fund-of-funds in total')

full = [r for r in rows if r[4] < 1.0]
part = [r for r in rows if 1.0 <= r[4] < 20.0]
poor = [r for r in rows if r[4] >= 20.0]
print(f'\n   unresolved weight under 1%:   {len(full)}  (could unwrap cleanly)')
print(f'   between 1% and 20%:           {len(part)}  (unwrap, state the gap)')
print(f'   20% or more unresolved:       {len(poor)}  (cannot honestly unwrap)')

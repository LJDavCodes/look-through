"""How many funds in the universe hold other funds, and how would we know?

Prints a short summary only. Reads no file into the transcript.

The question this answers: a target-date fund like VTTSX holds other Vanguard
funds, not companies, so the page currently reports it as holding no company
stock. That is true of its direct holdings and misleading about what the user
owns. Before writing any unwrapping, find out what a child fund actually looks
like in the stored data, and how reliably it can be told from a company.
"""
import collections
import json
import pathlib
import re
import sys

D = pathlib.Path(__file__).resolve().parent.parent / 'data' / 'holdings'
man = json.load(open(D / 'manifest.json'))
universe = set(man['funds'])

# Tickers of every fund we hold a file for, plus every share class alias,
# because a parent may hold the mutual-fund class of a fund we built as an ETF.
alias = json.load(open(pathlib.Path(__file__).resolve().parent /
                       'series_aliases.json'))
known_tickers = universe | set(alias)

FUNDWORDS = re.compile(
    r'\b(fund|etf|index|portfolio|trust|ishares|vanguard|schwab|spdr|'
    r'institutional|investor|admiral|select|series)\b', re.I)

rows_total = 0
suspect_parents = []          # funds whose holdings look like funds
cat_counter = collections.Counter()
child_name_samples = []

for t in sorted(universe):
    p = D / f'{t}.json'
    if not p.exists():
        continue
    j = json.loads(p.read_text())
    hs = j.get('holdings') or []
    rows_total += len(hs)
    if not hs:
        continue

    # A holding that is itself a fund: its ticker is one we know, or its name
    # reads like a fund. Count both so we can see how far apart they are.
    by_ticker = [h for h in hs if (h.get('ticker') or '').upper() in known_tickers]
    by_name = [h for h in hs if FUNDWORDS.search(h.get('name') or h.get('title') or '')]

    share = len(by_name) / len(hs)
    if share > 0.5 or (by_ticker and len(hs) <= 40):
        suspect_parents.append((t, len(hs), len(by_ticker), len(by_name),
                                round(share * 100)))
        for h in (by_ticker or by_name)[:3]:
            child_name_samples.append(
                (t, h.get('ticker'), (h.get('name') or h.get('title') or '')[:52],
                 h.get('asset_category') or h.get('category')))

    for h in hs:
        cat_counter[h.get('asset_category') or h.get('category') or '(none)'] += 1

print(f'funds with files: {len(universe)}   equity rows: {rows_total}')
print(f'\nasset_category values across all equity rows:')
for c, n in cat_counter.most_common(10):
    print(f'   {str(c):16} {n:>8}')

print(f'\nfunds whose holdings look like other funds: {len(suspect_parents)}')
print(f'{"ticker":8} {"rows":>5} {"known":>6} {"namey":>6} {"namey%":>7}')
for t, n, bt, bn, pc in suspect_parents[:30]:
    print(f'{t:8} {n:>5} {bt:>6} {bn:>6} {pc:>6}%')
if len(suspect_parents) > 30:
    print(f'   ... and {len(suspect_parents) - 30} more')

print('\nsample holdings from those funds:')
for t, tick, name, cat in child_name_samples[:18]:
    print(f'   {t:8} {str(tick):8} {str(cat):10} {name}')

# The thing that decides whether unwrapping is even possible: are the children
# funds we hold files for?
print('\ncoverage of children, for the suspects above:')
cov_hit = cov_miss = 0
miss_names = []
for t, *_ in suspect_parents:
    j = json.loads((D / f'{t}.json').read_text())
    for h in (j.get('holdings') or []):
        tk = (h.get('ticker') or '').upper()
        if tk and tk in known_tickers:
            cov_hit += 1
        else:
            cov_miss += 1
            if len(miss_names) < 8:
                miss_names.append((h.get('ticker'),
                                   (h.get('name') or h.get('title') or '')[:46]))
print(f'   children we hold a file for: {cov_hit}')
print(f'   children we do not:          {cov_miss}')
for tk, nm in miss_names:
    print(f'      no file: {str(tk):8} {nm}')

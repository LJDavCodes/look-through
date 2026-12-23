"""Build realistic iShares-style holdings CSVs from the real holdings JSON.

Reproduces the issuer's actual layout: a preamble block, a blank row, then the
header, with percent-scale weights and '--' nulls.
"""
import json, os, sys, csv, glob

base = sys.argv[1]
outdir = sys.argv[2]
tickers = sys.argv[3].split(',')
os.makedirs(outdir, exist_ok=True)

def load_fund(t):
    d = os.path.join(base, 'api/ishares/funds', t, 'holdings')
    if not os.path.isdir(d):
        return None, None
    pages = sorted(glob.glob(os.path.join(d, '*.json')))
    headers, rows = None, []
    for p in pages:
        j = json.load(open(p))
        headers = j['headers']
        rows.extend(j['rows'])
    return headers, rows

summary = {}
for t in tickers:
    headers, rows = load_fund(t)
    if headers is None:
        print(f"  {t}: NO DATA")
        continue
    path = os.path.join(outdir, f'{t}_holdings.csv')
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        # preamble exactly as the issuer ships it
        w.writerow([f'iShares {t} ETF'])
        w.writerow(['Fund Holdings as of', 'Dec 19, 2026'])
        w.writerow(['Inception Date', 'Jul 17, 2001'])
        w.writerow(['Shares Outstanding', '123,456,789.00'])
        w.writerow(['Stock', '-'])
        w.writerow(['Bond', '-'])
        w.writerow([])
        w.writerow(headers)
        for r in rows:
            w.writerow(r)
    summary[t] = {'rows': len(rows), 'path': path}
    print(f"  {t}: {len(rows)} rows -> {os.path.basename(path)}")

json.dump(summary, open(os.path.join(outdir, '_index.json'), 'w'), indent=1)

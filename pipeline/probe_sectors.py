"""Can a sector be put on every company we hold, from SEC data alone?

Sector exposure is empty today: N-PORT carries no classification, so all 514
funds produce one "Unclassified" row. The headline example in the README,
"56.7% Information Technology", cannot be produced for any fund the tool
covers itself.

The SEC assigns every filer an SIC code. That is a real classification, free,
and already how the rest of this project is sourced. The questions are whether
it reaches enough of our companies and whether it maps to sectors a person
recognises.

This measures, and writes nothing:
  1. How many of the companies in our search index get an SIC.
  2. Coverage by portfolio weight, not just by count, on real funds.
  3. What the resulting sector split looks like for VOO, so it can be compared
     with the published one by eye.

Coverage by weight is the number that matters. A mapping that reaches 60% of
companies but 98% of weight is usable; the reverse is not.
"""
import csv
import io
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
import zipfile
from collections import Counter

TICKERS = "https://www.sec.gov/files/company_tickers.json"
FSDS = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/{q}.zip"
QUARTERS = ("2026q3", "2026q2", "2026q1", "2025q4", "2025q3")

HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parent / "data" / "holdings"

# SIC major groups to the sectors people recognise. Coarse on purpose: the
# point is a label a reader trusts, not a reproduction of GICS.
def sic_sector(sic: str) -> str:
    try:
        n = int(sic)
    except (TypeError, ValueError):
        return ""
    if 100 <= n <= 999:   return "Agriculture"
    if 1000 <= n <= 1099: return "Materials"
    if 1200 <= n <= 1399: return "Energy"
    if 1400 <= n <= 1499: return "Materials"
    if 1500 <= n <= 1799: return "Industrials"
    if 2000 <= n <= 2199: return "Consumer Staples"
    if 2200 <= n <= 2399: return "Consumer Discretionary"
    if 2400 <= n <= 2699: return "Materials"
    if 2700 <= n <= 2799: return "Communication Services"
    if 2800 <= n <= 2899: return "Health Care" if n in (2834, 2835, 2836) else "Materials"
    if 2900 <= n <= 2999: return "Energy"
    if 3000 <= n <= 3299: return "Materials"
    if 3300 <= n <= 3399: return "Materials"
    if 3400 <= n <= 3599: return "Industrials"
    if 3600 <= n <= 3699: return "Information Technology"
    if 3700 <= n <= 3799: return "Consumer Discretionary"
    if 3800 <= n <= 3851: return "Health Care"
    if 3860 <= n <= 3999: return "Consumer Discretionary"
    if 4000 <= n <= 4799: return "Industrials"
    if 4800 <= n <= 4899: return "Communication Services"
    if 4900 <= n <= 4999: return "Utilities"
    if 5000 <= n <= 5199: return "Industrials"
    if 5200 <= n <= 5999: return "Consumer Discretionary"
    if 6000 <= n <= 6499: return "Financials"
    if 6500 <= n <= 6599: return "Real Estate"
    if 6798 == n:         return "Real Estate"
    if 6600 <= n <= 6999: return "Financials"
    if 7370 <= n <= 7379: return "Information Technology"
    if 7800 <= n <= 7999: return "Communication Services"
    if 7000 <= n <= 7999: return "Consumer Discretionary"
    if 8000 <= n <= 8099: return "Health Care"
    if 8700 <= n <= 8799: return "Industrials"
    return "Other"


def get(url: str, identity: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": identity})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def main() -> int:
    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2

    # ticker -> CIK
    raw = json.loads(get(TICKERS, identity))
    rows = raw.values() if isinstance(raw, dict) else raw
    tick_to_cik = {}
    for r in rows:
        t = str(r.get("ticker") or "").upper().strip()
        c = r.get("cik_str")
        if t and c is not None:
            tick_to_cik.setdefault(t, int(c))
    print(f"ticker -> CIK pairs: {len(tick_to_cik)}")

    # CIK -> SIC, from the quarterly financial statement data set
    cik_to_sic = {}
    used_q = ""
    for q in QUARTERS:
        try:
            blob = get(FSDS.format(q=q), identity)
        except urllib.error.HTTPError as e:
            print(f"  {q}: HTTP {e.code}")
            continue
        except (urllib.error.URLError, OSError) as e:
            print(f"  {q}: {type(e).__name__}")
            continue
        zf = zipfile.ZipFile(io.BytesIO(blob))
        if "sub.txt" not in zf.namelist():
            print(f"  {q}: no sub.txt, members: {zf.namelist()[:6]}")
            continue
        with zf.open("sub.txt") as fh:
            rd = csv.DictReader(io.TextIOWrapper(fh, "utf-8", errors="replace"),
                                delimiter="\t")
            for row in rd:
                try:
                    cik = int(row.get("cik") or 0)
                except ValueError:
                    continue
                sic = (row.get("sic") or "").strip()
                if cik and sic:
                    cik_to_sic.setdefault(cik, sic)
        used_q = (used_q + " " + q).strip()
        print(f"  {q}: {len(blob)/1e6:.0f} MB, CIK -> SIC pairs so far: {len(cik_to_sic)}")
        # A company's SIC does not change, and each quarter only covers filers
        # who filed that quarter, so merging a few quarters costs one download
        # each and reaches companies that did not file recently.
        if len(used_q.split()) >= 3:
            break
    if not cik_to_sic:
        print("No financial statement data set could be read.")
        return 1

    def sector_for(ticker: str) -> str:
        cik = tick_to_cik.get(ticker.upper())
        if cik is None:
            return ""
        return sic_sector(cik_to_sic.get(cik, ""))

    # 1. coverage across the search index
    idx_path = HERE.parent / "data" / "search-index.json"
    idx = json.loads(idx_path.read_text()) if idx_path.exists() else {}
    # The index is {"funds": N, "companies": N, "entries": [{t,n,k}, ...]}.
    # "companies" is a COUNT, not a list; an earlier version iterated it and
    # crashed with TypeError: 'int' object is not iterable.
    entries = idx.get("entries") or []
    names = [str(e.get("t")).upper() for e in entries
             if isinstance(e, dict) and e.get("k") == "company" and e.get("t")]
    hit = sum(1 for n in names if sector_for(n))
    # A ticker that is all digits is a foreign listing (Korean, Japanese and
    # similar), which has no SEC CIK and can never get an SIC. Counting those
    # as misses understates what is reachable.
    foreign = sum(1 for n in names if n.isdigit())
    us = [n for n in names if not n.isdigit()]
    hit_us = sum(1 for n in us if sector_for(n))
    print(f"\nsearch index companies: {len(names)}")
    print(f"   all-digit (foreign listing, no CIK possible): {foreign}")
    print(f"   get a sector, of all          : {hit}  ({hit/max(len(names),1)*100:.1f}%)")
    print(f"   get a sector, of US-style only: {hit_us}  ({hit_us/max(len(us),1)*100:.1f}%)")

    # 2. coverage by weight, which is the number that decides it
    print("\ncoverage by weight, per fund")
    print(f'{"fund":8} {"rows":>6} {"wt covered":>11}')
    for t in ("VFIAX", "QQQM", "VTSAX", "VGT", "SCHD", "VYM", "VNQ"):
        p = D / f"{t}.json"
        if not p.exists():
            continue
        hs = json.loads(p.read_text()).get("holdings") or []
        tot = sum(float(h.get("pct_value") or 0) for h in hs) or 1.0
        cov = sum(float(h.get("pct_value") or 0) for h in hs
                  if h.get("ticker") and sector_for(h["ticker"]))
        print(f"{t:8} {len(hs):>6} {cov/tot*100:>10.1f}%")

    # 3. what VOO's split would look like, to compare with the published one
    p = D / "VFIAX.json"
    if p.exists():
        hs = json.loads(p.read_text()).get("holdings") or []
        agg = Counter()
        for h in hs:
            w = float(h.get("pct_value") or 0)
            s = sector_for(h.get("ticker") or "") or "Unclassified"
            agg[s] += w
        print("\nVFIAX (the S&P 500 fund behind VOO) by SIC-derived sector:")
        for s, w in agg.most_common():
            print(f"   {w:>6.1f}%  {s}")
        print("\n   For comparison, S&P 500 information technology is roughly")
        print("   a third of the index. A wildly different figure means the SIC")
        print("   mapping is wrong, not that the data is missing.")
    print(f"\n(source quarter {used_q}; report only, nothing written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

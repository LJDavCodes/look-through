"""Generate synthetic holdings fixtures with the real issuer structure.

These are committed so the test suite runs anywhere. The companies and weights
are invented; what is faithful is the *shape* of the files, which is what the
parser has to cope with:

  - a preamble block before the header
  - iShares' TWO different header layouts (a 'Market Weight' + 'Type' variant
    and a 'Weight (%)' variant with no Type column)
  - '--' as the null marker
  - percent-scale weights that do not sum to exactly 100
  - non-equity rows (cash, futures) that must never be attributed to a company
  - deliberate overlap between funds, which is the thing under test

For verification against genuine issuer data, use mkfiles.py with a real
holdings source locally. Real issuer files belong in testfiles/real/, which is
gitignored.
"""

import csv
import os
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "testfiles"
OUT.mkdir(exist_ok=True)

rng = random.Random(20261223)   # fixed seed: fixtures must not change per run

SECTORS = [
    "Information Technology", "Financials", "Health Care",
    "Consumer Discretionary", "Industrials", "Communication",
    "Consumer Staples", "Energy", "Utilities", "Materials", "Real Estate",
]

# A shared pool, so funds genuinely overlap the way real index funds do.
POOL = [(f"CO{i:03d}", f"EXAMPLE COMPANY {i:03d}", rng.choice(SECTORS))
        for i in range(1, 121)]

# Each fund draws from a slice of the pool; the slices intersect on purpose.
FUNDS = {
    "BROAD": (0, 120, "market_weight"),   # everything
    "GROWTH": (0, 60, "market_weight"),   # overlaps BROAD heavily
    "TECH": (0, 25, "weight_pct"),        # the other header layout
    "NARROW": (0, 10, "weight_pct"),      # concentrated, overlaps all
}

HEADER_MARKET_WEIGHT = [
    "Ticker", "Name", "Type", "Sector", "Asset Class", "Market Value",
    "Notional Value", "Quantity", "Price", "Location", "Exchange",
    "Currency", "FX Rate", "Accrual Date", "Notional Weight", "Market Weight",
]
HEADER_WEIGHT_PCT = [
    "Ticker", "Name", "Sector", "Asset Class", "Market Value", "Weight (%)",
    "Notional Value", "Quantity", "Price", "Location", "Exchange",
    "Currency", "FX Rate", "Accrual Date",
]


def build(name, lo, hi, layout):
    members = POOL[lo:hi]
    # Decaying weights, like a cap-weighted index.
    raw = [1.0 / (i + 1.6) for i in range(len(members))]
    total = sum(raw)
    # Leave ~0.15% for cash so non-equity handling is exercised.
    weights = [r / total * 99.85 for r in raw]

    rows = []
    for (tick, nm, sect), w in zip(members, weights):
        price = round(rng.uniform(18, 640), 2)
        qty = int(rng.uniform(1e5, 9e6))
        mv = round(price * qty, 2)
        if layout == "market_weight":
            rows.append([tick, nm, "EQUITY", sect, "Equity", f"{mv}", f"{mv}",
                         f"{qty}", f"{price}", "United States", "NASDAQ",
                         "USD", "1", "--", f"{w:.2f}", f"{w:.2f}"])
        else:
            rows.append([tick, nm, sect, "Equity", f"{mv}", f"{w:.2f}",
                         f"{mv}", f"{qty}", f"{price}", "United States",
                         "NASDAQ", "USD", "1", "--"])

    # Non-equity rows: must be counted separately, never as a company.
    if layout == "market_weight":
        rows.append(["--", "USD CASH", "CASH", "--", "Cash", "1500000.00",
                     "1500000.00", "1500000", "1", "United States", "--",
                     "USD", "1", "--", "0.10", "0.10"])
        rows.append(["--", "INDEX FUTURE MAR 27", "FUTURE", "--", "Futures",
                     "750000.00", "750000.00", "12", "62500", "United States",
                     "CME", "USD", "1", "--", "0.05", "0.05"])
    else:
        rows.append(["--", "USD CASH", "--", "Cash", "1500000.00", "0.10",
                     "1500000.00", "1500000", "1", "United States", "--",
                     "USD", "1", "--"])
        rows.append(["--", "INDEX FUTURE MAR 27", "--", "Futures", "750000.00",
                     "0.05", "750000.00", "12", "62500", "United States",
                     "CME", "USD", "1", "--"])

    header = HEADER_MARKET_WEIGHT if layout == "market_weight" else HEADER_WEIGHT_PCT
    path = OUT / f"{name}_holdings.csv"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([f"Example {name} ETF"])
        w.writerow(["Fund Holdings as of", "Dec 19, 2026"])
        w.writerow(["Inception Date", "Jul 17, 2001"])
        w.writerow(["Shares Outstanding", "123,456,789.00"])
        w.writerow(["Stock", "-"])
        w.writerow(["Bond", "-"])
        w.writerow([])
        w.writerow(header)
        w.writerows(rows)
    print(f"  {name}: {len(rows)} rows ({layout}) -> {path.name}")


if __name__ == "__main__":
    print("writing fixtures to", OUT)
    for name, (lo, hi, layout) in FUNDS.items():
        build(name, lo, hi, layout)
    print("\nSynthetic data. Invented companies, real file structure.")

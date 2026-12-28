"""Build the search index the page uses to find funds and companies.

Reads every fund file in data/holdings/ and writes data/search-index.json:
one entry per fund (by ticker, with its series name) and one entry per company
(by ticker, deduplicated across all funds). Each entry is marked fund or company.

Rules:
- A ticker that is a fund in this build is a fund, never also a company.
- A company with no ticker is left out. The page adds holdings by ticker, so
  a company without one cannot be selected. Those companies still count in
  the fund files, through the fund's own figures.
- A company's name is the first non-empty name found, reading funds in
  ticker order. The same company can carry a slightly different name in
  different funds. This keeps one name per ticker and does not guess.

Usage: python3 pipeline/build_search_index.py --holdings data/holdings --out data/search-index.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def build(holdings_dir: Path) -> dict:
    fund_files = sorted(
        p for p in holdings_dir.glob("*.json") if p.name != "manifest.json"
    )
    funds: dict[str, str] = {}
    records = []
    for path in fund_files:
        rec = json.loads(path.read_text(encoding="utf-8"))
        ticker = str(rec.get("ticker") or path.stem).strip().upper()
        if not ticker:
            continue
        funds[ticker] = str(rec.get("series") or "").strip()
        records.append(rec)

    companies: dict[str, str] = {}
    held: dict[str, int] = {}                 # how many covered funds hold it: ranks search results
    for rec in records:
        for t in {str(h.get("ticker") or "").strip().upper() for h in rec.get("holdings") or []}:
            held[t] = held.get(t, 0) + 1
        for h in rec.get("holdings") or []:
            t = str(h.get("ticker") or "").strip().upper()
            if not t or t in funds:
                continue
            name = str(h.get("name") or "").strip()
            if t not in companies or (not companies[t] and name):
                companies[t] = name

    entries = []
    for t, n in funds.items():
        entries.append({"t": t, "n": n or t, "k": "fund"})
    for t, n in companies.items():
        entries.append({"t": t, "n": n or t, "k": "company", "w": held[t]})
    entries.sort(key=lambda e: (e["t"], e["k"]))
    return {
        "funds": len(funds),
        "companies": len(companies),
        "entries": entries,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--holdings", default="data/holdings")
    ap.add_argument("--out", default="data/search-index.json")
    args = ap.parse_args()

    folder = Path(args.holdings)
    if not folder.is_dir():
        print(f"ERROR: no holdings folder at {folder}", file=sys.stderr)
        return 1
    index = build(folder)
    if not index["entries"]:
        print("ERROR: no fund files found, nothing written", file=sys.stderr)
        return 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(index, separators=(",", ":"), ensure_ascii=False)
    out.write_text(text, encoding="utf-8")
    print(f"search index: {index['funds']} funds, {index['companies']} companies, "
          f"{len(text.encode('utf-8')):,} bytes -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

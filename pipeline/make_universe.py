"""Choose which funds to build, ranked by net assets from SEC filings.

The problem this solves: the SEC's ticker-to-series file has no popularity
signal, and ranking issuers by how many funds they run is a poor proxy — the
second largest issuer by fund count has 334 funds and is not a household name.
Scraping a third-party AUM table would work but is fragile and uncited.

The SEC's quarterly N-PORT structured dataset carries NET_ASSETS for every
registered fund. Ranking by that is objective, comes from the filings
themselves, and needs nothing but sec.gov.

It also removes duplicated work. Share classes of one series hold the same
portfolio: VTI and VTSAX are both Vanguard Total Stock Market and return the
same 3,517 holdings. Building per series rather than per ticker stores each
portfolio once, and the alias map lets any share class find it.

Writes pipeline/funds.txt and pipeline/series_aliases.json. Commits nothing.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

BULK = "https://www.sec.gov/files/dera/data/form-n-port-data-sets/{q}_nport.zip"
TICKERS = "https://www.sec.gov/files/company_tickers_mf.json"
QUARTERS = ("2026q4", "2026q3", "2026q2", "2026q1", "2025q4")

FUND_INFO = "FUND_REPORTED_INFO.tsv"
SUBMISSION = "SUBMISSION.tsv"


def get(url: str, identity: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": identity})
    with urllib.request.urlopen(req) as r:
        return r.read()


def load_bulk(identity: str) -> tuple[str, dict[str, dict]]:
    """Return (quarter, {series_id: {name, net_assets}}), newest quarter found."""
    for q in QUARTERS:
        try:
            raw = get(BULK.format(q=q), identity)
        except Exception:
            print(f"  {q}: not published")
            continue
        print(f"  {q}: {len(raw)/1e6:.0f} MB")
        zf = zipfile.ZipFile(io.BytesIO(raw))

        # Only the small fund-level table is read; the 952 MB holdings table
        # is never extracted.
        with zf.open(FUND_INFO) as fh:
            rows = csv.DictReader(io.TextIOWrapper(fh, "utf-8", errors="replace"),
                                  delimiter="\t")
            best: dict[str, dict] = {}
            for r in rows:
                sid = (r.get("SERIES_ID") or "").strip()
                if not sid:
                    continue
                try:
                    net = float(r.get("NET_ASSETS") or 0)
                except ValueError:
                    continue
                # A series files monthly; keep its largest reported net assets
                # rather than whichever row happens to come last.
                if sid not in best or net > best[sid]["net_assets"]:
                    best[sid] = {"name": (r.get("SERIES_NAME") or "").strip(),
                                 "net_assets": net}
        return q, best
    raise SystemExit("no N-PORT dataset could be downloaded")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--count", type=int, default=500,
                    help="how many series to build")
    ap.add_argument("--keep", default="pipeline/funds.txt",
                    help="existing universe; everything in it is kept regardless of rank")
    ap.add_argument("--out", default="pipeline/funds.txt")
    ap.add_argument("--aliases", default="pipeline/series_aliases.json")
    args = ap.parse_args()

    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2

    print("downloading the N-PORT dataset")
    quarter, series = load_bulk(identity)
    print(f"  {len(series):,} series with net assets")

    print("downloading the ticker map")
    tmap = json.loads(get(TICKERS, identity))
    rows = tmap.get("data") or []
    by_series: dict[str, list[str]] = {}
    for r in rows:
        sid, sym = str(r[1] or "").strip(), str(r[3] or "").strip().upper()
        if sid and sym:
            by_series.setdefault(sid, []).append(sym)
    print(f"  {len(rows):,} tickers across {len(by_series):,} series")

    # Anything already built stays, so an expansion never drops a fund that works.
    keep = set()
    kp = Path(args.keep)
    if kp.exists():
        for line in kp.read_text().splitlines():
            t = line.split("#", 1)[0].strip().upper()
            if t:
                keep.add(t)
    print(f"  {len(keep)} tickers kept from the current universe")

    ranked = sorted(
        ((sid, info) for sid, info in series.items() if sid in by_series),
        key=lambda x: -x[1]["net_assets"],
    )
    print(f"  {len(ranked):,} series have both net assets and a ticker")

    def pick(syms: list[str]) -> str:
        """One ticker to represent the series. Prefer a kept one so existing
        files keep their names, then the shortest, which is the ETF class."""
        for s in syms:
            if s in keep:
                return s
        return sorted(syms, key=lambda s: (len(s), s))[0]

    chosen: list[str] = []
    aliases: dict[str, str] = {}
    seen_series = set()

    for sid, info in ranked:
        if len(chosen) >= args.count:
            break
        syms = by_series[sid]
        rep = pick(syms)
        chosen.append(rep)
        seen_series.add(sid)
        for s in syms:
            if s != rep:
                aliases[s] = rep

    # Keep anything in the current universe that the ranking missed, so nothing
    # that works today stops working.
    missing = [t for t in sorted(keep) if t not in chosen and t not in aliases]
    if missing:
        print(f"  {len(missing)} kept tickers were outside the top {args.count}: "
              + ", ".join(missing[:12]) + ("..." if len(missing) > 12 else ""))
        chosen.extend(missing)

    out = Path(args.out)
    out.write_text(
        f"# Fund tickers to build N-PORT holdings for.\n"
        f"# Ranked by NET_ASSETS from the SEC N-PORT dataset, {quarter}.\n"
        f"# One ticker per series: share classes of a series hold the same\n"
        f"# portfolio, so they share a file via series_aliases.json.\n"
        f"# Generated by pipeline/make_universe.py. Do not hand-edit.\n\n"
        + "\n".join(chosen) + "\n", encoding="utf-8")

    Path(args.aliases).write_text(json.dumps(aliases, indent=0, sort_keys=True),
                                  encoding="utf-8")

    print(f"\nwrote {len(chosen)} tickers to {out}")
    print(f"wrote {len(aliases)} aliases to {args.aliases}")
    print("\ntop 15 by net assets:")
    for sid, info in ranked[:15]:
        print(f"  {pick(by_series[sid]):<7} ${info['net_assets']/1e9:>9,.1f}bn  "
              f"{info['name'][:46]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

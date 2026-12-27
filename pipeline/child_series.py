"""Map fund-of-funds children to series ids, and say which ones to build.

A fund that holds other funds stores each child with an LEI and no ticker. The
universe is built from tickers, so a child that is an internal class, sold only
inside other funds, can never enter it however far the ranking is extended. The
largest unresolved child in the whole universe is one of these: Vanguard
Morningstar Total Stock Market Index Fund, 538 weight points.

Those children do file N-PORT, so they can be built by SERIES_ID instead.
This writes:

  pipeline/child_series.json   {child LEI: SERIES_ID}, for children that file
  pipeline/child_build.txt     the SERIES_IDs not already covered, to build

and reports, per parent, how much of its weight would resolve once they exist.
Children reported at the registrant level (an umbrella trust holding dozens of
series, such as Fidelity Salem Street Trust) have an LEI that is not a series
LEI; they are counted and skipped, because no single portfolio exists to map
them to.
"""
import argparse
import csv
import io
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request
import zipfile

BULK = "https://www.sec.gov/files/dera/data/form-n-port-data-sets/{q}_nport.zip"
QUARTERS = ("2026q4", "2026q3", "2026q2", "2026q1", "2025q4")
FUND_INFO = "FUND_REPORTED_INFO.tsv"
HERE = pathlib.Path(__file__).resolve().parent
D = HERE.parent / "data" / "holdings"

FUNDWORDS = re.compile(
    r"\b(fund|etf|index fund|portfolio|ishares|vanguard|schwab|spdr|"
    r"investment trust|street trust|series trust)\b", re.I)


def looks_like_child(h) -> bool:
    """Same rule the page uses: no ticker AND a fund-like name."""
    return not str(h.get("ticker") or "").strip() and bool(
        FUNDWORDS.search(str(h.get("name") or "")))


def load_lei_to_series(identity: str) -> tuple[str, dict[str, str]]:
    for q in QUARTERS:
        url = BULK.format(q=q)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": identity})
            with urllib.request.urlopen(req, timeout=600) as r:
                blob = r.read()
        except urllib.error.HTTPError as e:
            print(f"  {q}: HTTP {e.code} {e.reason}")
            continue
        except (urllib.error.URLError, OSError) as e:
            print(f"  {q}: {type(e).__name__}: {e}")
            continue
        print(f"  {q}: {len(blob)/1e6:.0f} MB")
        zf = zipfile.ZipFile(io.BytesIO(blob))
        out = {}
        with zf.open(FUND_INFO) as fh:
            rd = csv.DictReader(io.TextIOWrapper(fh, "utf-8", errors="replace"),
                                delimiter="\t")
            lei_col = next((c for c in (rd.fieldnames or []) if "LEI" in c.upper()), None)
            if not lei_col:
                sys.exit(f"{FUND_INFO} has no LEI column")
            for row in rd:
                lei = (row.get(lei_col) or "").strip()
                sid = (row.get("SERIES_ID") or "").strip()
                if lei and sid:
                    out.setdefault(lei, sid)
        return q, out
    sys.exit("No N-PORT dataset could be downloaded.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true",
                    help="write the map and build list; otherwise report only")
    args = ap.parse_args()

    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2

    quarter, lei_to_series = load_lei_to_series(identity)
    print(f"LEI -> SERIES_ID pairs: {len(lei_to_series)} (from {quarter})")

    have_file = {p.stem for p in D.glob("*.json")} - {"manifest"}

    # Every child of every fund-of-funds, with the weight it carries.
    child_lei, registrant, nolei = {}, {}, 0
    parents = {}
    for p in sorted(D.glob("*.json")):
        if p.name == "manifest.json":
            continue
        j = json.loads(p.read_text())
        hs = j.get("holdings") or []
        if not hs or len(hs) > 60:
            continue
        kids = [h for h in hs if looks_like_child(h)]
        if len(kids) / len(hs) < 0.5:
            # still record partial parents such as VNQ, but do not treat the
            # fund itself as a fund-of-funds for the per-parent report
            kids = [h for h in kids if h.get("lei")]
            for h in kids:
                if h["lei"] in lei_to_series:
                    child_lei.setdefault(h["lei"], h.get("name") or "")
            continue
        parents[p.stem] = kids
        for h in kids:
            lei = h.get("lei")
            if not lei:
                nolei += 1
            elif lei in lei_to_series:
                child_lei.setdefault(lei, h.get("name") or "")
            else:
                registrant[lei] = h.get("name") or ""

    print(f"\nchildren that file N-PORT (LEI is a series LEI): {len(child_lei)}")
    print(f"children reported at registrant level, unmappable: {len(registrant)}")
    print(f"children with no LEI: {nolei}")

    series_needed = {}
    for lei in child_lei:
        series_needed[lei_to_series[lei]] = child_lei[lei]
    to_build = sorted(s for s in series_needed if s not in have_file)
    print(f"\ndistinct series behind those children: {len(series_needed)}")
    print(f"not already built, so to build: {len(to_build)}")
    for s in to_build[:25]:
        print(f"   {s}  {series_needed[s][:52]}")
    if len(to_build) > 25:
        print(f"   ... and {len(to_build)-25} more")

    # What each parent would look like once those exist.
    print("\nweight each parent would resolve, once the children above are built")
    print(f'{"parent":8} {"now":>7} {"after":>7}  {"still missing":>13}')
    rows = []
    for t, kids in parents.items():
        j = json.loads((D / f"{t}.json").read_text())
        tot = sum(float(h.get("pct_value") or 0) for h in (j.get("holdings") or [])) or 1.0
        now = after = 0.0
        for h in (j.get("holdings") or []):
            w = float(h.get("pct_value") or 0)
            tk = (h.get("ticker") or "").upper()
            lei = h.get("lei")
            resolved_now = bool(tk and tk in have_file)
            if resolved_now:
                now += w
                after += w
            elif lei in child_lei:
                after += w
        rows.append((t, now/tot*100, after/tot*100))
    rows.sort(key=lambda r: -(r[2]-r[1]))
    for t, now, after in rows:
        print(f'{t:8} {now:>6.1f}% {after:>6.1f}% {100-after:>12.1f}%')

    good = sum(1 for _, _, a in rows if a >= 99.0)
    part = sum(1 for _, _, a in rows if 80.0 <= a < 99.0)
    print(f"\n   parents that would resolve 99%+ : {good}")
    print(f"   parents at 80-99%               : {part}")
    print(f"   parents still under 80%         : {len(rows)-good-part}")

    if args.write:
        (HERE / "child_series.json").write_text(
            json.dumps({lei: lei_to_series[lei] for lei in sorted(child_lei)},
                       indent=1, sort_keys=True) + "\n")
        (HERE / "child_build.txt").write_text(
            f"# Series ids of fund-of-funds children that file N-PORT but have\n"
            f"# no ticker, so they cannot enter a ticker-ranked universe.\n"
            f"# Generated by child_series.py from the {quarter} N-PORT dataset.\n"
            + "".join(f"{s}\n" for s in to_build))
        print(f"\nwrote child_series.json ({len(child_lei)} LEIs) "
              f"and child_build.txt ({len(to_build)} series)")
    else:
        print("\n(report only; pass --write to save the map and build list)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

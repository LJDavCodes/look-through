"""Can a child fund's LEI be mapped to a series we hold a file for?

A fund-of-funds stores its children with an LEI and a name but no ticker:

  {"lei": "HJ2RZRUQEVF2A5SPRB21",
   "name": "Vanguard Morningstar Total Stock Market Index Fund",
   "ticker": null, "pct_value": 54.61}

and a per-fund file records its ticker and series id but not its own LEI, so
there is nothing to join on. Unwrapping a target-date fund is impossible until
that join exists.

This answers three things and writes nothing:
  1. Which members of the SEC's quarterly N-PORT dataset carry an LEI column.
  2. Whether LEI and SERIES_ID appear in the same table, which would give a
     direct LEI -> series map.
  3. How much of each real fund-of-funds' weight that map would resolve.

(3) is the one that decides whether the feature is worth building: a map that
resolves the names but not the weight still cannot unwrap a portfolio honestly.
"""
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

# Reuse the URL and quarter list that make_universe.py already downloads this
# archive with. An earlier version of this probe guessed a different path and
# got HTTPError from both candidates.
BULK = "https://www.sec.gov/files/dera/data/form-n-port-data-sets/{q}_nport.zip"
QUARTERS = ("2026q4", "2026q3", "2026q2", "2026q1", "2025q4")
ROOT = pathlib.Path(__file__).resolve().parent.parent
D = ROOT / "data" / "holdings"


def fetch():
    identity = os.environ.get("SEC_IDENTITY")
    if not identity:
        sys.exit("ERROR: SEC_IDENTITY is not set.")
    for q in QUARTERS:
        url = BULK.format(q=q)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": identity})
            with urllib.request.urlopen(req, timeout=600) as r:
                blob = r.read()
        except urllib.error.HTTPError as e:
            # Say which status, so a wrong path is not mistaken for a quarter
            # that is merely unpublished.
            print(f"  {q}: HTTP {e.code} {e.reason} <- {url}")
            continue
        except (urllib.error.URLError, OSError) as e:
            print(f"  {q}: {type(e).__name__}: {e} <- {url}")
            continue
        print(f"=== {q}_nport.zip - {len(blob)/1e6:.1f} MB ===")
        return zipfile.ZipFile(io.BytesIO(blob))
    sys.exit("No N-PORT dataset could be downloaded.")


def main():
    zf = fetch()

    # 1 + 2. Which tables carry an LEI, and does one carry SERIES_ID too?
    lei_tables = {}
    for info in zf.infolist():
        if not info.filename.lower().endswith((".tsv", ".csv")):
            continue
        with zf.open(info) as fh:
            head = io.TextIOWrapper(fh, "utf-8", errors="replace").readline()
        cols = [c.strip() for c in head.rstrip("\n").split("\t")]
        if len(cols) < 2:
            cols = [c.strip() for c in head.rstrip("\n").split(",")]
        leis = [c for c in cols if "LEI" in c.upper()]
        if leis:
            lei_tables[info.filename] = cols
            print(f"\n--- {info.filename} ({info.file_size/1e6:.0f} MB) ---")
            print(f"    LEI columns: {leis}")
            print(f"    has SERIES_ID: {'SERIES_ID' in cols}")
            print(f"    all columns: {', '.join(cols)}")

    target = next((n for n, c in lei_tables.items()
                   if "SERIES_ID" in c and any("LEI" in x.upper() for x in c)), None)
    if not target:
        print("\nNo table carries both an LEI and a SERIES_ID.")
        print("A direct LEI -> series map is not available from this dataset.")
        return 0
    print(f"\nUsing {target} to build LEI -> SERIES_ID.")

    cols = lei_tables[target]
    # Use the LEI column this table actually has. An earlier version matched
    # against a hardcoded tuple that did not include SERIES_LEI, which is the
    # name FUND_REPORTED_INFO.tsv uses, and raised StopIteration.
    lei_col = next((c for c in cols if "LEI" in c.upper()), None)
    if not lei_col:
        print(f"{target} has no LEI column after all.")
        return 1
    print(f"  LEI column: {lei_col}")
    lei_to_series = {}
    with zf.open(target) as fh:
        rd = csv.DictReader(io.TextIOWrapper(fh, "utf-8", errors="replace"),
                            delimiter="\t")
        for row in rd:
            lei, sid = (row.get(lei_col) or "").strip(), (row.get("SERIES_ID") or "").strip()
            if lei and sid:
                lei_to_series.setdefault(lei, sid)
    print(f"  distinct LEIs mapped: {len(lei_to_series)}")

    # 3. Turn that into LEI -> a ticker we hold.
    #
    # The per-fund files do NOT carry a series id: their "series" field is the
    # series NAME ("VANGUARD TARGET RETIREMENT 2060 FUND"). An earlier version
    # of this probe joined that against SERIES_ID and got zero matches, which
    # looked like "nothing can be unwrapped" and was really a key mismatch.
    #
    # The series id comes from the SEC's own ticker file instead, which
    # holdings.py already uses: ticker -> seriesId there, seriesId -> LEI here.
    identity = os.environ["SEC_IDENTITY"]
    req = urllib.request.Request(
        "https://www.sec.gov/files/company_tickers_mf.json",
        headers={"User-Agent": identity})
    with urllib.request.urlopen(req, timeout=120) as r:
        mf = json.load(r)
    rows = mf["data"] if isinstance(mf, dict) and "data" in mf else []
    fields = [f.lower() for f in (mf.get("fields") or [])]
    try:
        i_tick, i_series = fields.index("symbol"), fields.index("seriesid")
    except ValueError:
        i_tick = i_series = None
        print(f"  unexpected ticker-file fields: {fields}")
    series_to_ticker = {}
    if i_tick is not None:
        for row in rows:
            sid, tk = str(row[i_series]).strip(), str(row[i_tick]).strip().upper()
            if sid and tk:
                series_to_ticker.setdefault(sid, tk)
    print(f"  seriesId -> ticker pairs from the SEC ticker file: {len(series_to_ticker)}")

    have_file = {p.stem for p in D.glob("*.json")} - {"manifest"}
    print(f"  fund files we hold: {len(have_file)}")

    resolvable = {}
    for lei, sid in lei_to_series.items():
        tk = series_to_ticker.get(sid)
        if tk and tk in have_file:
            resolvable[lei] = tk
    print(f"  LEIs that resolve to a file we hold: {len(resolvable)}")

    FUNDWORDS = re.compile(
        r"\b(fund|etf|index|portfolio|trust|ishares|vanguard|schwab|spdr|"
        r"institutional|investor|admiral|select|series)\b", re.I)

    if not resolvable:
        print("\nNo child LEI reaches a fund we hold; the table below would be all zeros.")
    print("\nweight resolved per fund-of-funds, using the LEI map")
    print(f'{"parent":8} {"kids":>5} {"wt have":>8} {"wt miss":>8}  biggest unresolved')
    rows = []
    for p in sorted(D.glob("*.json")):
        if p.name == "manifest.json":
            continue
        j = json.loads(p.read_text())
        hs = j.get("holdings") or []
        if not hs or len(hs) > 60:
            continue
        if sum(1 for h in hs
               if FUNDWORDS.search(h.get("name") or "")) / len(hs) < 0.5:
            continue
        have = miss = 0.0
        worst = ("", 0.0)
        for h in hs:
            w = float(h.get("pct_value") or 0.0)
            tk = (h.get("ticker") or "").upper()
            if (h.get("lei") in resolvable) or (tk and (D / f"{tk}.json").exists()):
                have += w
            else:
                miss += w
                if w > worst[1]:
                    worst = ((h.get("name") or "?")[:34], w)
        rows.append((p.stem, len(hs), have, miss, worst))

    rows.sort(key=lambda r: -r[3])
    for t, n, have, miss, worst in rows:
        print(f"{t:8} {n:>5} {have:>7.1f}% {miss:>7.1f}%  {worst[0]} ({worst[1]:.1f}%)")
    print(f"   ... {len(rows)} fund-of-funds in total")

    # Why each unresolved child failed. This decides the roadmap: a child whose
    # LEI IS a series LEI, just one we hold no file for, becomes resolvable by
    # widening the universe. A child whose LEI is not a series LEI at all is
    # reported at the registrant level - an umbrella trust holding dozens of
    # series, such as "Fidelity Concord Street Trust" - and cannot be mapped to
    # one portfolio however many funds we build.
    all_series_leis = set(lei_to_series)
    widen = trust = nolei = 0
    widen_w = trust_w = nolei_w = 0.0
    trust_names, widen_names = {}, {}
    for p2 in sorted(D.glob("*.json")):
        if p2.name == "manifest.json":
            continue
        j = json.loads(p2.read_text())
        hs = j.get("holdings") or []
        if not hs or len(hs) > 60:
            continue
        if sum(1 for h in hs
               if FUNDWORDS.search(h.get("name") or "")) / len(hs) < 0.5:
            continue
        for h in hs:
            lei = h.get("lei")
            tk = (h.get("ticker") or "").upper()
            if (lei in resolvable) or (tk and (D / f"{tk}.json").exists()):
                continue
            w = float(h.get("pct_value") or 0.0)
            nm = (h.get("name") or "?")[:44]
            if not lei:
                nolei += 1; nolei_w += w
            elif lei in all_series_leis:
                widen += 1; widen_w += w
                widen_names[nm] = widen_names.get(nm, 0) + w
            else:
                trust += 1; trust_w += w
                trust_names[nm] = trust_names.get(nm, 0) + w

    print("\nwhy unresolved children failed (count, and summed weight across parents)")
    print(f"   LEI is a series LEI we hold no file for : {widen:>4} rows, {widen_w:>8.0f} pts")
    print(f"      -> widening the universe fixes these")
    print(f"   LEI is not a series LEI (registrant)    : {trust:>4} rows, {trust_w:>8.0f} pts")
    print(f"      -> reported at trust level, cannot map to one portfolio")
    print(f"   no LEI at all                           : {nolei:>4} rows, {nolei_w:>8.0f} pts")
    print("\n   most costly 'widen the universe' children:")
    for nm, w in sorted(widen_names.items(), key=lambda x: -x[1])[:10]:
        print(f"      {w:>7.0f} pts  {nm}")
    print("\n   most costly registrant-level children:")
    for nm, w in sorted(trust_names.items(), key=lambda x: -x[1])[:10]:
        print(f"      {w:>7.0f} pts  {nm}")

    full = sum(1 for r in rows if r[3] < 1.0)
    part = sum(1 for r in rows if 1.0 <= r[3] < 20.0)
    poor = sum(1 for r in rows if r[3] >= 20.0)
    print(f"\n   unresolved weight under 1%:   {full}  (could unwrap cleanly)")
    print(f"   between 1% and 20%:           {part}  (unwrap, state the gap)")
    print(f"   20% or more unresolved:       {poor}  (cannot honestly unwrap)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

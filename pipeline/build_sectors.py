"""Write data/sectors.js: ticker -> sector, grouped from SEC SIC codes.

The join is probe_sectors.py's: ticker -> CIK (company_tickers.json) -> SIC
(sub.txt of the quarterly financial statement data sets). SIC is not GICS, so
data/sector-overrides.js corrects the largest companies by hand. This script
does not apply those corrections to the file it writes; the page does.

A ticker is mapped only when the company name in the filings agrees with the
SEC registrant name. Foreign listings reuse US tickers, and a wrong sector is
worse than none. Rejected and unmapped tickers show as Unclassified.

Usage: SEC_IDENTITY=... python3 pipeline/build_sectors.py
Also prints the VFIAX split, with overrides applied, beside the figures in
PUBLISHED. Nothing else is read or printed from the data files.
"""
import csv
import io
import json
import os
import pathlib
import re
import sys
import urllib.error
import zipfile
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from probe_sectors import FSDS, QUARTERS, TICKERS, get, sic_sector  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOLDINGS = ROOT / "data" / "holdings"
OUT = ROOT / "data" / "sectors.js"
OVERRIDES = ROOT / "data" / "sector-overrides.js"

STOP = {"INC", "CORP", "CO", "LTD", "PLC", "THE", "HOLDINGS", "HOLDING", "GROUP",
        "COMPANY", "CORPORATION", "INCORPORATED", "LLC", "NV", "SA", "AG", "AND",
        "NEW", "CLASS", "COM", "TRUST", "LIMITED", "INTERNATIONAL", "DE"}


def norm(ticker: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(ticker or "").upper())


def name_key(name: str) -> str:
    """Significant words of a company name, run together. index.html has the same
    function; change both or neither."""
    text = re.sub(r"[&.']", "", str(name or "").upper())
    return "".join(w for w in re.sub(r"[^A-Z0-9]+", " ", text).split() if w not in STOP)


def names_agree(a: str, b: str) -> bool:
    ka, kb = name_key(a), name_key(b)
    n = min(len(ka), len(kb), 5)
    return n > 0 and ka[:n] == kb[:n]


def holding_names() -> dict:
    seen = defaultdict(set)
    for path in HOLDINGS.glob("*.json"):
        if path.name == "manifest.json":
            continue
        for h in json.loads(path.read_text()).get("holdings") or []:
            t = str(h.get("ticker") or "").upper()
            if t and not t.isdigit():
                seen[t].add(h.get("name") or "")
    return seen


def load_overrides() -> dict:
    text = re.sub(r"/\*.*?\*/", "", OVERRIDES.read_text(), flags=re.S)
    return {norm(t): s for t, s in re.findall(r'"([A-Z0-9]+)"\s*:\s*"([^"]+)"', text)}


def main() -> int:
    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2

    tick = {}
    for r in json.loads(get(TICKERS, identity)).values():
        t = norm(r.get("ticker"))
        if t and r.get("cik_str") is not None:
            tick.setdefault(t, (int(r["cik_str"]), str(r.get("title") or "")))

    sic, used = {}, []
    for q in QUARTERS:
        try:
            zf = zipfile.ZipFile(io.BytesIO(get(FSDS.format(q=q), identity)))
        except (urllib.error.URLError, OSError) as e:
            print(f"  {q}: {e}")
            continue
        with zf.open("sub.txt") as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, "utf-8", errors="replace"),
                                      delimiter="\t"):
                if row.get("cik") and (row.get("sic") or "").strip():
                    sic.setdefault(int(row["cik"]), row["sic"].strip())
        used.append(q)
        if len(used) == 3:
            break
    if len(used) < 3:
        print(f"Only {len(used)} quarters read; not writing.", file=sys.stderr)
        return 1

    # guard: tickers that a differently named (usually foreign) company also uses.
    # The page applies a sector to such a ticker only when the row's name agrees.
    mapping, guard, rejected, missing = {}, {}, 0, 0
    over = load_overrides()
    for t, names in holding_names().items():
        k = norm(t)
        entry = tick.get(k)
        if not entry:
            missing += 1
            continue
        agree = [n for n in names if n and names_agree(n, entry[1])]
        if len(agree) < len([n for n in names if n]):
            guard[k] = name_key(entry[1])
        if not agree:
            rejected += 1
            continue
        s = sic_sector(sic.get(entry[0], ""))
        if s and s != "Other":
            mapping[k] = s
        else:
            missing += 1
    guard = {k: v for k, v in guard.items() if k in mapping or k in over}
    if len(mapping) < 2000:
        print(f"Only {len(mapping)} tickers mapped; not writing.", file=sys.stderr)
        return 1

    labels = sorted(set(mapping.values()))
    data = {"quarters": used, "labels": labels, "guard": dict(sorted(guard.items())),
            "map": {t: labels.index(s) for t, s in sorted(mapping.items())}}
    OUT.write_text(
        "/* Built by pipeline/build_sectors.py from SEC SIC codes. Not GICS. Do not edit;\n"
        "   corrections go in sector-overrides.js. */\n"
        "window.LT_SECTORS = " + json.dumps(data, separators=(",", ":")) + ";\n")
    print(f"mapped {len(mapping)}, name mismatch {rejected}, no SIC or CIK {missing}, "
          f"{OUT.stat().st_size} bytes, guarded {len(guard)}, quarters {' '.join(used)}")

    agg = Counter()
    for h in json.loads((HOLDINGS / "VFIAX.json").read_text())["holdings"]:
        k = norm(h.get("ticker"))
        ok = k not in guard or names_agree(h.get("name") or "", guard[k])
        agg[(ok and (over.get(k) or mapping.get(k))) or "Unclassified"] += h.get("pct_value") or 0
    print("\nVFIAX split")
    for s, w in agg.most_common():
        print(f"  {w:5.1f}%  {s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

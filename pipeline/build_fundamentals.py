"""Write data/fundamentals.json: annual figures from each company's latest 10-K.

Source: the SEC's quarterly Financial Statement Data Sets (sub, num, pre).
Companies are joined ticker -> CIK exactly as build_sectors.py does, including
its name check, because foreign listings reuse US tickers.

A wrong number is worse than none, so a figure is dropped, never estimated, when:
  - it is not a whole-company value (it has segments or a co-registrant)
  - it is not in US dollars, or not for the 10-K's own fiscal year end
  - revenue is not on the face of the income statement
  - two different values are filed for the same tag and period
One revenue tag is chosen per filing and used for every year, so a change of
tag is never shown as growth. Foreign filers (20-F, 40-F) are not covered.

Usage: SEC_IDENTITY=... python3 pipeline/build_fundamentals.py [--cache DIR]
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
import zipfile
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_sectors import holding_names, name_key, names_agree, norm  # noqa: E402
from probe_sectors import FSDS, QUARTERS, TICKERS, get  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "fundamentals.json"
NEED = 4  # four quarters of filings hold one 10-K from every filer

# Order matters. Banks file gross "Revenues" beside the net figure they report.
REVENUE = ("RevenuesNetOfInterestExpense", "Revenues", "SalesRevenueNet",
           "RegulatedAndUnregulatedOperatingRevenue",
           "RevenueFromContractWithCustomerExcludingAssessedTax",
           "RevenueFromContractWithCustomerIncludingAssessedTax")
# These tags often cover part of revenue: a bank's fees, a landlord's services.
PARTIAL = set(REVENUE[-2:])
TOTAL_LINE = re.compile(r"^total\b(?!.*\b(costs?|expenses?|income|other|deductions?)\b).*\b(revenues?|net sales)\b", re.I)
# A new parent takes the ticker before it files a 10-K. Hand-checked, old CIK.
PREDECESSOR = {2115436: 34088}  # ExxonMobil Holdings Corp <- Exxon Mobil Corp, 2026
FLOW = {
    "ni": ("NetIncomeLoss", "ProfitLoss"),
    "ocf": ("NetCashProvidedByUsedInOperatingActivities",),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"),
}
POINT = {
    "assets": ("Assets",),
    "liab": ("Liabilities",),
    "eq": ("StockholdersEquity",),
    "eqall": ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",),
    "le": ("LiabilitiesAndStockholdersEquity",),
    "ca": ("AssetsCurrent",),
    "cl": ("LiabilitiesCurrent",),
    "cash": ("CashAndCashEquivalentsAtCarryingValue",),
}
TAGS = set(REVENUE) | {t for g in (FLOW, POINT) for v in g.values() for t in v}


def rows(zf, name):
    with zf.open(name) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, "utf-8", errors="replace"),
                                  delimiter="\t", quoting=csv.QUOTE_NONE)


def load(q, identity, cache):
    path = cache / f"{q}.zip" if cache else None
    if path and path.exists():
        return zipfile.ZipFile(path)
    data = get(FSDS.format(q=q), identity)
    if path:
        path.write_bytes(data)
    return zipfile.ZipFile(io.BytesIO(data))


def year_back(ddate, n):
    return str(int(ddate[:4]) - n), ddate[4:6]


def series(vals, tag, end, qtrs, years):
    """Values for the fiscal year end and the years before it, newest first.
    Year ends drift by days (52/53-week years), so prior years match to a month."""
    out = []
    for n in range(years):
        y, m = year_back(end, n)
        if n == 0:
            hit = [end] if (tag, end, qtrs) in vals else []
        else:
            near = {(y, m)}
            i = int(y) * 12 + int(m) - 1
            near |= {(str((i + d) // 12), f"{(i + d) % 12 + 1:02d}") for d in (-1, 1)}
            hit = [d for (t, d, k) in vals if t == tag and k == qtrs and (d[:4], d[4:6]) in near]
        got = {vals[(tag, d, qtrs)] for d in hit}
        out.append(got.pop() if len(got) == 1 else None)   # none, or a conflict: no figure
    while out and out[-1] is None:
        out.pop()
    return out


def first(vals, tags, end, qtrs, years):
    for t in tags:
        s = series(vals, t, end, qtrs, years)
        if s and s[0] is not None:
            return s
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=pathlib.Path)
    a = ap.parse_args()
    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2

    tick = {}
    for r in json.loads(get(TICKERS, identity)).values():
        t = norm(r.get("ticker"))
        if t and r.get("cik_str") is not None:
            tick.setdefault(t, (int(r["cik_str"]), str(r.get("title") or "")))
    want, guard, mismatch = {}, {}, 0
    for t, names in holding_names().items():
        k = norm(t)
        if k not in tick:
            continue
        named = [n for n in names if n]
        agree = [n for n in named if names_agree(n, tick[k][1])]
        if not agree:
            mismatch += 1
            continue
        if len(agree) < len(named):
            guard[k] = name_key(tick[k][1])
        want[k] = PREDECESSOR.get(tick[k][0], tick[k][0])
    ciks = set(want.values())

    sic = {}
    best, used = {}, []      # cik -> (period, filed, adsh, quarter)
    zips = {}
    for q in QUARTERS:
        try:
            zf = load(q, identity, a.cache)
        except (urllib.error.URLError, OSError) as e:
            print(f"  {q}: {e}")
            continue
        for s in rows(zf, "sub.txt"):
            if s["form"] != "10-K" or int(s["cik"]) not in ciks or not s["period"]:
                continue
            key = (s["period"], s["filed"], s["adsh"], q)
            if key > best.get(int(s["cik"]), ("",)):
                best[int(s["cik"])] = key
                sic[int(s["cik"])] = int(s["sic"] or 0)
        zips[q] = zf
        used.append(q)
        if len(used) == NEED:
            break
    if len(used) < NEED:
        print(f"Only {len(used)} quarters read; not writing.", file=sys.stderr)
        return 1

    vals, clash, face, totals = defaultdict(dict), set(), defaultdict(set), defaultdict(set)
    for q, zf in zips.items():
        mine = {b[2] for b in best.values() if b[3] == q}
        for p in rows(zf, "pre.txt"):
            if p["adsh"] in mine and p["stmt"] in ("IS", "CI"):
                if p["tag"] in REVENUE:
                    face[p["adsh"]].add(p["tag"])
                if TOTAL_LINE.search(p["plabel"] or ""):
                    totals[p["adsh"]].add(p["tag"])
        for n in rows(zf, "num.txt"):
            if (n["adsh"] not in mine or (n["tag"] not in TAGS and n["tag"] not in totals[n["adsh"]]) or n["uom"] != "USD"
                    or n.get("segments") or n.get("coreg") or not n["value"]
                    or n["qtrs"] not in ("0", "4")):
                continue
            k = (n["tag"], n["ddate"], n["qtrs"])
            v = float(n["value"])
            old = vals[n["adsh"]].setdefault(k, v)
            if old != v:
                clash.add((n["adsh"], k))
    for adsh, k in clash:
        vals[adsh].pop(k, None)

    out, why = {}, Counter()
    for cik, (period, filed, adsh, _) in best.items():
        v = vals.get(adsh)
        if not v:
            why["no USD figures"] += 1
            continue
        r = {"end": period, "filed": filed}
        # A partial tag counts only outside finance and property, and only when
        # no larger line on the statement calls itself total revenue.
        top = max((v.get((t, period, "4"), 0) for t in totals[adsh]), default=0)
        allowed = [t for t in REVENUE if t in face[adsh] and not (
            t in PARTIAL and (6000 <= sic[cik] <= 6799 or top > v.get((t, period, "4"), 0) + 1))]
        rev = first(v, allowed, period, "4", 3)
        if not rev and face[adsh]:
            why["revenue tag covers only part"] += 1
        if rev:
            r["rev"] = rev
        for k, tags in FLOW.items():
            s = first(v, tags, period, "4", 3)
            if s:
                r[k] = s
        for k, tags in POINT.items():
            s = first(v, tags, period, "0", 1)
            if s:
                r[k] = s[0]
        # many filers never tag total liabilities; it is assets less all equity
        if "liab" not in r and "assets" in r and ("eqall" in r or "eq" in r):
            r["liab"] = r["assets"] - r.get("eqall", r.get("eq"))
            r["derived"] = 1
        # the balance sheet must balance, or none of it is used
        if "le" in r and "assets" in r and abs(r["le"] - r["assets"]) > 1:
            why["balance sheet does not balance"] += 1
            for k in list(POINT) + ["derived"]:
                r.pop(k, None)
        r.pop("le", None)
        r.pop("eqall", None)
        if "ni" not in r and "assets" not in r:
            why["neither income nor assets"] += 1
            continue
        out[cik] = r

    if len(out) < 2000:
        print(f"Only {len(out)} companies; not writing.", file=sys.stderr)
        return 1
    tickers = {t: c for t, c in sorted(want.items()) if c in out}
    doc = {"quarters": used, "guard": {t: g for t, g in sorted(guard.items()) if t in tickers},
           "t": tickers, "c": {str(c): out[c] for c in sorted(set(tickers.values()))}}
    text = json.dumps(doc, separators=(",", ":")).replace(".0,", ",").replace(".0]", "]").replace(".0}", "}")
    json.loads(text)
    OUT.write_text(text)
    n = len(doc["c"])
    print(f"tickers {len(tickers)}, companies {n}, {len(text)//1024} KB, name mismatch {mismatch}, "
          f"no 10-K {len(ciks) - len(best)}, clashes {len(clash)}, quarters {' '.join(used)}")
    print("dropped:", dict(why))
    print("have:", {k: sum(k in r for r in doc["c"].values()) for k in
                    ("rev", "ni", "ocf", "capex", "assets", "liab", "eq", "ca", "cl", "cash")})
    return 0


if __name__ == "__main__":
    sys.exit(main())

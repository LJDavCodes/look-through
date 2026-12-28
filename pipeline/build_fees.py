"""Write data/fees.json: each fund share class's yearly expense ratio, in percent.

Source: the SEC's quarterly Mutual Fund Prospectus Risk/Return data sets, the fee
table of each prospectus. Joined ticker -> share class id from the SEC's own
list, never by name, because classes of one fund charge different fees.

The figure is the net expense ratio when the table has one (after a fee waiver),
else the total. It comes from the class's latest filing. A fee is dropped, never
estimated, when:
  - one filing gives two different values for the class
  - it disagrees with the dollar cost on $10,000 in the same filing, which
    catches a fee tagged in the wrong unit
SPY and MDY are unit trusts and file no such table, so their fee is read from the
text of their latest prospectus, and kept only if its parts add up to its total.

Also writes data/returns.json for the Mixes page: ten calendar years of returns
for the broad index funds in BLOCKS, from the bar chart of the same prospectuses.
A fund is left out, never patched, when a year is missing, when one filing gives
two values for a year, or when the years do not compound to the five or ten year
average the same filing prints.

Usage: SEC_IDENTITY=... python3 pipeline/build_fees.py [--cache DIR]
"""
import argparse
import csv
import datetime
import io
import json
import html
import os
import pathlib
import re
import sys
import urllib.error
import zipfile
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from probe_sectors import get  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "fees.json"
RETURNS = ROOT / "data" / "returns.json"
URL = ("https://www.sec.gov/files/dera/data/mutual-fund-prospectus-risk/"
       "return-summary-data-sets/%s_rr1.zip")
CLASSES = "https://www.sec.gov/files/company_tickers_mf.json"
NEED = 5       # prospectuses are yearly; one spare quarter covers a late filer
TRUSTS = {"SPY": 884394, "MDY": 936958}
PAST = 9       # returns reach back further: newer filings can leave out early years
FLOOR = 1000   # fewer fees than this means the format changed: keep the old file
GROSS, NET, YEAR1 = "ExpensesOverAssets", "NetExpensesOverAssets", "ExpenseExampleYear01"
LOADS = ("MaximumSalesChargeImposedOnPurchasesOverOfferingPrice",
         "MaximumDeferredSalesChargeOverOfferingPrice", "MaximumDeferredSalesChargeOverOther",
         "MaximumCumulativeSalesChargeOverOfferingPrice", "MaximumCumulativeSalesChargeOverOther")
TAGS = {GROSS, NET, YEAR1, *LOADS}
BAR, AVG = "AnnlRtrPct", "AvgAnnlRtrPct"
SPAN = 10
NAV = ("", "BasedonNAV")   # an ETF also prints returns after tax and at market price
# Hand-kept: index funds that track one broad slice of the market each.
BLOCKS = {
    "large": "VOO IVV FXAIX SWPPX VFIAX",
    "mid": "VO IJH SCHM IWR SPMD FSMDX",
    "small": "VB IJR IWM SCHA SPSM VTWO FSSNX",
    "intl": "VXUS IXUS VEA IEFA EFA SCHF SPDW VTIAX FTIHX SWISX",
    "em": "VWO IEMG EEM SCHE SPEM",
    "bond": "BND AGG FXNAX VBTLX",
    "short": "BSV VGSH SHY",
    "Information Technology": "XLK VGT", "Financials": "XLF", "Health Care": "XLV VHT",
    "Energy": "XLE", "Industrials": "XLI", "Consumer Staples": "XLP",
    "Consumer Discretionary": "XLY", "Utilities": "XLU", "Materials": "XLB",
    "Real Estate": "XLRE VNQ", "Communication Services": "XLC",
}


def quarters():
    today = datetime.date.today()
    y, q = today.year, (today.month - 1) // 3 + 1
    while True:
        yield f"{y}q{q}"
        q -= 1
        if q == 0:
            y, q = y - 1, 4


def rows(z, name):
    return csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8", errors="replace"),
                          delimiter="\t", quoting=csv.QUOTE_NONE)


def fetch(identity, cache):
    got, tried = [], 0
    for q in quarters():
        if len(got) == PAST or tried == PAST + 3:
            break
        tried += 1
        path = cache / f"{q}.zip" if cache else None
        if path and path.exists():
            got.append((q, path.read_bytes()))
            continue
        try:
            data = get(URL % q, identity)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                continue   # not published yet
            raise
        if path:
            path.write_bytes(data)
        got.append((q, data))
    return got


def trust_fee(cik, identity):
    """(fee as a fraction, filing date) from a unit trust's latest prospectus, or None."""
    feed = get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&type=485BPOS"
               f"&count=10&output=atom&CIK={cik}", identity).decode("utf-8", "replace")
    link = re.search(r"<filing-href>([^<]+)-index\.htm", feed)
    day = re.search(r"<filing-date>(\d{4})-(\d\d)-(\d\d)", feed)
    if not link or not day:
        return None
    text = get(link[1] + ".txt", identity).decode("utf-8", "replace")
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
    table = re.search(r"Current Estimated Annual Trust Ordinary Operating Expenses As a %"
                      r"(.{0,400}?)Total ([\d.]+) ?%", text)
    if not table:
        return None
    parts = [float(x) for x in re.findall(r"([\d.]+) ?%", table[1])]
    if len(parts) < 3 or abs(sum(parts) - float(table[2])) > 0.011:
        return None
    return float(table[2]) / 100, "".join(day.groups())


def build_returns(cls, facts):
    """facts: (class, when, filing) -> {"bar": {year: values}, "avg": {(year, span): values}}"""
    # Each year comes from the newest filing that states it: some filings tag only
    # part of their chart. The ten-year average below checks the joined record.
    latest = defaultdict(lambda: {"bar": {}, "avg": {}})
    for (k, w, a), f in sorted(facts.items(), key=lambda x: x[0][1]):
        for part in ("bar", "avg"):
            latest[k][part].update(f[part])
    # Early in a year only some funds have filed the year before. Use the newest
    # year most of them have reached.
    last = sorted(max(f["bar"]) for f in latest.values() if f["bar"])
    end = last[len(last) // 2]
    years = list(range(end - SPAN + 1, end + 1))
    names = {r["t"]: r["n"] for r in json.loads((ROOT / "data/search-index.json").read_text())["entries"]
             if r["k"] == "fund"}
    funds, why, checked = {}, {}, 0
    for block, tickers in BLOCKS.items():
        for t in tickers.split():
            hit = latest.get(cls.get(t, ("", ""))[1])
            if not hit or not hit["bar"]:
                why[t] = "no bar chart"
                continue
            bar, avg = hit["bar"], hit["avg"]
            if any(len(bar.get(y, ())) != 1 for y in years):
                why[t] = "years missing or doubled: " + " ".join(str(y) for y in years if len(bar.get(y, ())) != 1)
                continue
            r = [next(iter(bar[y])) for y in years]
            bad = False
            for span in (5, 10):
                said = avg.get((end, span))
                if not said:
                    continue
                grow = 1
                for v in r[-span:]:
                    grow *= 1 + v
                if min(abs(grow ** (1 / span) - 1 - v) for v in said) > 0.0015:
                    bad = True
                checked += 1
            if bad:
                why[t] = "disagrees with its printed average"
                continue
            funds[t] = {"b": block, "n": names.get(t, t), "r": [round(v * 100, 2) for v in r]}
    print(f"returns {years[0]}-{years[-1]}: {len(funds)} funds, {checked} averages checked")
    for t, v in why.items():
        print(f"  left out {t}: {v}")
    lost = {"large", "mid", "small", "intl", "em", "bond", "short"} - {f["b"] for f in funds.values()}
    if lost:
        print("ERROR: no fund with a full record for", *sorted(lost), "- the old returns file is kept.", file=sys.stderr)
        return False
    RETURNS.write_text(json.dumps({"years": years, "funds": funds}, separators=(",", ":")) + "\n")
    return True


def covered():
    """Every ticker the site can read, share classes included."""
    out = set(json.loads((ROOT / "data/holdings/manifest.json").read_text())["funds"])
    for a, b in json.loads((ROOT / "pipeline/series_aliases.json").read_text()).items():
        out |= {a, b}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache")
    args = ap.parse_args()
    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2
    cache = pathlib.Path(args.cache) if args.cache else None

    listing = json.loads(get(CLASSES, identity))
    at = {k: listing["fields"].index(k) for k in ("seriesId", "classId", "symbol")}
    want = covered()
    cls = {r[at["symbol"]]: (r[at["seriesId"]], r[at["classId"]]) for r in listing["data"] if r[at["symbol"]] in want}
    in_series = defaultdict(set)
    for r in listing["data"]:
        in_series[r[at["seriesId"]]].add(r[at["classId"]])
    ids = {c for _, c in cls.values()} | {s for s, c in cls.values() if len(in_series[s]) == 1}

    got = fetch(identity, cache)
    facts = defaultdict(lambda: defaultdict(set))   # (class, when, filing) -> tag -> values
    past = defaultdict(lambda: {"bar": defaultdict(set), "avg": defaultdict(set)})
    mix = {cls[t][1] for v in BLOCKS.values() for t in v.split() if t in cls}
    recent = [q for q, _ in got[:NEED]]
    for q, data in got:
        z = zipfile.ZipFile(io.BytesIO(data))
        # 485APOS and N-1A are proposals; 485BPOS and 497 are in force
        when = {s["adsh"]: s["filed"] + s["accepted"] for s in rows(z, "sub.tsv")
                if s["form"].startswith(("485BPOS", "497"))}
        for n in rows(z, "num.tsv"):
            if n["class"] in mix and n["adsh"] in when and n["value"]:
                f, y = past[n["class"], when[n["adsh"]], n["adsh"]], int(n["ddate"][:4] or 0)
                # older filings name the year in the tag itself; their averages carry no
                # reliable end date, so only the newer ones are used as a check
                old = re.fullmatch(r"AnnualReturn(\d{4})", n["tag"])
                if n["measure"] not in NAV:
                    pass
                elif n["tag"] == BAR:
                    f["bar"][y].add(float(n["value"]))
                elif old:
                    f["bar"][int(old[1])].add(float(n["value"]))
                elif n["tag"] == AVG:
                    f["avg"][y, int(n["qtrs"] or 0) // 4].add(float(n["value"]))
            if q in recent and n["tag"] in TAGS and n["adsh"] in when and n["value"] and n["measure"] == "":
                k = n["class"] or n["series"]
                if k in ids:
                    f = facts[k, when[n["adsh"]], n["adsh"]]
                    f[n["tag"]].add(float(n["value"]))
                    if "ETF" in n["document"]:
                        f["etf " + n["tag"]].add(float(n["value"]))
    latest = {}
    for (k, w, a), f in facts.items():
        if (GROSS in f or NET in f) and (k not in latest or w > latest[k][0]):
            latest[k] = (w, f)

    fees, why = {}, defaultdict(list)
    for t, (s, c) in sorted(cls.items()):
        hit = latest.get(c) or (latest.get(s) if len(in_series[s]) == 1 else None)
        if not hit:
            why["no fee table"].append(t)
            continue
        w, f = hit
        # Vanguard tags an ETF class in the mutual fund prospectus too, with that
        # one's fee. The ETF prospectus is the one that prices an ETF.
        if len(t) <= 4 and ("etf " + GROSS in f or "etf " + NET in f):
            f = {tag: f["etf " + tag] for tag in TAGS if "etf " + tag in f}
        v = f.get(NET) or f[GROSS]
        if len(v) != 1:
            why["two values in one filing"].append(t)
            continue
        rate = next(iter(v))
        if not 0 <= rate <= 0.1:
            why["out of range"].append(t)
            continue
        # The dollar example assumes $10,000 and a 5% return, so year one costs
        # about 1.025 times the fee. A sales charge adds to it.
        if f.get(YEAR1):
            low, high = min(f[YEAR1]), max(f[YEAR1])
            expect = rate * 10250
            load = any(x for tag in LOADS for x in f.get(tag, ()))
            slack = max(3, expect * 0.1)
            if high < expect - slack or (not load and low > expect + slack):
                why["disagrees with its dollar example"].append(t)
                continue
        fees[t] = [round(rate * 100, 3), int(w[:8])]

    for t in sorted(set(TRUSTS) & want):
        try:
            hit = trust_fee(TRUSTS[t], identity)
        except (urllib.error.URLError, OSError) as e:
            print(f"  {t}: {e}")
            hit = None
        if hit:
            fees[t] = [round(hit[0] * 100, 4), int(hit[1])]
        else:
            why["trust prospectus not readable"].append(t)

    print("quarters:", ", ".join(q for q, _ in got))
    print(f"tickers on the site: {len(want)}, with a share class id: {len(cls)}, fees: {len(fees)}")
    print("no class id:", " ".join(sorted(want - set(cls) - set(fees))))
    for k, v in why.items():
        print(f"{k}: {len(v)}", " ".join(v[:25]))
    if len(got) < NEED or len(fees) < FLOOR:
        print("ERROR: too little data. The old file is kept.", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps({"quarters": recent, "fees": fees}, separators=(",", ":")) + "\n")
    print("wrote", OUT.stat().st_size, "bytes")
    return 0 if build_returns(cls, past) else 1


if __name__ == "__main__":
    sys.exit(main())

"""Write data/dividends.json: what each US company paid per share, and a yield.

Two SEC sources, joined through data/fundamentals.json (ticker -> CIK -> 10-K):
  - dividends per share for the fiscal year, from the company's latest 10-K
  - a share price: value / shares held, in the newest N-PORT filing of a total
    market index fund. It is the price on that filing's date, not today's.
yield = last fiscal year's dividends per share / that price.

A wrong yield is worse than none. Visa tags one quarter's dividend as the year's, so
no per-share figure stands alone:
  - it has to agree, within 15%, with the cash paid to common shareholders divided by
    the average share count of the same 10-K. If two different cash totals agree with
    each other and not with it, the calculated figure is used
  - a company that files only a cash total gets the calculated figure, marked "c". A
    total that could include preferred dividends is not used
  - the share count behind it has to fit the shares the index fund holds
A yield is dropped, never estimated, when no such check is possible, and when:
  - the fund's own share count moved by more than a third between the fiscal year end
    and the price date. That is how a stock split shows
  - the result is over 20%, or over 8% when worked out from a total: a one-off payout, a
    price that fell away, or money sent to a parent before a spin-off
"No dividend" is a finding, so a company counts as paying none only when its 10-K
holds no amount at all under any tag that could be a dividend to shareholders.

Usage: SEC_IDENTITY=... python3 pipeline/build_dividends.py [--cache DIR]
"""
import argparse
import json
import os
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_fundamentals import load, rows, series  # noqa: E402
from build_sectors import norm  # noqa: E402
from probe_sectors import get  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "dividends.json"
MARKET, SERIES = "VTSAX", "S000002848"   # Vanguard Total Stock Market Index Fund
BACK = 6            # quarterly filings: enough to reach the oldest fiscal year end in use
FLOOR = 600         # fewer yields than this means the format changed: keep the old file
PER_SHARE = ("CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid")
COMMON = ("PaymentsOfDividendsCommonStock", "DividendsCommonStockCash", "DividendsCommonStock")
MIXED = ("PaymentsOfDividends", "DividendsCash", "Dividends", "PaymentsOfOrdinaryDividends")   # common only when no preferred is filed
SHARES = ("WeightedAverageNumberOfSharesOutstandingBasic", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted")
PREFERRED = re.compile(r"Prefer(red|ence).*(Dividend|Distribution)|(Dividend|Distribution).*Prefer(red|ence)")
# Money that is not a dividend to common shareholders, or not money at all
OTHER = re.compile(r"Income|Receiv|Preferred|Preference|Minority|Noncontrolling|EquityMethod|Rate|Yield|"
                   r"Received|Restrict|Proceeds|Number|Period|Term|Affiliate|Subsidiar|Tax|Statutory|Without", re.I)
SHAREHOLDER = re.compile(r"Dividend|Distribution(s)?(Made|Paid|To|Per|Declared)", re.I)
NS = "{http://www.sec.gov/edgar/nport}"


def market(identity, cache):
    """[(period, {(cusip, name, lei): [(shares, value, weight)]})], newest first, one per period"""
    feed = get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&type=NPORT-P"
               f"&count=20&output=atom&CIK={SERIES}", identity).decode("utf-8", "replace")
    out = {}
    for link in re.findall(r"<filing-href>([^<]+)/[^/<]+-index\.htm", feed):
        if len(out) == BACK:
            break
        path = cache / (link.rsplit("/", 1)[1] + ".xml") if cache else None
        if path and path.exists():
            raw = path.read_bytes()
        else:
            raw = get(link + "/primary_doc.xml", identity)
            if path:
                path.write_bytes(raw)
        root = ET.fromstring(raw)
        period = root.findtext(f".//{NS}repPdDate")
        got = defaultdict(list)
        for h in root.iter(NS + "invstOrSec"):
            t = {k: h.findtext(NS + k) or "" for k in ("name", "lei", "cusip", "balance", "units", "valUSD", "pctVal", "assetCat")}
            if t["assetCat"] == "EC" and t["units"] == "NS" and float(t["balance"] or 0) > 0 and float(t["valUSD"] or 0) > 0:
                got[t["cusip"], t["name"], t["lei"]].append((float(t["balance"]), float(t["valUSD"]), float(t["pctVal"])))
        out.setdefault(period, got)      # the newest filing for a period comes first
    return sorted(out.items(), reverse=True)


def quarter(args):
    q, identity, cache, want = args      # want: (cik, period, filed)
    zf, mine = load(q, identity, cache), {}
    for s in rows(zf, "sub.txt"):
        k = (int(s["cik"]), s["period"], s["filed"])
        if s["form"] == "10-K" and k in want:
            mine[s["adsh"]] = k
    vals, some, preferred = defaultdict(lambda: defaultdict(set)), set(), set()
    for n in rows(zf, "num.txt"):
        k, tag = mine.get(n["adsh"]), n["tag"]
        if not k or not n["value"] or n.get("coreg"):
            continue
        shares = tag in SHARES
        if not shares and not SHAREHOLDER.search(tag):
            continue
        v, seg = float(n["value"]), n.get("segments") or ""
        if v > 0 and n["qtrs"] != "0" and n["ddate"] == k[1]:
            if PREFERRED.search(tag):
                preferred.add(k)
            if not shares and not OTHER.search(tag):
                some.add(k)
        if n["qtrs"] != "4" or n["uom"] != ("shares" if shares else "USD"):
            continue
        if not seg:
            vals[k][tag, n["ddate"], 0].add(v)
        elif (re.fullmatch(r"ClassOfStock=[^;=]+;?", seg) if tag in PER_SHARE else
              re.fullmatch(r"EquityComponents=RetainedEarnings;?", seg) if tag in COMMON + MIXED else None):
            vals[k][tag, n["ddate"], 1].add(v)
    out = {}
    for k in mine.values():
        flat = {}
        for level in (1, 0):             # the whole-company figure wins over a narrower one
            for (tag, d, lv), got in vals[k].items():
                if lv == level:
                    if len(got) == 1:
                        flat[tag, d, "4"] = next(iter(got))
                    else:
                        flat.pop((tag, d, "4"), None)
        line = lambda t: (lambda g: g if g and g[0] else [])(series(flat, t, k[1], "4", 3))
        said = next((g for g in map(line, PER_SHARE) if g), [])
        count = next((g for g in map(line, SHARES) if g), [])
        cash = [g for g in map(line, COMMON + (() if k in preferred else MIXED)) if g]
        out[k] = (said, cash, count[0] if count else None, k in some)
    return out


def per_share(said, cash, count):
    """(dividends per share by year, how it was checked): "filed", "calc", or None when it fails"""
    near = lambda a, b: abs(a / b - 1) <= 0.15
    calc = [c[0] / count for c in cash] if count else []
    if said:
        if any(near(said[0], c) for c in calc):
            return said, "filed"
        if len(calc) > 1 and any(near(a, b) for i, a in enumerate(calc) for b in calc[i + 1:]):
            return [calc[0]], "calc"
        return (said, None) if not calc else ([], None)
    if calc and all(near(calc[0], c) for c in calc):
        return [calc[0]], "calc"
    return [], None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", type=pathlib.Path)
    a = ap.parse_args()
    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2
    fin = json.loads((ROOT / "data/fundamentals.json").read_text())
    want = {(int(c), f["end"], f["filed"]) for c, f in fin["c"].items()}
    found = {}
    with ProcessPoolExecutor(2) as pool:
        for part in pool.map(quarter, [(q, identity, a.cache, want) for q in fin["quarters"]]):
            found.update(part)

    held = json.loads((ROOT / f"data/holdings/{MARKET}.json").read_text()) if (
        ROOT / f"data/holdings/{MARKET}.json").exists() else None
    books = market(identity, a.cache)
    if held:                             # the row's weight ties its ticker to its price
        books = [b for b in books if b[0] <= held["as_of"]]
    if not held or not books or books[0][0] != held["as_of"]:
        print("ERROR: the market fund's holdings and its filing are not the same period.", file=sys.stderr)
        return 1
    day, now = books[0]
    price, bad = {}, set()
    lots = defaultdict(list)
    for (cusip, name, lei), got in now.items():
        for shares, value, weight in got:
            lots[name].append((lei, weight, cusip, value / shares, shares))
    for h in held["holdings"]:
        t = norm(h["ticker"])
        hit = [x for x in lots.get(h["name"], ()) if h["pct_value"] is not None and abs(x[1] - h["pct_value"]) < 1e-9
               and (not h["lei"] or x[0] == h["lei"])]
        if not t or not hit:
            continue
        if t in price or len(hit) > 1:
            bad.add(t)
        price[t] = hit[0][2:]
    for t in bad:
        price.pop(t, None)
    past = [(p, {c: sum(x[0] for x in g) for (c, _, _), g in b.items()}) for p, b in books]

    # The index fund holds about the same slice of every company. The middle slice
    # turns its holding into a rough share count, enough to catch a wrong unit.
    def then(t, f):
        end = f"{f['end'][:4]}-{f['end'][4:6]}-{f['end'][6:]}"
        return next((b for p, b in past if p <= end), {}).get(price[t][0]) if t in price else None
    slices = []
    for t, cik in fin["t"].items():
        f = fin["c"][str(cik)]
        hit = found.get((cik, f["end"], f["filed"]))
        if hit and hit[2] and then(t, f):
            slices.append(then(t, f) / hit[2])
    slices.sort()
    middle = slices[len(slices) // 2]

    out, why = {}, Counter()
    for t, cik in fin["t"].items():
        f = fin["c"][str(cik)]
        if (cik, f["end"], f["filed"]) not in found:
            why["10-K not read"] += 1
            continue
        said, cash, count, some = found[cik, f["end"], f["filed"]]
        if not said and not cash:
            if some:
                why["pays, amount not clear"] += 1
            else:
                out[t] = 0               # no dividend of any kind in its 10-K
            continue
        d, how = per_share(said, cash, count)
        old = then(t, f)
        if d and how is None and cash and old:       # no share count filed: use the fund's
            if 0.3 < old / middle / (cash[0][0] / d[0]) < 2:
                how = "filed"
        elif how and old and not 0.1 < old / middle / count < 3:
            d, how = [], None
        if not how:
            why["pays, but its figures do not confirm each other" if cash and said else "pays, amount not confirmed"] += 1
            continue
        # A total can hold money sent to a former parent before a spin-off, or a one-off.
        # Past this size a worked-out figure says little about what a holder gets.
        if how == "calc" and (d[0] < 0.005 or t not in price or d[0] / price[t][1] > 0.08):
            why["pays, amount worked out but unusual"] += 1
            continue
        rec = out[t] = {"d": [round(v, 4) if v is not None else None for v in d]}
        if how == "calc":
            rec["c"] = 1
        if t not in price:
            why["no yield: no price in the market fund"] += 1
            continue
        y = d[0] / price[t][1] * 100
        if not old:
            why["no yield: no share count to check for a split"] += 1
        elif not 0.67 < price[t][2] / old < 1.5:
            why["no yield: share count jumped"] += 1
        elif y > 20:
            why["no yield: over 20%"] += 1
        else:
            rec["y"] = round(y, 4)
    print(f"the fund holds {middle * 100:.2f}% of a typical company")
    n = Counter("none" if v == 0 else "yield" if "y" in v else "amount only" for v in out.values())
    print(f"dividends: {len(out)} of {len(fin['t'])} tickers, {dict(n)}, prices {len(price)} on {day}, filings {len(books)}")
    for k, v in why.most_common():
        print(f"  {k}: {v}")
    if n["yield"] < FLOOR:
        print("ERROR: too few yields. The old file is kept.", file=sys.stderr)
        return 1
    text = json.dumps({"day": day, "guard": {t: g for t, g in fin["guard"].items() if t in out}, "t": out}, separators=(",", ":"))
    text = re.sub(r"(?<=\d)\.0(?=[,\]}])", "", text)
    json.loads(text)
    OUT.write_text(text + "\n")
    print("wrote", OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())

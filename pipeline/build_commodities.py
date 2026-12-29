"""Write data/commodities.json: what a commodity or crypto trust is worth, holds and costs.

These trusts file no holdings with the SEC, but they do file 10-Ks and 10-Qs. From the SEC's
quarterly Financial Statement Data Sets, per ticker in data/commodity-funds.js:
  v     [[date, dollars per share]] at each quarter end, on today's shares
  size  net assets in dollars, and shares, at the newest quarter end
  units ounces or coins held, only for a trust that holds one thing
  cost  one year's expenses over average net assets, in percent, worked out, for the last fiscal year

A figure is dropped, never guessed, when:
  - one filing gives two values for one date
  - shares times value per share is not net assets (the launch price is often filed on a wrong date)
  - a value was filed before the first one that passes that test, or repeats another date's value
  - it is a round launch price, or two filings disagree about that date
  - ounces or coins put the price of one more than 3% from what the other trusts say
Older values move onto today's shares when a later filing restates the same date by a clean ratio.

    SEC_IDENTITY=... python3 pipeline/build_commodities.py [--cache DIR]
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import statistics
import sys
import urllib.error
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_fundamentals import NEED, load, rows  # noqa: E402
from probe_sectors import QUARTERS, TICKERS, get  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "commodities.json"
FLOOR = 50
# Several funds in one filer: the part of the filing that is this fund.
PART = {"CORN": "TeucriumCornFund", "WEAT": "TeucriumWheatFund", "SOYB": "TeucriumSoybeanFund",
        "CPER": "UnitedStatesCopperIndexFund"}
# What each one holds, by hand: (what, how). Metal and coins are the thing itself. Futures are contracts
# that expire and are replaced, so the fund's value drifts away from the price of the thing.
HOLDS = {**dict.fromkeys("GLD GLDM IAU IAUM SGOL AAAU OUNZ".split(), ("Gold", "metal")),
         **dict.fromkeys("SLV SIVR".split(), ("Silver", "metal")), "PPLT": ("Platinum", "metal"), "PALL": ("Palladium", "metal"),
         **dict.fromkeys("DBC GSG".split(), ("A mix of commodities", "futures")), "DBA": ("Farm goods", "futures"),
         "DBP": ("Gold and silver", "futures"), **dict.fromkeys("DBO USO".split(), ("US crude oil", "futures")),
         "BNO": ("Brent crude oil", "futures"), "UGA": ("Gasoline", "futures"), "UNG": ("Natural gas", "futures"),
         "CPER": ("Copper", "futures"), "CORN": ("Corn", "futures"), "WEAT": ("Wheat", "futures"), "SOYB": ("Soybeans", "futures"),
         **dict.fromkeys("IBIT FBTC GBTC BITB BTC HODL BRRR EZBC BTCO BTCW TBIT MSBT".split(), ("Bitcoin", "coins")),
         **dict.fromkeys("ETHA FETH ETHE ETH ETHW ETHV QETH EZET TETH ETHB".split(), ("Ether", "coins")),
         **dict.fromkeys("GSOL BSOL FSOL VSOL TSOL SOEZ".split(), ("Solana", "coins")),
         **dict.fromkeys("XRP TOXR GXRP XRPZ XRPC".split(), ("XRP", "coins")),
         **dict.fromkeys("GDOG TDOG".split(), ("Dogecoin", "coins")), "LTCC": ("Litecoin", "coins"),
         **dict.fromkeys("BITW GDLC NCIQ EZPZ".split(), ("A mix of coins", "coins"))}
VALUE = {"NetAssetValuePerShare", "NetAssetValuePerUnit", "TemporaryEquityRedemptionPricePerShare"}
ASSETS = ("AssetsNet", "FairValueNetAssetLiability", "PartnersCapital", "StockholdersEquity")
SHARES = ("SharesOutstanding", "CommonStockSharesOutstanding", "TemporaryEquitySharesOutstanding", "CapitalUnitsOutstanding",
          "LimitedPartnersCapitalAccountUnitsOutstanding", "CommonStockSharesIssued", "SharesIssued")
COST = ("InvestmentCompanyExpenseAfterReductionOfFeeWaiverAndReimbursement", "OperatingExpenses", "SponsorFees", "SponsorsFees", "SponsorsFee")
RATIOS = [1.5] + [float(n) for n in range(2, 51)]
RATIOS += [1 / n for n in RATIOS]
QTY = re.compile(r"^(Quantity|NumberOf|CryptoAssetNumberOfUnits(Held)?$|SolanaTokensNumber|InvestmentOwnedBalanceOtherMeasure$|InvestmentOwnedBalanceInQuantity)", re.I)
NOT_UNITS = {"USD", "shares", "pure", "contract", "creationunits", "usd/item"}


def month_end(d):
    return d[4:] in ("0131", "0228", "0229", "0331", "0430", "0531", "0630", "0731", "0831", "0930", "1031", "1130", "1231")


def one(vals):
    """the single value, or None when there are none or they differ"""
    s = {float(v) for v in vals}
    return s.pop() if len(s) == 1 else None


def values(filings, why):
    """{date: value per share}, newest filing first, moved onto today's shares"""
    out, sure, bad, own = {}, set(), set(), set()
    for f in filings:
        got = {}
        for d, v in f["value"].items():
            x = one(v)
            if x is None:
                why["two values for one date"] += 1
            elif x > 0 and month_end(d):
                got[d] = x
        both = [out[d] / got[d] for d in got if d in out]
        ratio = statistics.median(both) if both else 1
        if both and abs(ratio - 1) > 0.02:       # a split since: the same date, a different number
            near = min(RATIOS, key=lambda r: abs(r / ratio - 1))
            if abs(near / ratio - 1) > 0.02:
                bad |= {d for d in got if d in out and abs(got[d] / out[d] - 1) > 0.02}
                why["restated, not a clean split"] += 1
                continue
            ratio = near
            why["filings moved onto a split"] += 1
        elif not both and out:
            why["filing shares no date with the newer ones"] += 1
            continue
        else:
            ratio = 1
        if f["period"] in got:
            own.add(f["period"])
        for d, x in got.items():
            if d in out and abs(x * ratio / out[d] - 1) > 0.02:
                bad.add(d)                       # two filings disagree about this date alone
            fits = any(abs(x * n / a - 1) < 0.01 for n in f["shares"].get(d, ()) for a in f["assets"].get(d, ()) if a > 0)
            if fits:
                sure.add(d)
            out.setdefault(d, x * ratio)
    if not sure:
        return {}
    first = min(sure)
    seen = Counter(round(v, 4) for v in out.values())
    good = {d: v for d, v in out.items() if d >= first and d not in bad and (d in own or seen[round(v, 4)] == 1)}
    while good and good[min(good)] in (20, 25, 50, 100):    # the launch price, not a market value
        del good[min(good)]
    return good


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=pathlib.Path)
    a = ap.parse_args()
    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2
    tick = {str(r["ticker"]).upper(): int(r["cik_str"]) for r in json.loads(get(TICKERS, identity)).values()}
    ours = [t for t in re.findall(r"^\s+([A-Z]+):\{filesNport:false", (ROOT / "data/commodity-funds.js").read_text(), re.M) if t in tick]
    missing = [t for t in ours if t not in HOLDS]
    if missing:
        print("left out, add them to HOLDS:", missing)
    owner = defaultdict(list)
    for t in ours:
        if t in HOLDS:
            owner[tick[t]].append(t)

    why, filings, used = Counter(), defaultdict(list), 0
    for q in QUARTERS:
        try:
            zf = load(q, identity, a.cache)
        except (urllib.error.URLError, OSError) as e:
            print(f"  {q}: {e}")
            continue
        subs = {}
        for s in rows(zf, "sub.txt"):
            if int(s["cik"]) in owner and s["form"] in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
                subs[s["adsh"]] = {t: {"form": s["form"], "period": s["period"], "filed": s["filed"], "value": defaultdict(set), "assets": defaultdict(set),
                                       "shares": defaultdict(set), "cost": defaultdict(set), "units": defaultdict(set)} for t in owner[int(s["cik"])]}
        for n in rows(zf, "num.txt"):
            if n["adsh"] not in subs or not n["value"]:
                continue
            seg, co = n.get("segments") or "", n.get("coreg") or ""
            for t, f in subs[n["adsh"]].items():
                p = PART.get(t)
                whole = (seg.rstrip(";").split("=")[-1] == p and seg.count("=") == 1 and co in ("", p)) if p else not seg and not co
                v, tag, day = float(n["value"]), n["tag"], n["ddate"]
                if whole and n["qtrs"] == "0":
                    if tag in VALUE:
                        f["value"][day].add(v)
                    elif tag in ASSETS and n["uom"] == "USD":
                        f["assets"][day].add(v)
                    elif tag in SHARES:
                        f["shares"][day].add(v)
                elif whole and n["qtrs"] == "4" and tag in COST and n["uom"] == "USD":
                    f["cost"][day, tag].add(v)
                if n["qtrs"] == "0" and QTY.match(tag) and n["uom"].lower() not in NOT_UNITS and v > 0 and "Seed" not in seg:
                    f["units"][day].add(v)
        for fs in subs.values():
            for t, f in fs.items():
                filings[t].append(f)
        used += 1
        if used == NEED:
            break
    if used < NEED:
        print(f"Only {used} quarters read. The old file is kept.", file=sys.stderr)
        return 1

    out = {}
    for t, fs in sorted(filings.items()):
        fs.sort(key=lambda f: (f["period"], f["filed"]), reverse=True)
        v = values(fs, why)
        if len(v) < 2:
            why["no value that adds up"] += 1
            print("  no values:", t)
            continue
        last = max(v)
        new = next(f for f in fs if last in f["value"])
        size = next(((x, n) for x in new["assets"][last] for n in new["shares"][last] if abs(v[last] * n / x - 1) < 0.01), None) if new["assets"][last] else None
        r = {"what": HOLDS[t][0], "how": HOLDS[t][1], "v": [[f"{d[:4]}-{d[4:6]}-{d[6:]}", float(f"{v[d]:.6g}")] for d in sorted(v)]}
        if size:
            r["size"], r["shares"] = round(size[0]), round(size[1])
        else:
            why["no net assets that add up"] += 1
        units = one(new["units"][last]) if new["units"].get(last) else None
        if units and size and not HOLDS[t][0].startswith(("A mix", "Gold and")) and HOLDS[t][1] != "futures":
            r["units"] = units
        year = next((f for f in fs if f["form"].startswith("10-K")), None)
        if year:
            end = year["period"]
            spent = next((one(year["cost"][end, c]) for c in COST if year["cost"].get((end, c))), None)
            start = f"{int(end[:4]) - 1}{end[4:]}"
            held = {}
            for f in fs:
                for d, x in f["assets"].items():
                    if start <= d <= end and month_end(d) and max(x) > 0:
                        held.setdefault(d, max(x))
            # a fund that grew or shrank fast has no fair average from five dates
            if spent and len(held) >= 5 and max(held.values()) < 3 * min(held.values()):
                c = spent / statistics.mean(held.values()) * 100
                if 0.02 < c < 5:
                    r["cost"], r["year"] = round(c, 2), f"{end[:4]}-{end[4:6]}-{end[6:]}"
        out[t] = r

    price = defaultdict(list)
    for t, r in out.items():
        if "units" in r:
            price[r["what"], r["v"][-1][0]].append(r["size"] / r["units"])
    for t, r in out.items():
        if "units" in r:
            p, all_ = r["size"] / r["units"], price[r["what"], r["v"][-1][0]]
            if len(all_) > 1 and abs(p / statistics.median(all_) - 1) > 0.03:
                print(f"  units left out: {t} puts one at {p:,.2f}, the others at {statistics.median(all_):,.2f}")
                del r["units"]
                why["units disagree with the other trusts"] += 1
    print("trusts:", len(out), "with size:", sum("size" in r for r in out.values()), "units:", sum("units" in r for r in out.values()),
          "cost:", sum("cost" in r for r in out.values()), "newest:", Counter(r["v"][-1][0] for r in out.values()).most_common(3))
    for k, n in why.most_common():
        print(f"  {k}: {n}")
    if len(out) < FLOOR:
        print("ERROR: too few trusts. The old file is kept.", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print("wrote", OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())

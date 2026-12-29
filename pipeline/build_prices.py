"""Write data/prices.json: share prices at each quarter end, from filings, for the Gains page.

A fund files how many shares it holds and what they are worth. One over the other is the
price on that date. Three index funds file for the same quarter ends, so their prices line up:
US (VTSAX), developed markets (SPDW) and emerging markets (SPEM). Prices are in US dollars.

A price is left out, never guessed, when:
  - the row's ticker, name or ID does not tie it to one company in data/holdings
  - the fund's share count jumped in a way that is not a clean split. The fund holds about the
    same slice of every company, so a jump that others do not show is a split or a merger.
A clean split (2 for 1, 1 for 10) moves the older prices onto today's shares.

    SEC_IDENTITY=... python3 pipeline/build_prices.py [--cache DIR]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import re
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_companies import full_name  # noqa: E402
from holdings import load_series_map  # noqa: E402
from probe_sectors import get  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "prices.json"
FUNDS = [("VTSAX", "us"), ("SPDW", "dev"), ("SPEM", "em")]
BACK = 6
FLOOR = {"us": 2500, "dev": 1200, "em": 1200}
SPLITS = sorted({1.5, 2.5, *map(float, range(2, 11)), 12.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0, 50.0, 100.0})
SPLITS = SPLITS + [1 / x for x in SPLITS]
NS = "{http://www.sec.gov/edgar/nport}"
# the page's own company key for each row, so nothing is matched a second way
KEYS = """const {LT,read}=require('./pipeline/engine.js');const o={};
for(const t of process.argv.slice(1)){const j=JSON.parse(read('data/holdings/'+t+'.json'));
o[t]=LT.fromPipeline(j,t).equities.map(e=>[e.name,e.lei||'',e.pct,LT.rowKey(e.ticker)]);}
console.log(JSON.stringify(o));"""


def filings(series, identity, cache):
    """{period: [row]}, one filing per period, newest BACK periods"""
    feed = get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&type=NPORT-P"
               f"&count=20&output=atom&CIK={series}", identity).decode("utf-8", "replace")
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
        if (root.findtext(f".//{NS}seriesId") or series) != series:
            raise SystemExit(f"{link} is not {series}")
        rows = []
        for h in root.iter(NS + "invstOrSec"):
            g = lambda k: h.findtext(NS + k) or ""
            if g("assetCat") != "EC" or g("units") != "NS":
                continue
            n, v = float(g("balance") or 0), float(g("valUSD") or 0)
            if n > 0 and v > 0:
                isin = h.find(f"{NS}identifiers/{NS}isin")
                cusip = g("cusip")
                rows.append({"name": g("name"), "lei": g("lei") if len(g("lei")) == 20 else "",
                             "id": (isin.get("value") if isin is not None else "") or
                                   (cusip if cusip and not re.fullmatch(r"0+|N/?A", cusip) else ""),
                             "cusip": cusip, "n": n, "v": v, "pct": float(g("pctVal") or 0)})
        out.setdefault(root.findtext(f".//{NS}repPdDate"), rows)
    return out


def lines(rows):
    """A holding filed in several lots is one line. {id or name: row}"""
    out = {}
    for r in rows:
        k = r["id"] or "N:" + full_name(r["name"])
        if k in out:
            out[k] = dict(out[k], n=out[k]["n"] + r["n"], v=out[k]["v"] + r["v"], pct=out[k]["pct"] + r["pct"], lots=1)
        else:
            out[k] = dict(r)
    return out


def split(jump, move, us):
    """The split a jump in the share count shows: 1 for none, None when unclear.
    jump: newer shares / older, against the usual row. move: newer price / older.

    More shares also come from a share sale or a change in the index, and then the price does
    not divide to match. So the price must agree: said is 1 when it moved as the split would
    move it and 0 when it did not move at all."""
    if any(abs(jump / f - 1) < 0.004 and (f >= 2 or f <= 0.5) and -math.log(move) / math.log(f) < 0.4 for f in SPLITS):
        return None                              # Honeywell halved its shares as it spun off a business
    if jump < 5 and move < 0.1:
        return None                              # Hologic was bought: a right worth a cent is what is left
    if move > 0.9 and jump > 1 or move < 1.1 and jump < 1:
        return 1                                 # the price went the wrong way for a split
    said = lambda f: -math.log(move) / math.log(f)
    for f in (1.25, 4 / 3) if us else (1.1, 1.2, 1.25, 4 / 3):            # a bonus issue and a plain fall look alike here
        if abs(jump / f - 1) < 0.007 and said(f) > 0.5:
            return None
    if 0.75 < jump < 1.34:
        return 1
    for f in SPLITS:
        big = f >= 3 or f <= 1 / 3
        near = abs(jump / f - 1)
        if big and near < 0.01 and said(f) > 0.4:    # KLA: 10 for 1 while the price doubled
            return f
        if near < (0.06 if big else 0.025 if f in (2, 0.5) else 0.007) and said(f) > 0.75:
            return None if us and f == 1.5 else f     # QXO sold shares and fell a third
    return 1 if said(jump) < 0.5 else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=pathlib.Path)
    a = ap.parse_args()
    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2
    keys = json.loads(subprocess.run(["node", "-e", KEYS, *[f[0] for f in FUNDS]], cwd=ROOT, check=True,
                                     capture_output=True, text=True).stdout)
    series = load_series_map(identity)
    books = {t: filings(series[t], identity, a.cache) for t, _ in FUNDS}
    held = {t: json.loads((ROOT / f"data/holdings/{t}.json").read_text())["as_of"] for t, _ in FUNDS}
    last = min(held.values())
    days = sorted(set.intersection(*(set(b) for b in books.values())))
    days = [d for d in days if d <= last][-BACK:]
    if len(set(held.values())) > 1:              # one filed days before the others: wait for them
        print(f"The three funds are at different dates, so the old file is kept: {held}")
        return 0
    if len(days) < 4 or days[-1] != last:
        print(f"ERROR: the three funds share too few dates: {held}, {days}", file=sys.stderr)
        return 1

    parts, why = defaultdict(list), Counter()
    for t, region in FUNDS:
        book = [lines(books[t][d]) for d in days]
        by = defaultdict(set)
        for name, lei, pct, key in keys[t]:
            by[name, lei].add((round(pct, 8), key))
        raw = defaultdict(set)
        for r in books[t][days[-1]]:             # tie each filed row to the page's key, by weight
            for pct, key in by[r["name"], r["lei"]]:
                if abs(pct - r["pct"]) < 1e-7:
                    raw[r["id"] or "N:" + full_name(r["name"])].add(key)
        # the older line of the same company when its ID changed: same name or legal ID, once in each
        second = []
        for b in book:
            m = defaultdict(set)
            for k, r in b.items():
                m["n", full_name(r["name"])].add(k)
                if r["lei"]:
                    m["l", r["lei"]].add(k)
            second.append(m)
        def older(i, k, r):
            if k in book[i]:
                return k
            for q in (("n", full_name(r["name"])), ("l", r["lei"])):
                if q[1] and len(second[i][q]) == 1 and len(second[i + 1][q]) == 1:
                    return next(iter(second[i][q]))
            return None
        usual = []
        for i in range(len(days) - 1):
            both = [book[i + 1][k]["n"] / book[i][k]["n"] for k in book[i + 1] if k in book[i]]
            usual.append(statistics.median(both))
        print(t, [len(b) for b in book], "usual change in shares", [round(u, 3) for u in usual])
        for k, r in book[-1].items():
            if len(raw[k]) != 1:
                why["not tied to one company"] += 1
                continue
            price, factor, cur = [None] * len(days), 1.0, k
            price[-1] = r["v"] / r["n"]
            for i in range(len(days) - 2, -1, -1):
                now = book[i + 1][cur]
                old = older(i, cur, now)
                if not old:
                    break
                was = book[i][old]
                f = split(now["n"] / was["n"] / usual[i], (now["v"] / now["n"]) / (was["v"] / was["n"]), region == "us")
                if f is None:
                    why["share count jumped, not a clean split"] += 1
                    break
                if f != 1:
                    why["splits"] += 1
                    if r["pct"] > 0.05:
                        print(f"  split {f:g}: {r['name']} by {days[i + 1]}")
                factor *= f
                price[i], cur = was["v"] / was["n"] / factor, old
            parts[next(iter(raw[k]))].append((region, r["v"], r["pct"], price))

    out, count = {}, Counter()
    for key, got in sorted(parts.items()):
        got.sort(key=lambda x: -x[1])
        region = got[0][0]
        same = [g for g in got if g[0] == region]
        same = [g for g in same if g[1] >= same[0][1] / 50]   # a right to a later payment is not a share class
        value = sum(g[1] for g in same)
        # two share classes in one row move by what each is worth in the fund
        main_price = same[0][3][-1]
        price = [None if any(g[3][i] is None for g in same) else
                 main_price * sum(g[1] * g[3][i] / g[3][-1] for g in same) / value for i in range(len(days))]
        first = next(i for i, p in enumerate(price) if p is not None)
        tidy = [float(f"{p:.5g}") for p in price[first:]]
        out[key] = [region, float(f"{sum(g[2] for g in same):.4g}"), tidy] + ([1] if len(same) > 1 else [])
        count[region] += len(tidy) > 1
    print("prices:", len(out), dict(count), "all dates:", sum(len(v[2]) == len(days) for v in out.values()), days)
    for k, v in why.most_common():
        print(f"  {k}: {v}")
    if any(count[r] < n for r, n in FLOOR.items()):
        print("ERROR: too few prices. The old file is kept.", file=sys.stderr)
        return 1
    text = re.sub(r"(?<=\d)\.0(?=[,\]])", "", json.dumps({"days": days, "t": out}, separators=(",", ":"), ensure_ascii=False))
    json.loads(text)
    OUT.write_text(text + "\n")
    print("wrote", OUT.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())

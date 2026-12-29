"""Write data/charts/*.json: month-end share prices per company, from fund filings.

A fund files how many shares it holds and what they are worth. One over the other is the price
that day. No fund files every month, but three groups file on different months, so together they
give a price for every month since late 2019:

    March, June, September, December     VTSAX (US), SPDW (developed), SPEM (emerging)
    January, April, July, October        VT (whole world)
    February, May, August, November      SCHB (US), SCHF (developed), SCHE (emerging)

One line per company: the share class with the most money in it, matched between funds by its
security ID. Prices are in US dollars, without dividends. Older prices are moved onto today's shares
when a split is clear (the rules are in build_prices.py). A line stops, and is never guessed, where:
  - the share count jumped in a way that is not a clean split
  - one group's prices disagree with the months around them by more than a stock plausibly moves

    SEC_IDENTITY=... python3 pipeline/build_charts.py [--cache DIR]
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import pathlib
import re
import statistics
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_companies import full_name  # noqa: E402
from build_prices import KEYS, NS, SPLITS, lines, split  # noqa: E402
from holdings import load_series_map  # noqa: E402
from probe_sectors import get  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "charts"
FUNDS = [("VTSAX", "us"), ("SPDW", "dev"), ("SPEM", "em"), ("VT", "all"), ("SCHB", "us"), ("SCHF", "dev"), ("SCHE", "em")]
SHARDS = 64


def read(link, series, identity, cache):
    """(period, [[name, lei, id, shares, value, pct]]) for one filing, common shares only"""
    path = cache / (link.rsplit("/", 1)[1] + ".json.gz") if cache else None
    if path and path.exists():
        return json.loads(gzip.decompress(path.read_bytes()))
    for wait in (2, 5, 15, None):
        try:
            root = ET.fromstring(get(link + "/primary_doc.xml", identity))
            break
        except Exception:                        # the SEC's server fails now and then
            if wait is None:
                raise
            time.sleep(wait)
    if (root.findtext(f".//{NS}seriesId") or series) != series:
        raise SystemExit(f"{link} is not {series}")
    rows = []
    for h in root.iter(NS + "invstOrSec"):
        g = lambda k: h.findtext(NS + k) or ""
        if g("assetCat") != "EC" or g("units") != "NS":
            continue
        n, v = float(g("balance") or 0), float(g("valUSD") or 0)
        if n > 0 and v > 0:
            isin, cusip = h.find(f"{NS}identifiers/{NS}isin"), g("cusip")
            rows.append([g("name"), g("lei") if len(g("lei")) == 20 else "",
                         (isin.get("value") if isin is not None else "") or
                         (cusip if cusip and not re.fullmatch(r"0+|N/?A", cusip) else ""), n, v, float(g("pctVal") or 0)])
    out = [root.findtext(f".//{NS}repPdDate"), rows]
    if path:
        path.write_bytes(gzip.compress(json.dumps(out).encode()))
    return out


def book(series, identity, cache):
    """{period: [row]}, one filing per period. The feed lists the newest first, so a correction wins."""
    feed = get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&type=NPORT-P"
               f"&count=100&output=atom&CIK={series}", identity).decode("utf-8", "replace")
    links = re.findall(r"<filing-href>([^<]+)/[^/<]+-index\.htm", feed)
    out = {}
    with ThreadPoolExecutor(2) as pool:          # well under the SEC's limit of ten requests a second
        for day, rows in pool.map(lambda x: read(x, series, identity, cache), links):
            out.setdefault(day, [dict(zip(("name", "lei", "id", "n", "v", "pct"), r)) for r in rows])
    return out


def chains(rows_by_day, us):
    """[(id, newest row, [(newer day, older day, jump in shares, split or None, older price)], newest day)]"""
    days = sorted(rows_by_day)
    books = [lines(rows_by_day[d]) for d in days]
    names = []
    for b in books:
        m = defaultdict(set)
        for k, r in b.items():
            m["n", full_name(r["name"])].add(k)
            if r["lei"]:
                m["l", r["lei"]].add(k)
        names.append(m)
    usual = [statistics.median([b[k]["n"] / a[k]["n"] for k in b if k in a]) for a, b in zip(books, books[1:])]
    out = []
    for k, r in books[-1].items():
        steps, cur = [], k
        for i in range(len(days) - 2, -1, -1):
            now, old = books[i + 1][cur], cur if cur in books[i] else None
            for q in (("n", full_name(now["name"])), ("l", now["lei"])):      # the ID changed: same name or legal ID, once in each
                if not old and q[1] and len(names[i][q]) == 1 and len(names[i + 1][q]) == 1:
                    old = next(iter(names[i][q]))
            if not old:
                break
            was = books[i][old]
            jump, before = now["n"] / was["n"] / usual[i], was["v"] / was["n"]
            steps.append((days[i + 1], days[i], jump, split(jump, now["v"] / now["n"] / before, us), before))
            cur = old
        out.append((k, r, steps, days[-1]))
    return out


def settle(got, us, why):
    """[(fund, row, {day: price on today's shares}, day the line stopped being clear or None, [(day, split)])]

    A split shows in every fund that holds the share. A change in one fund's index shows in that
    fund alone. So an unclear jump is no split when the other funds cover the same months and none
    of them jumped, and it is a split when they show the same clean one. Three funds on different
    months also narrow the jump to one month, and a split has to show in the price that month."""
    out, paid = [], {}
    for t, r, steps, last in got:                # prices as filed, on the shares of that day
        paid.setdefault(last, r["v"] / r["n"])
        for x in steps:
            paid.setdefault(x[1], x[4])
    for t, r, steps, last in got:
        price, factor, stop, used = {last: r["v"] / r["n"]}, 1.0, None, []
        for new, old, jump, f, before in steps:
            # one split, one ratio: the clean ones the funds show, nearest to the middle of their share counts
            clean = [x for u, _, others, _ in got if u != t for x in others
                     if x[1] < new and x[0] > old and x[3] not in (1, None) and abs(x[2] / jump - 1) < 0.15]
            if clean:                            # also when this fund read none: Tesla tripled in the quarter it split 5 for 1
                mid = statistics.median([jump] + [x[2] for x in clean])
                g = min({x[3] for x in clean} | ({f} if f else set()), key=lambda s: abs(math.log(s / mid)))
                why["split ratio settled between funds"] += g != f
                f = g
            if f is None:
                seen, sure = [], False
                for u, _, others, _ in got:
                    if u == t:
                        continue
                    hit = [x for x in others if x[1] < new and x[0] > old]
                    if hit and min(x[1] for x in hit) <= old and max(x[0] for x in hit) >= new:
                        sure = True
                        seen += hit
                if sure and all(0.88 < x[2] < 1.14 for x in seen):
                    f = 1
                    why["unclear in one fund, settled as no split by another"] += 1
            if f is None:
                same = [x for u, _, others, _ in got if u != t for x in others
                        if x[1] < new and x[0] > old and abs(x[2] / jump - 1) < 0.12]
                a, b = max([old] + [x[1] for x in same]), min([new] + [x[0] for x in same])
                if (a, b) != (old, new) and a < b:
                    move = paid[b] / paid[a]     # twice the shares at the same price in one month is a merger, not a split
                    f = 1 if jump > 1.2 and abs(math.log(move)) < 0.15 else split(jump, move, us)
                    if f is not None:
                        why["unclear over a quarter, settled by the month it happened"] += 1
            if f is None:
                stop = new
                break
            factor *= f
            if f != 1:
                used.append((new, f))
            price[old] = before / factor
        out.append((t, r, price, stop, used))
    return out


num = lambda d: int(d[:4]) * 12 + int(d[5:7])


def between(line, day):
    """what a line would read on a day it does not cover, from the months on both sides"""
    a = max((d for d in line if d <= day), default=None)
    b = min((d for d in line if d >= day), default=None)
    if not a or not b:
        near = a or b
        return line[near] if near and abs(num(near) - num(day)) <= 2 else None
    if a == b:
        return line[a]
    w = (num(day) - num(a)) / (num(b) - num(a))
    return math.exp(math.log(line[a]) * (1 - w) + math.log(line[b]) * w)


def join(groups, splits, why):
    """One line from up to three groups. A group on another split basis is moved when the gap is a
    split a share count shows; a steady gap that is not one ends the line there."""
    groups = sorted(groups, key=lambda g: (-len(g), max(g)))
    out, cut = dict(groups[0]), ""
    for g in groups[1:]:
        gap = [(d, math.log(g[d] / b)) for d in sorted(g, reverse=True) if (b := between(out, d))]
        if not gap:
            why["one group left out: no months in common"] += 1
            continue
        m = statistics.median([x for _, x in gap[:4]])
        if abs(m) > math.log(1.35):
            # Price alone is no proof: chip makers fell by a third in a month. A share count has to show the
            # split, in a filing newer than the last one of the group that missed it.
            late = min(max(g), max(out))
            f = min((s for new, s in splits if new > late), key=lambda s: abs(abs(math.log(s)) - abs(m)), default=None)
            if f is None or abs(abs(math.log(f)) - abs(m)) > 0.3:
                why["apart by a split's size, but no share count shows one"] += 1
                f = None
                if len(gap) > 2 and statistics.pstdev([x for _, x in gap[:4]]) < 0.1:
                    why["one group left out: priced apart by a steady ratio"] += 1       # halted shares, mostly
                    continue
            elif (math.log(f) > 0) != (m > 0):
                f = 1 / f
        else:
            f = None
        if f:
            why["moved onto a newer split"] += 1
            if max(g) > max(out):                # g knows about the split, the line so far does not
                out = {d: p * f for d, p in out.items()}
            else:
                g = {d: p / f for d, p in g.items()}
            gap = [(d, x - math.log(f)) for d, x in gap]
        # a missed split leaves every older month apart by one ratio; a wild price comes back
        for i, (d, x) in enumerate(gap):
            tail = [y for _, y in gap[i:]]
            if len(tail) > 2 and min(tail) * max(tail) > 0 and min(map(abs, tail)) > math.log(1.3) and statistics.pstdev(tail) < 0.25:
                cut = max(cut, d)
                why["ended where two groups stay apart"] += 1
                break
        out.update({d: p for d, p in g.items() if d not in out})
    out = {d: p for d, p in out.items() if d > cut} if cut else out
    first = sorted(out)[:2]                      # a price from the day a share was listed or spun off is not always its own
    if len(first) == 2 and abs(math.log(out[first[1]] / out[first[0]])) > math.log(1.7) and num(first[1]) - num(first[0]) == 1 and len(out) > 3:
        why["first month left out: it halved or doubled at once"] += 1
        del out[first[0]]
    return out


def shard(key):
    n = 0
    for ch in key:
        n = (n * 31 + ord(ch)) % 1000003
    return n % SHARDS


parts_region = lambda got: any(dict(FUNDS)[g[0]] == "us" for g in got)


def build(books, keys, held, why):
    """{company key: {day: price}} and the row each came from"""
    parts = defaultdict(lambda: defaultdict(list))
    for t, region in FUNDS:
        rows = {d: r for d, r in books[t].items() if d <= held[t]}
        tie, raw = defaultdict(set), defaultdict(set)
        for name, lei, pct, key in keys[t]:
            tie[name, lei].add((round(pct, 8), key))
        for r in rows[held[t]]:                  # tie each filed row to the page's key, by weight
            for pct, key in tie[r["name"], r["lei"]]:
                if abs(pct - r["pct"]) < 1e-7:
                    raw[r["id"] or "N:" + full_name(r["name"])].add(key)
        for k, r, steps, last in chains(rows, region == "us"):
            if len(raw[k]) == 1:
                parts[next(iter(raw[k]))][k].append((t, r, steps, last))
            else:
                why["not tied to one company"] += 1
    out = {}
    for key, ids in parts.items():
        best = max(ids, key=lambda i: (sum(g[1]["pct"] for g in ids[i]), i))
        got = settle(ids[best], parts_region(ids[best]), why)
        stop = max((g[3] or "" for g in got))
        group = defaultdict(dict)                # SPDW and SPEM file for the same days, so they are one group
        for t, _, price, *_ in got:
            where = {"VT": 1, "SCHB": 2, "SCHF": 2, "SCHE": 2}.get(t, 0)
            for d, p in price.items():
                group[where].setdefault(d, p)
        line = join(list(group.values()), [x for g in got for x in g[4]], why)
        if stop:
            why["ended where a share count is unclear"] += 1
            line = {d: p for d, p in line.items() if d >= stop}
        if len(line) > 1:
            out[key] = (line, max(got, key=lambda g: g[1]["pct"])[1]["name"] if len(ids) > 1 else "", best)
    return out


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
    series, why = load_series_map(identity), Counter()
    held = {t: json.loads((ROOT / f"data/holdings/{t}.json").read_text())["as_of"] for t, _ in FUNDS}
    books = {t: book(series[t], identity, a.cache) for t, _ in FUNDS}
    for t in held:
        if held[t] not in books[t] or len(books[t]) < 20:
            print(f"ERROR: {t} has {len(books[t])} filings and {held[t]} is not among them. The old files are kept.", file=sys.stderr)
            return 1
    lines_ = build(books, keys, held, why)
    days = sorted({d for x in lines_.values() for d in x[0]})
    long = sum(len(x[0]) >= 60 for x in lines_.values())
    print("lines:", len(lines_), "with 60 months or more:", long, "months:", len(days), days[0], days[-1])
    for k, v in why.most_common():
        print(f"  {k}: {v}")
    gaps = [b for a_, b in zip(days, days[1:]) if num(b) - num(a_) != 1]
    if len(lines_) < 9000 or long < 2500 or gaps:
        print(f"ERROR: too few lines, or months missing: {gaps}. The old files are kept.", file=sys.stderr)
        return 1
    at, shards = {d: i for i, d in enumerate(days)}, [{} for _ in range(SHARDS)]
    for key, (line, name, _) in sorted(lines_.items()):
        first = at[min(line)]
        row = [first, [float(f"{line[d]:.5g}") if d in line else None for d in days[first:at[max(line)] + 1]]]
        shards[shard(key)][key] = row + ([name] if name else [])
    OUT.mkdir(exist_ok=True)
    size = 0
    for i, s in enumerate(shards):
        text = re.sub(r"(?<=\d)\.0(?=[,\]])", "", json.dumps({"days": days, "t": s}, separators=(",", ":"), ensure_ascii=False))
        json.loads(text)
        size += (OUT / f"{i}.json").write_text(text + "\n")
    print("wrote", SHARDS, "files,", round(size / 1024), "KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())

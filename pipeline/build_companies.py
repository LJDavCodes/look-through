"""Write data/companies.js: which rows in the filings are the same company.

A ticker does not identify a company. "SAN" is Banco Santander in one filing and
Sanofi in another, and many filings give no ticker at all. The LEI, the legal ID
each filing carries, does. This script reads every committed holding and works
out one key per company:

  ids      LEI -> key. Used for a row with no ticker, or with a contested one.
  split    contested ticker -> [[name key, key], ...] for each company that shares
           the ticker but does not keep it. A row without an LEI goes to one of
           these only when its name agrees; otherwise the ticker stands.
  alias    another ticker of the same company -> key (2330 -> TSM).
  names    full legal name -> key, for a row with neither an LEI nor a ticker.
           Some filers leave both out: 7% of IEFA. Spelling is evened out
           ("CO., LTD." is "Co Ltd") but the legal form stays, because Siemens
           Ltd is not Siemens AG. A name that fits two companies is left out.

Nothing is guessed. Two tickers are joined only when the LEI is the same AND the
names agree, because filers reuse a parent's LEI for a spin-off. An LEI that
covers a family of ETFs is left out. Where two companies share a ticker and
nearly share a name, DIFFERENT below says so by hand.

Usage: python3 pipeline/build_companies.py
"""
import json
import pathlib
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_sectors import name_key  # noqa: E402  index.html has the same function

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOLDINGS = ROOT / "data" / "holdings"
PREVIOUS = ROOT / "data" / "previous"
OUT = ROOT / "data" / "companies.js"

# (ticker, start of name key): a different company from the ticker's owner,
# although the first letters of the names agree.
DIFFERENT = {("PRU", "PRUDENTIALPLC"), ("MRK", "MERCKKGAA"), ("MCY", "MERCURYNZ"),
             ("EDV", "ENDEAVOURGROUP"), ("FR", "FIRSTRESOURCES"), ("TRST", "TRUSTPILOT"),
             ("EMAAR", "EMAARECONOMIC"), ("EMAAR", "EMAARTHEECONOMIC"),
             ("ENRG", "ENERGIMEGA"), ("APA", "APAGROUP"),
             ("ASTRA", "ASTRAINDUSTRIAL")}

# Never joined, although one LEI and similar names appear on both.
APART = {("LAR", "LAC")}

# Old names and placeholders: the same company as the ticker's owner, under a
# name that does not agree.
# (ticker, start of name key): the ticker owner's old name. Some funds still file it,
# with no legal ID to tie the two. Checked by hand.
FORMER = {("BEPC", "BRHC")}
PLACEHOLDER = re.compile(r"NEW ISSUER|NEWCO|COMBINECO|BB COMPANY ID", re.I)

FUND = re.compile(r"\b(fund|etf|portfolio|ishares|vanguard|spdr|proshares|direxion)s?\b", re.I)
JUNK = re.compile(r"^\d{6,}[A-Z]+$|\s")        # Bloomberg placeholders, "NOVN SW"


def clean(ticker) -> str:
    return re.sub(r" U[SW]$", "", str(ticker or "").strip().upper())


def agree(a: str, b: str) -> bool:
    if min(len(a), len(b)) < 5:                # AMP is not AMPLIFON, DOW is not DOWNER
        return bool(a) and a == b
    return a[:5] == b[:5]


FORMS = {"CORPORATION": "CORP", "LIMITED": "LTD", "COMPANY": "CO", "INCORPORATED": "INC"}


def full_name(name: str) -> str:
    """The whole name with spelling evened out. index.html has the same function
    (fullName); change both or neither."""
    text = re.sub(r"[&.']", "", str(name or "").upper())
    return "".join(FORMS.get(w, w) for w in re.split(r"[^A-Z0-9]+", text) if w and w not in ("THE", "AND"))


def page_key(t: str, lei: str, name: str, ids, split, alias) -> str:
    """companyKey in index.html, for a row that has an LEI or a ticker."""
    if lei in ids and (not t or t in split):
        return ids[lei]
    if not t:
        return name.upper()
    if t in split and name:
        k = name_key(name)
        for p in split[t]:
            if (k == p[0]) if len(p) > 2 else (agree(k, p[0])):
                return p[1]
    return alias.get(t, t)


def owns(f: str, key: str, clusters, leis) -> bool:
    """Is the company with full name f the main one under this ticker? ORI is Old
    Republic, although one filing gives it to Orica. A name spelled another way
    counts when it shares an LEI with the main name, or a long opening."""
    if key not in clusters:
        return True                              # the key is a name, not a ticker
    c = clusters[key][0]
    top = full_name(c["names"].most_common(1)[0][0])
    return f == top or (f[:5] == top[:5] and bool(leis[f] & leis[top])) or (len(f) >= 10 and f[:10] == top[:10])


def by_name(rows, ids, split, alias, clusters):
    known, bare, leis = defaultdict(set), defaultdict(Counter), defaultdict(set)
    for (t, lei, name), n in rows.items():
        f = full_name(name)
        if len(f) < 4 or PLACEHOLDER.search(name) or FUND.search(name):
            continue
        if lei:
            leis[f].add(lei)
        if t or lei:
            known[f].add(page_key(t, lei, name, ids, split, alias))
        else:
            bare[f][name.upper()] += n
    before = read_previous()
    for f in set(bare) - set(known):
        if len(before.get(f, ())) == 1:          # one legal ID, and today's filings still carry it
            lei = next(iter(before[f]))
            now = [(t, name) for (t, i, name) in rows if i == lei]
            keys = {page_key(t, lei, name, ids, split, alias) for t, name in now}
            # and the names agree in full, bar the legal form: Siam City Cement was once
            # filed under Siam Cement's ID
            mine = {name_key(x) for x in bare[f]}
            fits = any(len(min(m, n, key=len)) >= 5 and (m.startswith(n) or n.startswith(m))
                       for m in mine for n in (name_key(name) for _, name in now))
            if len(keys) == 1 and fits and not any(re.search(r"\b(CVR|RIGHTS?|WARRANTS?)\b", x) for x in bare[f]):
                known[f] |= keys
    out, joined = {}, {}
    for f in set(bare) | {f for f in known if len(known[f]) > 1}:
        real = {k for k in known[f] if k not in clusters or not JUNK.search(k)}
        ticks = sorted(k for k in real if k in clusters and owns(f, k, clusters, leis))
        labels = Counter({k: bare[f][k] for k in real if k not in clusters and full_name(k) == f})
        other = {k for k in real if k not in clusters and full_name(k) != f}
        if len(ticks) + len(other) == 1:
            k = (ticks or sorted(other))[0]
        elif ticks or other:                     # one name, two tickers: Oracle Corp in the US and in Japan
            k = None
        else:
            k = None
            if labels:
                k = min(labels, key=lambda x: (-labels[x], x))
        if k:                                    # spellings that became keys of their own
            joined.update({x: k for x in labels if x != k})
            for x in known[f] - real:            # 2653800D was Cerebras before it listed as CBRS
                if k in clusters and all(full_name(n) == f for c in clusters[x] for n in c["names"]):
                    alias[x] = k
        elif bare[f]:
            k = min(bare[f], key=lambda x: (-bare[f][x], x))
        if any(k != raw for raw in bare[f]):
            out[f] = k
    return out, joined


def different(ticker: str, name: str) -> bool:
    flat = re.sub(r"[^A-Z0-9]", "", name.upper())
    return any(t == ticker and flat.startswith(p) for t, p in DIFFERENT)


def stranger(ticker, c, owner, home) -> bool:
    """Rows with no legal ID under someone else's ticker: Orica beside Old Republic, on ORI.

    The name alone does not tell this from a rename (MultiPlan became Claritev and some funds
    still file the old name). The funds do: a US stock fund that files another name under a US
    ticker holds the renamed company, and an international fund holds a foreign one."""
    if any(PLACEHOLDER.search(n) for n in c["names"]) or all(PLACEHOLDER.search(n) for n in owner["names"]):
        return False
    if any(k.startswith(old) for t, old in FORMER if t == ticker for k in c["keys"]):
        return False
    flat = [[full_name(n) for n in x["names"]] for x in (c, owner)]
    if any(a.startswith(b) or b.startswith(a) for a in flat[0] for b in flat[1]):
        return False                             # "XP Inc - Class A" is XP Inc
    return not (home(c) > 0.5 and home(owner) > 0.3)


def read():
    funds = json.loads((HOLDINGS / "manifest.json").read_text())["funds"]
    for t in funds:
        for h in json.loads((HOLDINGS / f"{t}.json").read_text())["holdings"]:
            yield t, (clean(h.get("ticker")), h.get("lei") or "", h.get("name") or "")


def read_previous():
    """Full name -> LEIs in the filing before each fund's newest. One fund named Vusion SA
    with its LEI, and when it filed again a known match was lost. Used only for a name that
    today's filings leave unexplained, so it never changes a ticker."""
    out = defaultdict(set)
    for p in sorted(PREVIOUS.glob("*.json")):
        for h in json.loads(p.read_text()).get("holdings", []):
            if h.get("lei") and h.get("name") and not PLACEHOLDER.search(h["name"]) and not FUND.search(h["name"]):
                out[full_name(h["name"])].add(h["lei"])
    return out


def registrants():
    """From sectors.js: ticker -> SEC registrant name key where another company
    reuses the ticker, and every ticker matched to an SEC registrant."""
    text = (ROOT / "data" / "sectors.js").read_text()
    data = json.loads(text[text.index("window."):].split("=", 1)[1].rstrip(";\n "))
    return data["guard"], set(data["map"])


def build(verbose=False):
    filed = list(read())
    rows = Counter(row for _, row in filed)
    fundish = Counter()
    for (t, lei, name), n in rows.items():
        if lei and t and FUND.search(name):
            fundish[lei] += 1
    family = {l for l, n in fundish.items() if n >= 3}
    guard, listed = registrants()
    size, us, holders = Counter(), Counter(), defaultdict(set)
    for fund, row in filed:                      # how much of each fund is US stocks
        size[fund] += 1
        us[fund] += re.sub(r"[^A-Z0-9]", "", row[0]) in listed
        holders[row[0], row[2]].add(fund)

    # 1. companies under each ticker: clusters of (LEIs, names)
    clusters = defaultdict(list)
    for (t, lei, name), n in sorted(rows.items(), key=lambda r: (-r[1], r[0])):
        if not t:
            continue
        key, odd = name_key(name), different(t, name)
        hit = next((c for c in clusters[t] if (lei and lei in c["leis"]) or
                    (c["odd"] == odd and any(agree(key, k) for k in c["keys"]))), None)
        if hit is None:
            hit = {"leis": set(), "keys": Counter(), "names": Counter(), "n": 0, "odd": odd, "t": t}
            clusters[t].append(hit)
        if lei:
            hit["leis"].add(lei)
        hit["keys"][key] += n
        hit["names"][name] += n
        hit["n"] += n
    # a late row joins two clusters by LEI: fold them together
    for t, cs in clusters.items():
        out = []
        for c in cs:
            same = next((o for o in out if o["leis"] & c["leis"]), None)
            if same:
                same["leis"] |= c["leis"]; same["keys"] += c["keys"]
                same["names"] += c["names"]; same["n"] += c["n"]
            else:
                out.append(c)
        clusters[t] = out

    # 2. who keeps a contested ticker: the SEC registrant, else the most rows
    lost, lone = [], []
    def home(c):                                 # the average over the funds that file these names
        funds = [f for n in c["names"] for f in holders[c["t"], n]]
        return sum(us[f] / size[f] for f in funds) / len(funds)
    per = Counter()                              # (ticker, LEI) -> rows
    for (t, lei, name), n in rows.items():
        if t and lei:
            per[t, lei] += n
    held = defaultdict(Counter)                  # LEI -> tickers it owns
    label = defaultdict(Counter)                 # LEI -> names
    for (t, lei, name), n in rows.items():
        if lei:
            label[lei][name.upper()] += n
    for t, cs in clusters.items():
        cs.sort(key=lambda c: (not (t in guard and any(agree(k, guard[t]) for k in c["keys"])) or c["odd"],
                               -c["n"], str(c["names"].most_common(1))))
        lost += [(t, c) for c in cs[1:] if c["leis"] - family and
                 not all(PLACEHOLDER.search(n) for n in c["names"])]
        lone += [(t, c) for c in cs[1:] if not c["leis"] and stranger(t, c, cs[0], home)]
        # an LEI belongs to a ticker only when a good part of its rows say so:
        # one filer typing a sister company's LEI must not join the two
        with_lei = sum(per[t, l] for l in cs[0]["leis"]) or 1
        for lei in cs[0]["leis"] - family:
            if per[t, lei] / with_lei >= 0.1:
                held[lei][t] += per[t, lei]

    # 3. one key per LEI
    def best(tickers):
        good = [t for t in tickers if not JUNK.search(t)] or list(tickers)
        return min(good, key=lambda t: (t not in listed, -tickers[t], t))   # US listing first
    key = {}
    for lei in label:
        if lei in family:
            continue
        key[lei] = best(held[lei]) if held[lei] else label[lei].most_common(1)[0][0]

    # 4. other tickers of the same company, names agreeing. Two tickers that file
    #    with the SEC under different company numbers are never joined.
    cik = json.loads((ROOT / "data" / "fundamentals.json").read_text())["t"]
    alias = {}
    for lei, ts in held.items():
        k = key[lei]
        for t in ts:
            if t in cik and k in cik and cik[t] != cik[k] or (t, k) in APART or (k, t) in APART:
                continue
            if t != k and any(agree(a, b) for a in clusters[t][0]["keys"] for b in clusters[k][0]["keys"]):
                alias.setdefault(t, k)
    def final(k):
        seen = set()
        while k in alias and k not in seen:
            seen.add(k); k = alias[k]
        return k
    alias = {t: final(t) for t in alias if final(t) != t}

    # 5. LEIs the page needs: rows with no ticker, and contested tickers
    need, split = {}, defaultdict(list)
    for (t, lei, name), n in rows.items():
        if lei in key and not t and final(key[lei]) != name.upper():
            need[lei] = final(key[lei])
    for t, c in lost:
        lei = max(c["leis"] - family, key=lambda l: (per[t, l], l))
        k = final(key[lei])
        if k == final(t):
            continue
        for l in c["leis"] - family:
            need[l] = final(key[l])
        for name in sorted(k2 for k2 in c["keys"] if k2):
            # full name, matched in full, where the owner's name starts the same
            close = any(agree(name, o) for o in clusters[t][0]["keys"])
            split[t].append([name, k, 1] if close else [name[:12], k])
        for l in clusters[t][0]["leis"] - family:   # and the owner's own rows
            need[l] = final(key[l])
    # A stranger with no legal ID: the company its full name belongs to in other filings,
    # where that is one company, else its own name.
    known = defaultdict(set)
    for lei, names in label.items():
        if lei in key:
            for name in names:
                known[full_name(name)].add(final(key[lei]))
    for t, c in lone:
        top = c["names"].most_common(1)[0][0]
        homes = set().union(*(known.get(full_name(n), set()) for n in c["names"])) - {t, final(t)}
        k = next(iter(homes)) if len(homes) == 1 else top.upper()
        for name in sorted(x for x in c["keys"] if x):
            split[t].append([name[:12], k])
        for l in clusters[t][0]["leis"] - family:
            need.setdefault(l, final(key[l]) if held[l] else final(t))
    split = {t: [list(x) for x in sorted({tuple(p) for p in v})] for t, v in split.items()}
    if verbose:
        return rows, clusters, split, lost, key, alias, need, family
    names, joined = by_name(rows, need, split, alias, clusters)
    # an LEI whose key is only its name, where that whole name has a better key
    called = defaultdict(set)
    for (t, lei, name), n in rows.items():
        called[lei].add(full_name(name))
    def one_name(lei):                           # HEG Ltd became two companies; "/AUD/" is only a suffix
        first = min(called[lei], key=len)
        return all(n.startswith(first) for n in called[lei])
    for (t, lei, name), n in rows.items():
        if lei and not t and one_name(lei):
            k = need.get(lei, name.upper() if lei in key else None)
            if k in joined:
                need[lei] = joined[k]
    return {"ids": need, "split": split, "alias": alias, "names": names}


def main():
    data = build()
    body = json.dumps(data, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
    OUT.write_text("/* Built by pipeline/build_companies.py from the LEIs in the filings.\n"
                   "   Do not edit; a wrong join is corrected in that script. */\n"
                   f"window.LT_COMPANIES = {body};\n")
    print({k: len(v) for k, v in data.items()}, "KB", OUT.stat().st_size // 1024)


if __name__ == "__main__":
    main()

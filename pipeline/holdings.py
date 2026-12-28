"""Build static fund-holdings JSON from SEC Form N-PORT.

This replaces asking the user to download a holdings file per fund. See
BRIEF.md "Holdings source" for why that step was dropped.

Every registered mutual fund and ETF files Form NPORT-P with the SEC monthly,
disclosing its complete portfolio. edgartools parses it into a DataFrame.

STATUS: field names verified against edgartools 6.7.0 and a live VOO filing.
Read on 2026-12-25: report date 2026-09-30 (86 days earlier), 518 rows
(505 EC, 11 DE, 2 STIV).
Not yet verified: the filing date field value, the LEI for share-class pairs,
and a run across the whole universe. See BRIEF.md.

Dependency: edgartools 6.7.0 needs pyarrow below 27. See pipeline/requirements.txt.

FIRST JOB, before any of this matters: measure the real lag. Pull the latest
NPORT-P for VOO and SPY, print the report date against today, and record the
figure in BRIEF.md. The freshness disclosure on the page depends on that
number, and it must not be estimated. VOO is measured; SPY is not yet.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

# Asset category EC is common equity. Every other category is non-equity and is
# reported as a separate total, never attributed to a company. VOO has EC, DE
# (derivatives) and STIV (short-term investment vehicles) rows.
EQUITY_CATEGORY = "EC"

# An LEI is 20 characters of letters and digits. Anything else is treated as missing.
LEI_RE = re.compile(r"^[A-Z0-9]{20}$")

# The SEC's own list of fund tickers, with each ticker's series ID. Every fund
# that files N-PORT under a ticker is in it. Ticker to series ID is taken from
# this file, not from a ticker lookup, so the pipeline does not guess.
SERIES_MAP_URL = "https://www.sec.gov/files/company_tickers_mf.json"

# Status of each fund record. The page and the guard both read it.
#   ok                 holdings found
#   no_company_stock   a resolved fund whose filing has no company stock (bond, cash)
#   not_covered        no series for this ticker in the SEC's fund list, so this source
#                      has no holdings for it. Not retried as an error.
#   error              the fund or its filing could not be read; see notes

# Funds confirmed on EDGAR as never filing N-PORT. They are skipped before any
# lookup, so the monthly run does not retry them.
PERMANENTLY_UNCOVERABLE = {
    "GLD": ("SPDR Gold Trust (CIK 1222333) has no N-PORT filings. It files 10-K, 10-Q, "
            "8-K, FWP and 424I as an operating company, not as a registered investment company."),
}

NOT_COVERED_REASON = (
    "not in the SEC's fund ticker list, so this source has no holdings for it. "
    "Commodity trusts such as GLD and unit investment trusts such as SPY file no N-PORT, "
    "and some funds are missing from the list."
)


def load_series_map(identity: str, local: str | None = None) -> dict[str, str]:
    """Ticker to series ID, from the SEC's company_tickers_mf.json. A local copy can be
    passed for testing. Refuses to build from a file that looks wrong, so a bad download
    cannot mark every fund as not covered."""
    if local:
        raw = json.loads(Path(local).read_text(encoding="utf-8"))
    else:
        import urllib.request
        # The SEC asks automated clients to identify themselves. This is the same
        # identity the build already sends with its requests.
        req = urllib.request.Request(SERIES_MAP_URL, headers={"User-Agent": identity})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = json.loads(r.read().decode("utf-8"))
    fields = raw.get("fields") or []
    if "seriesId" not in fields or "symbol" not in fields:
        raise SystemExit(f"series map has an unexpected layout: fields {fields!r}")
    si, ti = fields.index("seriesId"), fields.index("symbol")
    out = {}
    for row in raw.get("data") or []:
        sid, sym = row[si], row[ti]
        if sid and sym:
            out.setdefault(str(sym).upper(), str(sid))
    if len(out) < 1000:
        raise SystemExit(f"series map has only {len(out)} tickers; refusing to build from it")
    return out


def read_universe(path: Path) -> list[str]:
    """Fund tickers to build, one per line. Start from data/known-funds.js;
    those are the funds the page already recognises."""
    if not path.exists():
        raise SystemExit(
            f"universe file not found: {path}\n"
            "One fund ticker per line. Seed it from data/known-funds.js."
        )
    out, seen = [], set()
    for line in path.read_text(encoding="utf-8").splitlines():
        words = line.split("#", 1)[0].split()
        t = words[0].upper() if words else ""
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _text(x) -> str | None:
    """A cleaned string, or None for empty and placeholder values (N/A, NaN)."""
    if x is None:
        return None
    s = str(x).strip()
    return None if s in ("", "N/A", "NA", "nan", "NaN", "None") else s


def _lei(x) -> str | None:
    s = _text(x)
    return s.upper() if s and LEI_RE.match(s.upper()) else None


def _num(x) -> float | None:
    """A float from a number, Decimal or string. NaN and bad values become None."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


def pick_report(fund, before: str | None = None):
    """The report for the newest period, or the newest period before a given date.

    The newest filing is not always the newest period: iShares filed an amendment in
    July 2026 for September 2025. Within one period the last filing wins, because an
    amendment replaces what it amends.

    Reading a period downloads the whole filing, so this stops as early as it safely
    can: a filing never covers a period after its own filing date. Most funds need one."""
    filings = fund.get_filings(form="NPORT-P", series_only=bool(fund._target_series_id))
    best = None
    for f in sorted(list(filings or [])[:12], key=lambda f: str(f.filing_date), reverse=True):
        if best and str(f.filing_date) <= best[0]:
            break
        period = _text(getattr(f, "period_of_report", None))
        if not period or (before and period >= before):
            continue
        if best is None or (period, str(f.filing_date)) > (best[0], str(best[1].filing_date)):
            best = (period, f)
    return best[1].obj() if best else None


def build_one(ticker: str, series_id: str | None = None, before: str | None = None) -> dict:
    """Fetch one fund's holdings by series ID. Returns a record with a status and notes
    explaining anything missing. Never raises for ordinary data gaps: one bad filing
    must not kill the run."""
    from edgar import Fund

    rec = {
        "ticker": ticker,
        "status": "error",      # set below: ok, no_company_stock, not_covered or error
        "reason": "",           # plain reason, set for not_covered and error
        "series": "",           # the fund's series name, e.g. the ETF's own name
        "as_of": None,          # the filing's report period, NOT today
        "filed": None,          # the date the SEC received the filing
        "source": "SEC Form NPORT-P",
        "pct_sum": None,        # sum of pct_value across all rows; shown, not corrected
        "weight_missing": 0,    # equity rows with no pct_value; each keeps its value_usd
        "holdings": [],         # equity rows only (asset_category EC)
        # Totals only, no rows: see the comment where these are filled in.
        "non_equity": {"count": 0, "value_usd": 0.0, "pct_value": 0.0, "by_category": {}},
        "notes": [],
    }

    if ticker in PERMANENTLY_UNCOVERABLE:
        rec["status"] = "not_covered"
        rec["reason"] = PERMANENTLY_UNCOVERABLE[ticker]
        return rec

    # The SEC's fund list is tried first, then the direct ticker lookup. The list is
    # a supplement: it does not remove a fund that the ticker lookup can still find.
    # SPY and MDY are unit investment trusts, absent from the list, and resolve by ticker.
    report = None
    outcome = "lookup"  # becomes "unreadable" or "no_report" when a fund resolved but gave no usable filing
    for key in dict.fromkeys(k for k in (series_id, ticker) if k):
        try:
            fund = Fund(key)
        except Exception as e:
            rec["notes"].append(f"fund lookup failed for {key}: {type(e).__name__}")
            continue
        try:
            r = pick_report(fund, before)
        except Exception as e:
            rec["notes"].append(f"report unavailable via {key}: {type(e).__name__}: {e}")
            outcome = "unreadable"
            continue
        if r is None:
            rec["notes"].append(f"no NPORT-P report found via {key}")
            outcome = "no_report"
            continue
        report = r  # the same filing gives the holdings and the dates
        break

    if report is None:
        if outcome == "unreadable":
            rec["reason"] = "filing could not be read"
        elif outcome == "no_report":
            rec["status"] = "not_covered"
            rec["reason"] = "no NPORT-P filing found for this fund"
        else:
            rec["status"] = "not_covered"
            rec["reason"] = NOT_COVERED_REASON
        return rec

    general = getattr(report, "general_info", None)
    rec["series"] = _text(getattr(general, "series_name", None)) or ""
    if not rec["series"]:
        # Some funds (unit investment trusts such as SPY and MDY) file no series name.
        # The fund's entity name is the next best name; the ticker is the last resort.
        rec["series"] = _text(getattr(fund, "name", None)) or ""
    rec["as_of"] = _text(getattr(report, "reporting_period", None))
    filing = getattr(report, "filing", None)
    rec["filed"] = _text(getattr(filing, "filing_date", None))

    try:
        df = report.investment_data()
    except Exception as e:
        rec["notes"].append(f"holdings unavailable: {type(e).__name__}: {e}")
        return rec
    if df is None or len(df) == 0:
        rec["notes"].append("report has no investment rows")
        return rec

    pct_total = 0.0
    ne = rec["non_equity"]
    for row in df.to_dict("records"):
        pct = _num(row.get("pct_value"))
        value = _num(row.get("value_usd"))
        category = _text(row.get("asset_category")) or "UNKNOWN"
        if pct is not None:
            pct_total += pct

        if category == EQUITY_CATEGORY:
            # Four fields per holding. Dollar value is kept only when the filing
            # gave no weight, so the row is never lost. Every row is kept.
            item = {
                "ticker": _text(row.get("ticker")),
                "name": _text(row.get("name")),
                "lei": _lei(row.get("lei")),
                "pct_value": pct,
            }
            if pct is None:
                item["value_usd"] = value
                rec["weight_missing"] += 1
            rec["holdings"].append(item)
        else:
            # Non-equity is only ever read as totals: one percentage for the fund
            # and a per-category breakdown. Individual rows are not kept. There
            # were 86,187 of them across 84 funds, more than the equity rows and
            # over half the stored bytes, and nothing read them one by one.
            # IUSB alone carried 18,368 bond rows to produce a single figure.
            ne["count"] += 1
            ne["value_usd"] += value or 0.0
            ne["pct_value"] += pct or 0.0
            cat = ne["by_category"].setdefault(
                category, {"count": 0, "value_usd": 0.0, "pct_value": 0.0}
            )
            cat["count"] += 1
            cat["value_usd"] += value or 0.0
            cat["pct_value"] += pct or 0.0

    ne["value_usd"] = round(ne["value_usd"], 2)
    ne["pct_value"] = round(ne["pct_value"], 4)
    for cat in ne["by_category"].values():
        cat["value_usd"] = round(cat["value_usd"], 2)
        cat["pct_value"] = round(cat["pct_value"], 4)
    rec["pct_sum"] = round(pct_total, 4)
    if rec["holdings"]:
        rec["status"] = "ok"
    elif ne["count"]:
        # resolved and read correctly: the fund simply holds no company stock
        rec["status"] = "no_company_stock"
        rec["reason"] = "the filing holds no company stock"
    else:
        rec["reason"] = "filing has no investment rows"
    return rec


GOOD = ("ok", "no_company_stock")


def read_old(path: Path) -> dict | None:
    """The committed record for a fund, when it is a good one."""
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return rec if rec.get("status") in GOOD else None


def settle(tickers, build, old, pause=time.sleep, waits=(60, 180)):
    """Build every fund, then retry those that lost a good record. Returns ({ticker: record},
    [kept], [failed]). The SEC's server fails now and then: in December 2026 one error page
    wiped IJR from the site. A fund still unreadable after the retries keeps its last good
    filing, which carries its own date, so nothing on the page claims to be newer than it is."""
    recs, failed = {}, {}

    def attempt(t):
        failed.pop(t, None)
        try:
            recs[t] = build(t)
        except Exception as e:
            recs.pop(t, None)
            failed[t] = f"{type(e).__name__}: {e}"

    lost = lambda: [t for t in tickers if old(t) and (t in failed or recs[t]["status"] not in GOOD)]
    for t in tickers:
        attempt(t)
    for wait in waits:
        again = lost()
        if not again or len(again) > len(tickers) * 0.25:   # that many is an outage, not a glitch
            break
        print(f"  retrying {len(again)} after {wait}s: {', '.join(again)}")
        pause(wait)
        for t in again:
            attempt(t)
    kept = lost()
    for t in kept:
        failed.pop(t, None)
        recs[t] = old(t)
    return recs, kept, [{"ticker": t, "error": e} for t, e in failed.items()]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="data/holdings")
    ap.add_argument("--manifest", default="data/holdings/manifest.json")
    ap.add_argument("--universe", default="pipeline/funds.txt")
    ap.add_argument("--limit", type=int, default=0, help="build only N, for testing")
    ap.add_argument("--series-map", default="",
                    help="read the ticker list from a local file instead of the SEC, for testing")
    ap.add_argument("--sleep", type=float, default=0.2,
                    help="seconds between EDGAR requests; be a good citizen")
    args = ap.parse_args()

    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set. Set it to 'Your Name your@email' "
              "as a repository secret.", file=sys.stderr)
        return 2

    from edgar import set_identity
    set_identity(identity)

    tickers = read_universe(Path(args.universe))
    if args.limit:
        tickers = tickers[: args.limit]
    series_map = load_series_map(identity, args.series_map or None)
    print(f"building holdings for {len(tickers)} funds")

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    done = [0]

    def build(t):
        done[0] += 1
        rec = build_one(t, series_map.get(t))
        state = f"{rec['status']}, {len(rec['holdings'])} holdings" + (f" ({rec['reason']})" if rec["reason"] else "")
        print(f"  [{done[0]}/{len(tickers)}] {t}: {state}", flush=True)
        time.sleep(args.sleep)
        return rec

    recs, kept, failed = settle(tickers, build, lambda t: read_old(outdir / f"{t}.json"))
    built, statuses = [t for t in tickers if t in recs], {}
    for t in built:
        (outdir / f"{t}.json").write_text(json.dumps(recs[t], separators=(",", ":")), encoding="utf-8")
        statuses[recs[t]["status"]] = statuses.get(recs[t]["status"], 0) + 1
    if kept:
        print(f"::warning::The SEC did not answer for {len(kept)} fund(s). Kept the last good filing: {', '.join(kept[:40])}")

    manifest = {
        "built": len(built),
        "failed": len(failed),
        "failures": failed,
        "status_counts": statuses,
        "kept": kept,
        "funds": sorted(built),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "SEC Form NPORT-P via edgartools (MIT)",
        "note": "as_of on each fund is that filing's report date, not this run's date",
    }
    Path(args.manifest).write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")

    print(f"\nbuilt {len(built)}, failed {len(failed)}")
    if built and len(failed) + len(kept) > len(built) * 0.25:
        print("ERROR: more than a quarter of funds failed.", file=sys.stderr)
        return 1
    return 0 if built else 1


if __name__ == "__main__":
    raise SystemExit(main())

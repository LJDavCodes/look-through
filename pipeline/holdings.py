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

# Funds the pipeline cannot cover, with the reason. They are not retried each month.
# Every entry must say what was checked and when.
NOT_COVERED = {
    "GLD": ("SPDR Gold Trust is a commodity trust. On 2026-12-26 the pipeline found "
            "no NPORT-P report for it, so it is not retried. Confirm on EDGAR before relying on this."),
}

# Status of each fund record. The page and the guard both read it.
#   ok                 holdings found
#   no_company_stock   a resolved fund whose filing has no company stock (bond, cash)
#   not_covered        a fund type the pipeline cannot cover; see NOT_COVERED
#   error              the fund or its filing could not be read; see notes


def read_universe(path: Path) -> list[tuple[str, str]]:
    """Funds to build, one per line: "TICKER" or "TICKER SERIES_ID".
    The series ID is used for the lookup when a ticker does not resolve
    (for example SPLG). The ticker is still the key in the output.
    Start from data/known-funds.js; those are the funds the page already recognises."""
    if not path.exists():
        raise SystemExit(
            f"universe file not found: {path}\n"
            "One line per fund: TICKER, or TICKER SERIES_ID. Seed it from data/known-funds.js."
        )
    out, seen = [], set()
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("#", 1)[0].split()
        if not parts:
            continue
        t = parts[0].upper()
        lookup = parts[1] if len(parts) > 1 else t
        if t not in seen:
            seen.add(t)
            out.append((t, lookup))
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


def build_one(ticker: str, lookup: str | None = None) -> dict:
    """Fetch one fund's holdings. Returns a record with a status and notes explaining
    anything missing. Never raises for ordinary data gaps: one bad filing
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
        "non_equity": {"count": 0, "value_usd": 0.0, "by_category": {}, "rows": []},
        "notes": [],
    }

    if ticker in NOT_COVERED:
        rec["status"] = "not_covered"
        rec["reason"] = NOT_COVERED[ticker]
        return rec

    try:
        fund = Fund(lookup or ticker)
    except Exception as e:
        rec["reason"] = f"fund lookup failed: {type(e).__name__}"
        rec["notes"].append(f"fund lookup failed: {type(e).__name__}: {e}")
        return rec

    try:
        # get_portfolio() does this same call internally. Calling it here gives the
        # report object too, so the dates come from the same filing as the holdings.
        report = fund.get_latest_report(form="NPORT-P")
    except Exception as e:
        rec["reason"] = "filing could not be read"
        rec["notes"].append(f"report unavailable: {type(e).__name__}: {e}")
        return rec
    if report is None:
        rec["reason"] = "no NPORT-P filing found"
        rec["notes"].append("no NPORT-P report found for this fund")
        return rec

    general = getattr(report, "general_info", None)
    rec["series"] = _text(getattr(general, "series_name", None)) or ""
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
            ne["count"] += 1
            ne["value_usd"] += value or 0.0
            ne["by_category"][category] = ne["by_category"].get(category, 0) + 1
            ne["rows"].append({
                "name": _text(row.get("name")),
                "asset_category": category,
                "value_usd": value,
                "pct_value": pct,
            })

    ne["value_usd"] = round(ne["value_usd"], 2)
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="data/holdings")
    ap.add_argument("--manifest", default="data/holdings/manifest.json")
    ap.add_argument("--universe", default="pipeline/funds.txt")
    ap.add_argument("--limit", type=int, default=0, help="build only N, for testing")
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
    print(f"building holdings for {len(tickers)} funds")

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    built, failed, statuses = [], [], {}
    for i, (t, lookup) in enumerate(tickers, 1):
        try:
            rec = build_one(t, lookup)
        except Exception as e:
            print(f"  [{i}/{len(tickers)}] {t}: HARD FAIL {type(e).__name__}: {e}")
            failed.append({"ticker": t, "error": f"{type(e).__name__}: {e}"})
            continue

        (outdir / f"{t}.json").write_text(
            json.dumps(rec, separators=(",", ":")), encoding="utf-8"
        )
        n = len(rec["holdings"])
        state = f"{rec['status']}, {n} holdings" + (f" ({rec['reason']})" if rec["reason"] else "")
        print(f"  [{i}/{len(tickers)}] {t}: {state}")
        built.append(t)
        statuses[rec["status"]] = statuses.get(rec["status"], 0) + 1
        time.sleep(args.sleep)

    manifest = {
        "built": len(built),
        "failed": len(failed),
        "failures": failed,
        "status_counts": statuses,
        "funds": sorted(built),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "SEC Form NPORT-P via edgartools (MIT)",
        "note": "as_of on each fund is that filing's report date, not this run's date",
    }
    Path(args.manifest).write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")

    print(f"\nbuilt {len(built)}, failed {len(failed)}")
    if built and len(failed) > len(built) * 0.25:
        print("ERROR: more than a quarter of funds failed.", file=sys.stderr)
        return 1
    return 0 if built else 1


if __name__ == "__main__":
    raise SystemExit(main())

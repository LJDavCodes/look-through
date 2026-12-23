"""Build static fundamentals JSON from SEC EDGAR.

Runs on a schedule, never at request time. The site reads the JSON this writes,
which is what lets it stay static with no server.

STATUS: skeleton. The structure, CLI, output shape and failure handling are
settled, but the edgartools and financetoolkit call signatures below are
UNVERIFIED — they were written where sec.gov was unreachable, so nothing could
be run against real filings. Verify each one against the installed version
before trusting output. Treat anything marked VERIFY as a guess.

Scope deliberately: a few hundred companies that appear in common ETF holdings,
not the whole market. Coverage of what people actually own beats breadth.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path


# --- the metrics worth having -------------------------------------------------
# Someone who just found out they own a company wants to know what it is, not
# 1,400 ratios. Keep this list short on purpose.
WANTED = [
    "revenue",
    "net_income",
    "operating_margin",
    "revenue_growth_3y",
    "return_on_equity",
    "price_to_earnings",
    "price_to_book",
    "debt_to_equity",
    "market_cap",
    "shares_outstanding",
]


@dataclass
class Company:
    ticker: str
    name: str = ""
    cik: str = ""
    sector: str = ""
    fiscal_year: int | None = None
    metrics: dict | None = None
    source: str = "SEC EDGAR (XBRL)"
    as_of: str = ""
    notes: list[str] | None = None

    def to_json(self) -> dict:
        d = asdict(self)
        d["metrics"] = d["metrics"] or {}
        d["notes"] = d["notes"] or []
        return d


def read_universe(path: Path) -> list[str]:
    """Tickers to build, one per line. Generated from ETF holdings files plus
    any direct holdings worth covering. Comments with # are ignored."""
    if not path.exists():
        raise SystemExit(
            f"universe file not found: {path}\n"
            "Create it with one ticker per line. Generate it from the holdings "
            "files in testfiles/ rather than typing it by hand."
        )
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        t = line.split("#", 1)[0].strip().upper()
        if t:
            out.append(t)
    # de-duplicate, keep order
    seen, uniq = set(), []
    for t in out:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    return uniq


def build_one(ticker: str) -> Company:
    """Fetch and compute one company. Returns a Company with notes explaining
    anything missing — never raises for ordinary data gaps, because one bad
    filing must not kill the run."""
    from edgar import Company as EdgarCompany      # VERIFY import path

    rec = Company(ticker=ticker, notes=[])

    try:
        c = EdgarCompany(ticker)                   # VERIFY constructor accepts a ticker
        rec.name = getattr(c, "name", "") or ""
        rec.cik = str(getattr(c, "cik", "") or "")
    except Exception as e:
        rec.notes.append(f"company lookup failed: {type(e).__name__}: {e}")
        return rec

    try:
        fin = c.get_financials()                   # VERIFY method name
        # VERIFY: what get_financials returns, and how to reach income
        # statement / balance sheet line items from it. Do not guess in code
        # that ships — print one and read it first.
        rec.fiscal_year = getattr(fin, "fiscal_year", None)
    except Exception as e:
        rec.notes.append(f"financials unavailable: {type(e).__name__}: {e}")
        return rec

    metrics = {}
    # VERIFY the FinanceToolkit entry point and whether it should be constructed
    # per company or once for the whole universe (constructing once is likely
    # far cheaper — check before looping).
    for key in WANTED:
        metrics[key] = None                        # filled in once the API is confirmed
    rec.metrics = metrics

    missing = [k for k, v in metrics.items() if v is None]
    if missing:
        rec.notes.append(f"metrics not computed: {', '.join(missing)}")

    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="data", help="output directory")
    ap.add_argument("--manifest", default="data/manifest.json")
    ap.add_argument("--universe", default="pipeline/universe.txt")
    ap.add_argument("--limit", type=int, default=0, help="build only N (for testing)")
    ap.add_argument("--sleep", type=float, default=0.2,
                    help="seconds between EDGAR requests; be a good citizen")
    args = ap.parse_args()

    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        # The SEC requires a contact string in the User-Agent and throttles
        # requests without one. Fail now rather than halfway through.
        print("ERROR: SEC_IDENTITY is not set. Set it to 'Your Name your@email', "
              "as a repository variable (not a secret).", file=sys.stderr)
        return 2

    from edgar import set_identity                 # VERIFY import path
    set_identity(identity)

    tickers = read_universe(Path(args.universe))
    if args.limit:
        tickers = tickers[: args.limit]
    print(f"building {len(tickers)} companies")

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    built, failed = [], []
    for i, t in enumerate(tickers, 1):
        try:
            rec = build_one(t)
        except Exception as e:                     # never let one company stop the run
            print(f"  [{i}/{len(tickers)}] {t}: HARD FAIL {type(e).__name__}: {e}")
            failed.append({"ticker": t, "error": f"{type(e).__name__}: {e}"})
            continue

        (outdir / f"{t}.json").write_text(
            json.dumps(rec.to_json(), indent=1), encoding="utf-8"
        )
        state = "ok" if not rec.notes else f"{len(rec.notes)} note(s)"
        print(f"  [{i}/{len(tickers)}] {t}: {state}")
        built.append(t)
        time.sleep(args.sleep)

    manifest = {
        "built": len(built),
        "failed": len(failed),
        "failures": failed,
        "tickers": sorted(built),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "SEC EDGAR via edgartools (MIT); metrics via FinanceToolkit (MIT)",
    }
    Path(args.manifest).write_text(json.dumps(manifest, indent=1), encoding="utf-8")

    print(f"\nbuilt {len(built)}, failed {len(failed)}")
    # A run that produced almost nothing should not look like success.
    if built and len(failed) > len(built) * 0.25:
        print("ERROR: more than a quarter of companies failed.", file=sys.stderr)
        return 1
    return 0 if built else 1


if __name__ == "__main__":
    raise SystemExit(main())

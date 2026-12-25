"""Build static fund-holdings JSON from SEC Form N-PORT.

This replaces asking the user to download a holdings file per fund. See
BRIEF.md "Holdings source" for why that step was dropped.

Every registered mutual fund and ETF files Form NPORT-P with the SEC monthly,
disclosing its complete portfolio. edgartools parses it into typed objects.

STATUS: not yet run. sec.gov was unreachable where this was written, so nothing
below has touched a real filing. The call signatures come from the edgartools
documentation rather than from memory, which makes them likely but not
confirmed. Every line marked VERIFY is a claim to check against a real response
before trusting output. Print one portfolio and read it before writing code
that depends on its shape.

FIRST JOB, before any of this matters: measure the real lag. Pull the latest
NPORT-P for VOO and SPY, print the report date against today, and record the
figure in BRIEF.md. The freshness disclosure on the page depends on that
number, and it must not be estimated.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path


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
        t = line.split("#", 1)[0].strip().upper()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def build_one(ticker: str) -> dict:
    """Fetch one fund's holdings. Returns a record with notes explaining
    anything missing. Never raises for ordinary data gaps: one bad filing
    must not kill the run."""
    from edgar import Fund                      # VERIFY import path

    rec = {
        "ticker": ticker,
        "name": "",
        "as_of": None,          # the filing's own report date, NOT today
        "filed": None,
        "source": "SEC Form NPORT-P",
        "holdings": [],
        "notes": [],
    }

    try:
        fund = Fund(ticker)                     # VERIFY accepts a plain ticker
        rec["name"] = getattr(fund, "name", "") or ""
    except Exception as e:
        rec["notes"].append(f"fund lookup failed: {type(e).__name__}: {e}")
        return rec

    try:
        portfolio = fund.get_portfolio()        # VERIFY method name and return type
    except Exception as e:
        rec["notes"].append(f"portfolio unavailable: {type(e).__name__}: {e}")
        return rec

    # VERIFY everything below against a printed portfolio before relying on it.
    # Expected per holding: name, ticker or other identifier, value, percentage
    # of net assets, asset category. Field names are NOT guessed here on
    # purpose — read them off a real object and fill them in.
    #
    # Two rules that must survive implementation:
    #   1. Non-equity positions (bonds, cash, derivatives) are kept separate
    #      and never attributed to a company. The page reports them as a
    #      distinct figure.
    #   2. as_of is the filing's report date. Never today's date, and never
    #      the date the pipeline ran.

    rec["notes"].append("holdings extraction not implemented: field names "
                        "must be read from a real N-PORT response first")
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
              "as a repository variable (not a secret).", file=sys.stderr)
        return 2

    from edgar import set_identity               # VERIFY import path
    set_identity(identity)

    tickers = read_universe(Path(args.universe))
    if args.limit:
        tickers = tickers[: args.limit]
    print(f"building holdings for {len(tickers)} funds")

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    built, failed = [], []
    for i, t in enumerate(tickers, 1):
        try:
            rec = build_one(t)
        except Exception as e:
            print(f"  [{i}/{len(tickers)}] {t}: HARD FAIL {type(e).__name__}: {e}")
            failed.append({"ticker": t, "error": f"{type(e).__name__}: {e}"})
            continue

        (outdir / f"{t}.json").write_text(
            json.dumps(rec, indent=1), encoding="utf-8"
        )
        n = len(rec["holdings"])
        state = f"{n} holdings" if n else f"{len(rec['notes'])} note(s), no holdings"
        print(f"  [{i}/{len(tickers)}] {t}: {state}")
        built.append(t)
        time.sleep(args.sleep)

    manifest = {
        "built": len(built),
        "failed": len(failed),
        "failures": failed,
        "funds": sorted(built),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "SEC Form NPORT-P via edgartools (MIT)",
        "note": "as_of on each fund is that filing's report date, not this run's date",
    }
    Path(args.manifest).write_text(json.dumps(manifest, indent=1), encoding="utf-8")

    print(f"\nbuilt {len(built)}, failed {len(failed)}")
    if built and len(failed) > len(built) * 0.25:
        print("ERROR: more than a quarter of funds failed.", file=sys.stderr)
        return 1
    return 0 if built else 1


if __name__ == "__main__":
    raise SystemExit(main())

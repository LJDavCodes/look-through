"""Refuse to commit a holdings build that looks wrong.

Compares the new build in data/holdings with the previous committed build,
which the workflow copies aside before the run. Exits 1 and prints every
failed check when any check fails. The workflow then commits nothing.

Checks:
  1. The new build has fund files at all.
  2. No more than 25% of funds failed to read (status error). Funds with
     no company stock are not failures.
  3. The fund count has not dropped below the previous build.
  4. Total size has not changed by more than 50% from the previous build.

With no previous build (the first run), checks 3 and 4 are skipped and
checks 1 and 2 still apply.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MAX_FAILED_SHARE = 0.25
MAX_SIZE_CHANGE = 0.50


def fund_files(folder: Path) -> dict[str, Path]:
    if not folder.is_dir():
        return {}
    return {p.stem: p for p in folder.glob("*.json") if p.name != "manifest.json"}


def is_failure(rec: dict) -> bool:
    """A failed fund is one the pipeline could not read. A fund with no company
    stock is a correct result, not a failure. Records from before the status
    field existed count as failed only when they have no holdings and no
    non-equity rows at all."""
    if "status" in rec:
        return rec["status"] == "error"
    return not rec.get("holdings") and not (rec.get("non_equity") or {}).get("count")


def tally(folder: Path) -> tuple[dict[str, Path], list[str], int]:
    files = fund_files(folder)
    failed = []
    for ticker, path in files.items():
        if is_failure(json.loads(path.read_text(encoding="utf-8"))):
            failed.append(ticker)
    size = sum(p.stat().st_size for p in files.values())
    return files, failed, size


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--new", required=True, help="the build just made")
    ap.add_argument("--prev", required=True, help="the previous committed build, copied aside")
    # A deliberate change can legitimately move the size past the limit: dropping a
    # stored field, or widening the fund universe. The way through is to say why,
    # not to raise the limit. The reason is printed into the run log, so a build
    # that skipped this check always carries its justification with it.
    ap.add_argument("--size-change-reason", default="",
                    help="waive the size check only, giving the reason. Every other "
                         "check still applies.")
    args = ap.parse_args()
    reason = args.size_change_reason.strip()

    new_files, empty, new_size = tally(Path(args.new))
    n = len(new_files)
    problems = []

    if n == 0:
        problems.append("no fund files were written")
    elif len(empty) / n > MAX_FAILED_SHARE:
        problems.append(f"{len(empty)} of {n} funds ({len(empty) / n:.0%}) failed to read; "
                        f"the limit is {MAX_FAILED_SHARE:.0%}")

    prev_files, _, prev_size = tally(Path(args.prev))
    if not prev_files:
        print("no previous build to compare with: first build, fund and failure checks only")
    else:
        if n < len(prev_files):
            problems.append(f"fund count fell from {len(prev_files)} to {n}")
        if prev_size and abs(new_size - prev_size) / prev_size > MAX_SIZE_CHANGE:
            moved = f"total size changed from {prev_size:,} to {new_size:,} bytes"
            if reason:
                print(f"SIZE CHECK WAIVED: {moved} "
                      f"(limit {MAX_SIZE_CHANGE:.0%}). Reason given: {reason}")
            else:
                problems.append(f"{moved}; the limit is {MAX_SIZE_CHANGE:.0%}. "
                                f"If this change is deliberate, re-run with a reason "
                                f"rather than raising the limit.")

    if problems:
        for p in problems:
            print(f"GUARD FAILED: {p}")
        print("Nothing was committed. Check the build log before trying again.")
        return 1

    print(f"guard passed: {n} funds, {new_size:,} bytes, {len(empty)} failed to read")
    return 0


if __name__ == "__main__":
    sys.exit(main())

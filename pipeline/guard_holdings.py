"""Refuse to commit a holdings build that looks wrong.

Compares the new build in data/holdings with the previous committed build,
which the workflow copies aside before the run. Exits 1 and prints every
failed check when any check fails. The workflow then commits nothing.

Checks:
  1. The new build has fund files at all.
  2. No more than 25% of funds have no holdings (a failed fund).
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


def tally(folder: Path) -> tuple[dict[str, Path], list[str], int]:
    files = fund_files(folder)
    empty = []
    for ticker, path in files.items():
        if not json.loads(path.read_text(encoding="utf-8")).get("holdings"):
            empty.append(ticker)
    size = sum(p.stat().st_size for p in files.values())
    return files, empty, size


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--new", required=True, help="the build just made")
    ap.add_argument("--prev", required=True, help="the previous committed build, copied aside")
    args = ap.parse_args()

    new_files, empty, new_size = tally(Path(args.new))
    n = len(new_files)
    problems = []

    if n == 0:
        problems.append("no fund files were written")
    elif len(empty) / n > MAX_FAILED_SHARE:
        problems.append(f"{len(empty)} of {n} funds ({len(empty) / n:.0%}) have no holdings; "
                        f"the limit is {MAX_FAILED_SHARE:.0%}")

    prev_files, _, prev_size = tally(Path(args.prev))
    if not prev_files:
        print("no previous build to compare with: first build, fund and failure checks only")
    else:
        if n < len(prev_files):
            problems.append(f"fund count fell from {len(prev_files)} to {n}")
        if prev_size and abs(new_size - prev_size) / prev_size > MAX_SIZE_CHANGE:
            problems.append(f"total size changed from {prev_size:,} to {new_size:,} bytes; "
                            f"the limit is {MAX_SIZE_CHANGE:.0%}")

    if problems:
        for p in problems:
            print(f"GUARD FAILED: {p}")
        print("Nothing was committed. Check the build log before trying again.")
        return 1

    print(f"guard passed: {n} funds, {new_size:,} bytes, {len(empty)} with no holdings")
    return 0


if __name__ == "__main__":
    sys.exit(main())

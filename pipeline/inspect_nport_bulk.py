"""Look at the SEC's bulk N-PORT dataset before writing code against it.

The fund universe needs an objective ranking. The SEC publishes N-PORT as a
quarterly structured dataset covering every registered fund, and it carries
fund-level net assets. That is the right basis for "which funds do people
actually hold" — it comes from the filings themselves rather than a
third-party AUM table that would have to be scraped and cited.

This script downloads nothing permanent and writes no repo files. It reports
what is in the archive so make_universe.py can be written against the real
layout instead of a guess. Run it from the Actions tab.
"""

from __future__ import annotations

import io
import os
import sys
import zipfile
import urllib.request

BASE = "https://www.sec.gov/files/dera/data/form-n-port-data-sets/"


def candidates() -> list[str]:
    """Most recent quarters first. The newest published quarter is not always
    the one just ended, so several are tried."""
    out = []
    for year, q in ((2026, 4), (2026, 3), (2026, 2), (2026, 1), (2025, 4)):
        out.append(f"{year}q{q}_nport.zip")
    return out


def main() -> int:
    identity = os.environ.get("SEC_IDENTITY", "").strip()
    if not identity:
        print("ERROR: SEC_IDENTITY is not set.", file=sys.stderr)
        return 2

    for name in candidates():
        url = BASE + name
        req = urllib.request.Request(url, headers={"User-Agent": identity})
        try:
            with urllib.request.urlopen(req) as r:
                size = int(r.headers.get("content-length") or 0)
                print(f"\n=== {name} — {size/1e6:.1f} MB ===")
                raw = r.read()
        except Exception as e:
            print(f"{name}: not available ({type(e).__name__})")
            continue

        zf = zipfile.ZipFile(io.BytesIO(raw))
        print(f"members: {len(zf.namelist())}")
        for info in sorted(zf.infolist(), key=lambda i: -i.file_size):
            print(f"  {info.file_size/1e6:>9.1f} MB  {info.filename}")

        # Show the header and one row of every small member, so the fund-level
        # table can be identified by its columns rather than by its name.
        for info in sorted(zf.infolist(), key=lambda i: i.file_size):
            if info.file_size > 60e6:
                print(f"\n--- {info.filename}: {info.file_size/1e6:.0f} MB, skipped ---")
                continue
            with zf.open(info) as fh:
                head = fh.readline().decode("utf-8", "replace").rstrip("\r\n")
                row = fh.readline().decode("utf-8", "replace").rstrip("\r\n")
            cols = head.split("\t")
            print(f"\n--- {info.filename} — {len(cols)} columns ---")
            print("  columns:", ", ".join(cols[:28]))
            if len(cols) > 28:
                print("           ...and", len(cols) - 28, "more")
            print("  first row:", row[:300])
        return 0

    print("No N-PORT dataset could be downloaded.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

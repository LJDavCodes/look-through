"""Keep each fund's previous filing, for the What changed page.

Writes data/previous/<ticker>.json in the same shape as data/holdings, so the page reads
both with one parser. A fund's public filings come about three months apart.

For each fund, in order:
  1. The build just replaced a filing for an earlier period: that file becomes the previous one.
  2. The stored previous filing still fits: keep it.
  3. Otherwise fetch it from the SEC.
A fund with no earlier filing in range gets no file, and the page says so.

    SEC_IDENTITY=... python3 pipeline/build_previous.py [--replaced /tmp/prev_holdings] [--shard 0/3]

A sharded run writes no manifest. Finish with one plain run.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import holdings as H

MIN_DAYS, MAX_DAYS = 25, 130     # further apart is not "the last filing"


def read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def fits(old, new) -> bool:
    if not old or old.get("status") != "ok" or not old.get("as_of"):
        return False
    a, b = (datetime.date.fromisoformat(x["as_of"]) for x in (old, new))
    if not MIN_DAYS <= (b - a).days <= MAX_DAYS:
        return False
    # a half-read filing would show most companies as new
    n, m = len(old["holdings"]), len(new["holdings"])
    return n > 0 and not (n < m * 0.2 and m > 50)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--holdings", default="data/holdings")
    ap.add_argument("--out", default="data/previous")
    ap.add_argument("--replaced", default="", help="the build before this one")
    ap.add_argument("--shard", default="0/1", help="k/n: only every nth fund, to run n at once")
    ap.add_argument("--sleep", type=float, default=0.2)
    a = ap.parse_args()
    k, n = (int(x) for x in a.shard.split("/"))
    src, out = Path(a.holdings), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    funds = sorted(p.stem for p in src.glob("*.json") if p.name != "manifest.json")
    if len(funds) < 100:
        raise SystemExit(f"only {len(funds)} fund files; refusing to run")
    if n == 1:
        for p in out.glob("*.json"):
            if p.stem not in funds and p.name != "manifest.json":
                p.unlink()
    series_map, count, failed = None, {}, []
    for t in funds[k::n]:
        new, dest = read(src / f"{t}.json"), out / f"{t}.json"
        how = "none"
        if new and new.get("status") == "ok" and new.get("as_of"):
            replaced = read(Path(a.replaced) / f"{t}.json") if a.replaced else None
            if fits(replaced, new):
                rec, how = replaced, "moved"
            elif fits(read(dest), new):
                count["kept"] = count.get("kept", 0) + 1
                continue
            else:
                if series_map is None:
                    ident = os.environ.get("SEC_IDENTITY", "").strip()
                    if not ident:
                        raise SystemExit("SEC_IDENTITY is not set")
                    from edgar import set_identity
                    set_identity(ident)
                    series_map = H.load_series_map(ident)
                try:
                    rec = H.build_one(t, series_map.get(t), before=new["as_of"])
                except Exception as e:
                    failed.append(f"{t} {type(e).__name__}")
                    count["failed"] = count.get("failed", 0) + 1
                    continue           # keep nothing new; an old file that no longer fits is removed next time
                if rec["status"] == "error":
                    failed.append(f"{t} {rec['reason'] or 'unreadable'}")
                how = "fetched" if fits(rec, new) else "none"
                time.sleep(a.sleep)
        if how == "none":
            if dest.exists():
                dest.unlink()
        else:
            dest.write_text(json.dumps(rec, separators=(",", ":")), encoding="utf-8")
        count[how] = count.get(how, 0) + 1
    if n == 1:                         # the page reads this first, so it never asks for a missing file
        have = {t: read(out / f"{t}.json") for t in funds}
        (out / "manifest.json").write_text(json.dumps(
            {"funds": {t: r["as_of"] for t, r in have.items() if r}}, separators=(",", ":")), encoding="utf-8")
    print("previous filings:", count)
    if failed:
        print("failed:", ", ".join(failed[:20]))
    return 1 if len(failed) > max(5, len(funds) / n * 0.1) else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""A fund the SEC fails to serve keeps its last good filing. No network."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from holdings import settle
R = lambda s, d="new": {"status": s, "as_of": d}
def run(script, old):
    """script: {ticker: [result of each attempt]}, an Exception is raised"""
    n, waits = {t: 0 for t in script}, []
    def build(t):
        r = script[t][min(n[t], len(script[t]) - 1)]; n[t] += 1
        if isinstance(r, Exception): raise r
        return r
    return (*settle(list(script), build, old.get, waits.append), n, waits)
good, pad = R("ok", "old"), {f"P{i}": [R("ok")] for i in range(8)}
r, k, f, n, w = run({**pad, "A": [R("error"), R("ok")], "B": [R("error")], "C": [R("not_covered")], "D": [ValueError("x")], "E": [R("error")], "G": [R("not_covered")]}, {"A": good, "B": good, "D": good})
assert r["A"] == R("ok") and n["A"] == 2, "a retry that works is used"
assert r["B"] == good and r["D"] == good and k == ["B", "D"] and not f and n["B"] == 3, "still failing: the last good filing stays"
assert r["E"] == R("error") and n["E"] == 1 and r["C"]["status"] == "not_covered" and n["G"] == 1, "nothing good to keep: reported as it is, no retry"
assert w == [60, 180]
r, k, f, n, w = run({t: [R("error")] for t in "ABCD"}, {t: good for t in "ABCD"})
assert len(k) == 4 and not w, "an outage is not retried, and main() then fails the run"
r, k, f, n, w = run({"A": [ValueError("x")], "B": [R("ok")]}, {})
assert f == [{"ticker": "A", "error": "ValueError: x"}] and "A" not in r
print("RESULT: PASS")

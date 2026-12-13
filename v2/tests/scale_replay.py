"""Validate the scale ladder against the ordinary scheduler GET on loopback.

Each group of ten adds one fixed repair, five confirmed repairs, four
materials-blocked visits and one crew. Two extra bays keep crew capacity
independently binding. All commitments are day 7. Durations and IDs are fixed.
Timing covers a sequential loopback GET including comparison, transfer and JSON
decoding. It excludes fixture setup and independent validation. No timing gate.
"""
import sys
from time import perf_counter

from estimate_boundary import api
from validate_plan import validate_plan


def check(size):
    workspace = api("/api/workspace")
    visits = workspace["visits"]
    assert len(visits) == size
    facility, = workspace["facilities"]
    crews = facility["crews"]
    assert crews == size // 10 and facility["bays"] == crews + 2
    active = {v["id"] for v in visits if v["stage"] == "repair"}
    ready = {v["id"] for v in visits if v["stage"] == "ready"
             and v["approval"] == v["materials"] == "confirmed"}
    blocked = {v["id"] for v in visits} - active - ready
    assert (len(active), len(ready), len(blocked)) == (crews, 5 * crews, 4 * crews)
    assert all(v["committed_day"] == 7 for v in visits)
    # Even with every crew available, ready demand exceeds the full horizon.
    assert sum(v["repair_days"] for v in visits if v["id"] in ready) > 60 * crews
    samples = []
    original = None
    for _ in range(3):
        start = perf_counter()
        comparison = api("/api/plan?facility=Thornfield")
        samples.append(round((perf_counter() - start) * 1000, 2))
        plan = comparison["baseline"]
        validate_plan(workspace, "Thornfield", plan)
        assert plan == comparison["proposed"]
        if original is None:
            original = plan
        assert plan == original

    fixed = {r["visit_id"] for r in original["rows"] if r["fixed"]}
    placed = {r["visit_id"] for r in original["rows"] if not r["fixed"]}
    deferred = ready - placed
    reasons = {e["visit_id"]: e["reason"] for e in original["exceptions"]}
    assert fixed == active and placed and placed <= ready and deferred
    assert set(reasons) == blocked | deferred
    assert all(reasons[i] == "Materials unconfirmed" for i in blocked)
    assert all(reasons[i] == "No feasible slot inside 60-day repair horizon" for i in deferred)
    assert len(fixed) + len(placed) + len(deferred) + len(blocked) == size
    assert api("/api/workspace") == workspace
    print(f"Scale {size}: fixed={len(fixed)} placed-ready={len(placed)} "
          f"blocked={len(blocked)} deferred-ready={len(deferred)}; loopback GET ms={samples}")


if __name__ == "__main__":
    check(int(sys.argv[1]))

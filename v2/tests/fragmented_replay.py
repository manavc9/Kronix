"""Evaluate placement-preserving repair against real greedy responses on one bay/crew."""
import copy
import json
import sys

from buffered_dispatch_replay import deadlines
from validate_plan import validate_plan


def ready(v):
    return v["stage"] == "ready" and v["approval"] == v["materials"] == "confirmed"


def preserve(workspace, baseline):
    visits = {v["id"]: v for v in workspace["visits"]}
    rows = [r.copy() for r in baseline["rows"] if r["fixed"] or ready(visits[r["visit_id"]])]
    placed = {r["visit_id"] for r in rows}
    occupied = {day for r in rows for day in range(r["start"], r["end"])}
    exceptions = []
    for v in sorted(visits.values(), key=lambda v: (v["committed_day"], v["id"])):
        if v["id"] in placed:
            continue
        if ready(v):
            days = v["repair_days"]
            start = next((s for s in range(61 - days) if occupied.isdisjoint(range(s, s + days))), None)
            if start is not None:
                end = start + days
                occupied.update(range(start, end))
                rows.append(dict(visit_id=v["id"], car=v["car"], start=start, end=end, bay=1,
                                 fixed=False, ship_ready=end + 2, late=end + 2 > v["committed_day"]))
                continue
            reason = "No contiguous interval with surviving bookings fixed"
        else:
            reason = "Materials unconfirmed"
        exceptions.append(dict(visit_id=v["id"], car=v["car"], reason=reason))
    return dict(revision=workspace["revision"], rows=rows, exceptions=exceptions, coverage=len(rows))


def score(workspace, plan, original):
    validate_plan(workspace, "Thornfield", plan)
    visits = workspace["visits"]
    slots = {r["visit_id"]: r for r in plan["rows"]}
    fixed = [(i, r["bay"], r["start"], r["end"]) for i, r in slots.items() if r["fixed"]]
    assert fixed == [(1, 1, 0, 2)]
    eligible = {v["id"] for v in visits if ready(v)}
    future = set(slots) - {1}
    prior = set(original) - {1}
    deferred = eligible - future
    blocked = {v["id"] for v in visits} - eligible - {1}
    assert future <= eligible and len(visits) == 1 + len(future) + len(deferred) + len(blocked)
    assert {e["visit_id"] for e in plan["exceptions"]} == deferred | blocked
    common = sorted(future & prior)
    print("  active/ready/placed-ready/deferred-ready/blocked:",
          (1, len(eligible), len(future), sorted(deferred), sorted(blocked)))
    print("  changed starts:", [(i, original[i]["start"], slots[i]["start"]) for i in common
                                if original[i]["start"] != slots[i]["start"]],
          "bay only:", [i for i in common if original[i]["start"] == slots[i]["start"]
                        and original[i]["bay"] != slots[i]["bay"]],
          "newly placed:", sorted(future - prior), "newly unplaced:", sorted(prior - future))
    for allowance in (2, 4):
        result = deadlines(visits, slots, allowance)
        assert sum(map(len, result.values())) == 4
        print(f"  end+{allowance}, all four commitments:", result)
    return slots


def replay(workspace, baseline, shocks):
    assert workspace["revision"] == baseline["revision"] == 0
    assert [(f["bays"], f["crews"]) for f in workspace["facilities"]] == [(1, 1)]
    assert {v["id"]: v["committed_day"] for v in workspace["visits"]} == {1: 5, 3: 15, 4: 44, 5: 60}
    original = {r["visit_id"]: r for r in baseline["rows"]}
    assert {i: (r["start"], r["end"]) for i, r in original.items()} == {1: (0, 2), 3: (2, 12), 4: (12, 47)}
    print("Control: ordinary greedy baseline")
    score(workspace, baseline, original)
    print("Control: retain and fill")
    assert score(workspace, preserve(workspace, baseline), original) == original
    assert [s["held_visit_id"] for s in shocks] == [3, 4]
    for shock in shocks:
        held = shock["held_visit_id"]
        assert shock["scenario"] == "hypothetical_materials_hold" and shock["facility"] == "Thornfield"
        assert shock["baseline"] == baseline
        changed = copy.deepcopy(workspace)
        visit = next(v for v in changed["visits"] if v["id"] == held)
        assert ready(visit)
        visit["materials"] = "pending"
        print(f"Hold {held}: greedy")
        greedy = score(changed, shock["hypothetical"], original)
        print(f"Hold {held}: retain and fill")
        kept = score(changed, preserve(changed, baseline), original)
        if held == 3:
            assert 5 in greedy and 5 not in kept
            assert greedy[4]["start"] == 2 and kept[4]["start"] == 12
        else:
            assert kept == greedy and kept[5]["start"] == 12


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as source:
        replay(*json.load(source))

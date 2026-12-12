"""KRX-014: score a fixed manual dispatch sheet against the served next-bay baseline."""
import json
import sys

from validate_plan import validate_plan


# Thornfield at seed revision 0. Each pair is (bay, modeled start day).
# The dispatcher protects visit 5's due day, then uses priority and age.
# Bay 4 is standby; allow a full clear day before reusing a working bay.
MANUAL_STARTS = {5: (3, 0), 8: (1, 3), 4: (2, 4), 7: (3, 7), 3: (1, 8)}


def manual_plan(workspace, visits):
    rows, exceptions = [], []
    for v in visits:
        active = v["stage"] == "repair"
        if active:
            bay, start = v["bay"], 0
        elif v["id"] in MANUAL_STARTS:
            bay, start = MANUAL_STARTS[v["id"]]
        else:
            assert not (v["stage"] == "ready" and v["approval"] == v["materials"] == "confirmed")
            exceptions.append({"visit_id": v["id"], "car": v["car"],
                               "reason": f'{v["stage"]}; approval {v["approval"]}; materials {v["materials"]}'})
            continue
        rows.append({"visit_id": v["id"], "car": v["car"], "fixed": active,
                     "bay": bay, "start": start, "end": start + v["repair_days"]})
    for bay in (1, 2, 3):
        slots = sorted((r["start"], r["end"]) for r in rows if r["bay"] == bay)
        assert all(nxt[0] >= prev[1] + 1 for prev, nxt in zip(slots, slots[1:]))
    assert all(r["bay"] != 4 for r in rows)
    return {"revision": workspace["revision"], "rows": rows,
            "exceptions": exceptions, "coverage": len(rows)}


def deadlines(visits, slots, allowance):
    result = {"met": [], "late": [], "unplaced": []}
    for v in visits:
        due = v["committed_day"]
        if due is None:
            continue
        row = slots.get(v["id"])
        if row is None:
            result["unplaced"].append(v["id"])
        else:
            result["met" if row["end"] + allowance <= due else "late"].append(v["id"])
    return result


def replay(workspace, baseline):
    facility = next(f for f in workspace["facilities"] if f["name"] == "Thornfield")
    assert (workspace["revision"], facility["bays"], facility["crews"]) == (0, 4, 3)
    visits = [v for v in workspace["visits"] if v["facility"] == "Thornfield" and v["stage"] != "closed"]
    manual = manual_plan(workspace, visits)
    slots = []
    for name, plan in (("manual", manual), ("planner", baseline)):
        validate_plan(workspace, "Thornfield", plan)
        by_id = {r["visit_id"]: r for r in plan["rows"]}
        result = deadlines(visits, by_id, 2)
        print(f"{name}: +2-day deadline outcomes {result}; +4 sensitivity {deadlines(visits, by_id, 4)}")
        assert result == {"met": [1, 5], "late": [], "unplaced": [9, 13, 17]}
        slots.append(by_id)
    hand, planner = slots
    assert hand.keys() == planner.keys() == {1, 2, *MANUAL_STARTS}
    assert all(r["ship_ready"] == r["end"] + 2 for r in baseline["rows"])
    for key in ("start", "bay"):
        changes = [(i, hand[i][key], planner[i][key]) for i in sorted(MANUAL_STARTS)
                   if hand[i][key] != planner[i][key]]
        print(f"future {key} differences (visit, manual, planner): {changes}")
    for label, plan in (("manual", hand), ("planner", planner)):
        first = min((r for r in plan.values() if not r["fixed"]), key=lambda r: (r["start"], r["bay"]))
        print(f"{label} next bay: visit {first['visit_id']} bay {first['bay']} day {first['start']}")


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fixture:
        replay(*json.load(fixture))

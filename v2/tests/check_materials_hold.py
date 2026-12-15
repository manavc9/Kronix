"""Cross-check the HTTP materials-hold response against an independent workspace copy."""
import copy
import json
import sys

from validate_plan import validate_plan


def placements(plan):
    return {r["visit_id"]: {key: r[key] for key in ("bay", "start", "end")}
            for r in plan["rows"]}


def check(workspace, result):
    facility = result["facility"]
    visit_id = result["held_visit_id"]
    assert result["scenario"] == "hypothetical_materials_hold"
    baseline = result["baseline"]
    scenario = result["hypothetical"]
    validate_plan(workspace, facility, baseline)
    held = copy.deepcopy(workspace)
    visit = next(v for v in held["visits"] if v["id"] == visit_id)
    assert visit["materials"] == "confirmed"
    visit["materials"] = "pending"
    validate_plan(held, facility, scenario)
    assert any(e["visit_id"] == visit_id and "Materials unconfirmed" in e["reason"]
               for e in scenario["exceptions"])

    before, after = placements(baseline), placements(scenario)
    assert visit_id in before and visit_id not in after
    changes = [{"visit_id": i, "before": before.get(i), "after": after.get(i)}
               for i in sorted(before.keys() | after.keys()) if before.get(i) != after.get(i)]
    assert result["changes"] == changes
    print(f"Hypothetical materials hold at revision {workspace['revision']}: {json.dumps(changes)}")


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fixture:
        check(*json.load(fixture))

"""Validate one scheduler projection against the matching preview workspace.

The preview models whole-day repairs, one bay and one crew per active slot.
Skills, shifts, other shop resources and proof of optimality are outside this model.
Exceptions show deferred work; this check does not prove a deferral unavoidable.
"""


class InvalidPlan(ValueError):
    pass


def validate_plan(workspace, facility_name, plan):
    """Raise InvalidPlan when a well-formed preview projection violates a constraint."""
    facility = next(f for f in workspace["facilities"] if f["name"] == facility_name)
    if plan["revision"] != workspace["revision"]:
        raise InvalidPlan("stale revision")

    remaining = {v["id"]: v for v in workspace["visits"]
                 if v["facility"] == facility_name and v["stage"] != "closed"}

    def take(entry):
        visit = remaining.pop(entry["visit_id"], None)
        if visit is None or entry["car"] != visit["car"]:
            raise InvalidPlan("duplicate or unexpected visit")
        return visit

    occupied = set()
    crews = [0] * 60  # repair horizon in the preview
    for row in plan["rows"]:
        visit = take(row)
        bay, start, end = row["bay"], row["start"], row["end"]
        if not 1 <= bay <= facility["bays"]:
            raise InvalidPlan("bay out of range")
        if not 0 <= start < end <= len(crews) or end - start != visit["repair_days"]:
            raise InvalidPlan("invalid repair interval")

        active = visit["stage"] == "repair"
        if row["fixed"] != active or (active and (start != 0 or bay != visit["bay"])):
            raise InvalidPlan("incorrect fixed occupancy")
        if not active and (visit["stage"] != "ready" or visit["approval"] != "confirmed"
                           or visit["materials"] != "confirmed"):
            raise InvalidPlan("visit not ready")

        for day in range(start, end):
            if (bay, day) in occupied:
                raise InvalidPlan("bay overlap")
            occupied.add((bay, day))
            crews[day] += 1
            if crews[day] > facility["crews"]:
                raise InvalidPlan("crew capacity exceeded")

    for exception in plan["exceptions"]:
        visit = take(exception)
        if visit["stage"] == "repair":
            raise InvalidPlan("active repair deferred")
        if not exception["reason"].strip():
            raise InvalidPlan("missing exception reason")

    if remaining or plan["coverage"] != len(plan["rows"]):
        raise InvalidPlan("incomplete coverage")

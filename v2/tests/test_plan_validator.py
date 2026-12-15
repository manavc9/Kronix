"""Exercise the independent validator with snapshots supplied by the HTTP integration test."""
import copy
import json
import sys
import unittest

from validate_plan import InvalidPlan, validate_plan


class PlanValidationTest(unittest.TestCase):
    def setUp(self):
        self.workspace = copy.deepcopy(workspace)
        self.plan = copy.deepcopy(comparison["baseline"])
        self.active = next(r for r in self.plan["rows"] if r["fixed"])
        self.ready = next(r for r in self.plan["rows"] if not r["fixed"])
        self.visit = next(v for v in self.workspace["visits"] if v["id"] == self.ready["visit_id"])

    def reject(self, reason):
        with self.assertRaisesRegex(InvalidPlan, reason):
            validate_plan(self.workspace, "Thornfield", self.plan)

    def test_http_projections(self):
        for plan in (comparison["baseline"], comparison["proposed"]):
            validate_plan(workspace, "Thornfield", plan)

    def test_bay_overlap(self):
        self.ready.update(bay=self.active["bay"], start=0, end=self.visit["repair_days"])
        self.reject("bay overlap")

    def test_crew_limit_with_distinct_bays(self):
        # A lower crew headcount for this snapshot leaves both
        # actual repairs feasible but cannot staff the concurrent ready slot.
        facility = next(f for f in self.workspace["facilities"] if f["name"] == "Thornfield")
        facility["crews"] = 2
        self.reject("crew capacity exceeded")

    def test_each_readiness_gate(self):
        for field, value in [("approval", "unknown"), ("materials", "pending"), ("stage", "cleaning")]:
            with self.subTest(field=field):
                old = self.visit[field]
                self.visit[field] = value
                self.reject("visit not ready")
                self.visit[field] = old

    def test_active_bay_is_preserved(self):
        self.active["bay"] = 4
        self.reject("incorrect fixed occupancy")

    def test_active_repair_must_have_slot(self):
        self.plan["rows"].remove(self.active)
        self.plan["exceptions"].append(dict(self.active, reason="Deferred"))
        self.reject("active repair deferred")

    def test_interval_duration(self):
        self.ready["end"] += 1
        self.reject("invalid repair interval")

    def test_horizon(self):
        self.ready.update(start=60, end=60 + self.visit["repair_days"])
        self.reject("invalid repair interval")

    def test_bay_bounds(self):
        self.ready["bay"] = 0
        self.reject("bay out of range")

    def test_missing_visit(self):
        self.plan["exceptions"].pop()
        self.reject("incomplete coverage")

    def test_duplicate_masks_missing_visit(self):
        exceptions = self.plan["exceptions"]
        exceptions[0] = exceptions[1]
        self.reject("duplicate or unexpected visit")

    def test_foreign_facility(self):
        foreign = next(v for v in self.workspace["visits"] if v["facility"] != "Thornfield")
        self.plan["exceptions"][0].update(visit_id=foreign["id"], car=foreign["car"])
        self.reject("duplicate or unexpected visit")

    def test_exception_requires_reason(self):
        self.plan["exceptions"][0]["reason"] = " "
        self.reject("missing exception reason")

    def test_coverage_count(self):
        self.plan["coverage"] += 1
        self.reject("incomplete coverage")

    def test_stale_projection(self):
        self.plan["revision"] += 1
        self.reject("stale revision")


if __name__ == "__main__":
    with open(sys.argv.pop(), encoding="utf-8") as fixture:
        workspace, comparison = json.load(fixture)
    unittest.main()

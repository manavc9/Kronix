"""Exercise the offline report entry point and adversarial variants of its fixture."""
import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

from reconcile_demo import FIXTURE, reconcile


def check():
    before = FIXTURE.read_bytes()
    rows = json.loads(before)
    command = [sys.executable, "-B", str(Path(__file__).with_name("reconcile_demo.py"))]
    output = subprocess.check_output(command)
    assert subprocess.check_output(command) == output
    report = json.loads(output)
    assert report == reconcile(list(reversed(rows)))
    assert [entry["source"] for entry in report] == rows
    assert [(entry["source"]["work_order"]["id"], entry["visit"], entry["state"])
            for entry in report if entry["disposition"] == "candidate"] == [
                (11, "first", "open"), (21, "first", "closed"), (22, "return", "open")]
    assert all(entry["approval"] == entry["materials"] == "unknown" for entry in report[:3])
    assert all(entry["disposition"] == "review" and "visit" not in entry for entry in report[3:])
    assert all("multiple open work orders" in entry["reasons"] for entry in report[3:5])
    assert all("ambiguous source label" in entry["reasons"] for entry in report[5:])

    for change in ("duplicate", "missing closure", "late closure"):
        variant = deepcopy(rows)
        if change == "duplicate":
            variant.append(deepcopy(variant[1]))
        elif change == "missing closure":
            variant[1]["status_event"] = None
        else:
            variant[1]["status_event"]["created_at"] = "2030-02-02T12:00:00"
        untouched = deepcopy(variant)
        result = reconcile(variant)
        assert len(result) == len(variant) and variant == untouched
        assert result == reconcile(variant[::-1])
        assert all(entry["disposition"] == "review" for entry in result
                   if entry["source"]["work_order"]["car_id"] == 2)
    assert FIXTURE.read_bytes() == before
    print("Offline reconciliation passed: 7 input rows, 3 visit candidates, 4 for review; "
          "duplicate ID, closure chronology and order checks passed.")


if __name__ == "__main__":
    check()

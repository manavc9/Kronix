"""Report on the bundled fictional projection only. Run: python3 -B tests/reconcile_demo.py

KRX-027 integrated CI 49111035739 passed. Legacy Car, WorkOrder and ActivityLog
fields are projected in fictional_work_orders.json. Locations 1 and 2 stand for
Thornfield and Harwick in this fixture. Legacy status updates to Completed or
Cancelled set is_closed. Require a matching dated event before a later arrival.
A candidate describes a source visit only. Destination IDs, source completeness,
identity authority, gate conversion and production migration remain unresolved.
"""
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path


FIXTURE = Path(__file__).with_name("fictional_work_orders.json")


def reconcile(rows):
    orders = Counter(row["work_order"]["id"] for row in rows)
    labels = defaultdict(set)
    groups = defaultdict(list)
    reasons = defaultdict(set)
    for row in rows:
        car, order = row["car"], row["work_order"]
        key = order["car_id"]
        label = (car["car_mark"], car["car_number"])
        labels[label].add(key)
        groups[key].append(row)
        if car["id"] != key or label[0] != "DEMO" or not re.fullmatch("[0-9]{6}", label[1]):
            reasons[key].add("inconsistent or unsupported fictional label")
        if orders[order["id"]] != 1:
            reasons[key].add("duplicate work order ID")
        if order["location_id"] not in (1, 2):
            reasons[key].add("unknown fixture location")
        if order["estimate_approved"] is not None or order["parts_status"] not in (None, "Unknown"):
            reasons[key].add("gate evidence needs separate interpretation")

    report = []
    for key, group in groups.items():
        problems = reasons[key]
        car_labels = {(r["car"]["car_mark"], r["car"]["car_number"]) for r in group}
        if len(car_labels) != 1 or any(len(labels[label]) != 1 for label in car_labels):
            problems.add("ambiguous source label")
        history = sorted(group, key=lambda r: r["work_order"]["visit_number"])
        if sum(r["work_order"]["is_closed"] is False for r in history) > 1:
            problems.add("multiple open work orders")
        previous_close = None
        for index, row in enumerate(history, 1):
            order, event = row["work_order"], row["status_event"]
            try:
                arrival = date.fromisoformat(order["date_arrived"])
                if order["visit_number"] != index or (index > 1 and
                        (previous_close is None or previous_close >= arrival)):
                    problems.add("incomplete or overlapping visit sequence")
                previous_close = None
                if order["is_closed"] is True:
                    if (not event or event["work_order_id"] != order["id"] or
                            event["field_name"] != "status" or event["new_value"] not in ("Completed", "Cancelled")):
                        problems.add("missing linked closure evidence")
                    else:
                        previous_close = datetime.fromisoformat(event["created_at"]).date()
                        if previous_close < arrival:
                            problems.add("closure precedes arrival")
                elif order["is_closed"] is not False or event is not None:
                    problems.add("inconsistent closure evidence")
            except (TypeError, ValueError):
                problems.add("unusable chronology")
        for row in history:
            order = row["work_order"]
            result = dict(source=row, disposition="review" if problems else "candidate",
                          reasons=sorted(problems))
            if not problems:
                result.update(visit="first" if order["visit_number"] == 1 else "return",
                              state="closed" if order["is_closed"] else "open",
                              approval="unknown", materials="unknown")
            report.append(result)
    return sorted(report, key=lambda entry: (entry["source"]["work_order"]["id"],
                                             json.dumps(entry["source"], sort_keys=True)))


if __name__ == "__main__":
    print(json.dumps(reconcile(json.loads(FIXTURE.read_text())), sort_keys=True, indent=2))

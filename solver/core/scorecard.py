"""
solver/core/scorecard.py
------------------------
Metrics computed from any Schedule, regardless of which engine produced it.

All metrics are derived from Schedule + Task data only.
No imports from app/ or Kronix-specific code.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import date
from typing import Dict, List, Optional

from .models import Assignment, Schedule, Scorecard, Task, TaskStage


def compute_scorecard(
    schedule: Schedule,
    tasks: List[Task],
    previous_schedule: Optional[Schedule] = None,
) -> Scorecard:
    """
    Derive standard metrics from a Schedule.

    Parameters
    ----------
    schedule
        The schedule to evaluate.
    tasks
        All tasks (including unscheduled ones) — provides context such as
        revenue, customer_id, arrival_date, days_in_system.
    previous_schedule
        If provided, churn_count is computed by comparing MAIN_REPAIR
        start dates.  Pass None to get churn_count = 0.
    """
    solve_dt = schedule.solve_date or date.today()

    task_map: Dict[str, Task] = {t.id: t for t in tasks}
    assignment_map: Dict[str, Assignment] = {
        a.task_id: a for a in schedule.assignments
    }

    # ── Per-car totals ─────────────────────────────────────────────────────────
    # Group assignments by car_id using the task registry
    car_assignments: Dict[str, List[Assignment]] = defaultdict(list)
    for a in schedule.assignments:
        task = task_map.get(a.task_id)
        if task:
            car_assignments[task.car_id].append(a)

    # For TAT: arrival_date → last planned end date
    tat_values: List[int] = []
    per_customer_tats: Dict[str, List[int]] = defaultdict(list)
    revenue_by_month: Dict[str, float] = defaultdict(float)
    total_revenue = 0.0

    for car_id, car_asgns in car_assignments.items():
        # Find the primary task (MAIN_REPAIR) for this car
        main_task = _primary_task(car_id, tasks)
        if main_task is None:
            continue

        # Last scheduled end across all stages for this car
        last_end = max(a.end_date for a in car_asgns)

        # TAT = days already in system + days remaining until last planned end
        days_elapsed = main_task.days_in_system
        days_remaining = max(0, (last_end - solve_dt).days)
        tat = days_elapsed + days_remaining
        tat_values.append(tat)

        # Per-customer TAT
        if main_task.customer_id:
            per_customer_tats[main_task.customer_id].append(tat)

        # Revenue: attribute to the month when MAIN_REPAIR ends
        main_asgn = assignment_map.get(main_task.id)
        if main_asgn:
            key = main_asgn.end_date.strftime('%Y-%m')
            revenue_by_month[key] += main_task.estimated_revenue
            total_revenue += main_task.estimated_revenue

    # ── Aggregate metrics ──────────────────────────────────────────────────────
    total_car_days = sum(tat_values)
    over_60 = sum(1 for t in tat_values if t > 60)
    median_tat = statistics.median(tat_values) if tat_values else 0.0

    per_customer_avg: Dict[str, float] = {
        cid: statistics.mean(tats)
        for cid, tats in per_customer_tats.items()
    }
    per_customer_worst: Dict[str, int] = {
        cid: max(tats) for cid, tats in per_customer_tats.items()
    }

    # ── Churn: how many MAIN_REPAIR starts moved vs previous schedule ──────────
    churn_count = 0
    if previous_schedule:
        prev_map: Dict[str, Assignment] = {
            a.task_id: a for a in previous_schedule.assignments
        }
        for a in schedule.assignments:
            task = task_map.get(a.task_id)
            if task and task.stage == TaskStage.MAIN_REPAIR:
                prev = prev_map.get(a.task_id)
                if prev and abs((a.start_date - prev.start_date).days) > 1:
                    churn_count += 1

    # ── Coverage counts ────────────────────────────────────────────────────────
    main_repair_ids = {t.id for t in tasks if t.stage == TaskStage.MAIN_REPAIR}
    scheduled_count   = sum(
        1 for tid in main_repair_ids if tid in assignment_map
    )
    unscheduled_count = sum(
        1 for tid in schedule.unscheduled_task_ids if tid in main_repair_ids
    )

    return Scorecard(
        total_car_days=total_car_days,
        cars_exceeding_60_days=over_60,
        median_tat_days=float(median_tat),
        per_customer_avg_tat=per_customer_avg,
        per_customer_worst_tat=per_customer_worst,
        revenue_by_month=dict(revenue_by_month),
        total_scheduled_revenue=total_revenue,
        churn_count=churn_count,
        scheduled_count=scheduled_count,
        unscheduled_count=unscheduled_count,
    )


def compare_scorecards(a: Scorecard, b: Scorecard) -> Dict[str, Dict]:
    """
    Side-by-side comparison of two scorecards.
    Returns a dict of metric → {a: value, b: value, delta: b-a}.
    """
    def _delta(av, bv):
        try:
            return round(bv - av, 2)
        except TypeError:
            return None

    scalar_fields = [
        'total_car_days', 'cars_exceeding_60_days', 'median_tat_days',
        'total_scheduled_revenue', 'switching_moves', 'switching_cost',
        'churn_count', 'scheduled_count', 'unscheduled_count',
    ]
    result = {}
    for f in scalar_fields:
        av = getattr(a, f)
        bv = getattr(b, f)
        result[f] = {'a': av, 'b': bv, 'delta': _delta(av, bv)}
    return result


# ── Helpers ───────────────────────────────────────────────────────────────────

def _primary_task(car_id: str, tasks: List[Task]) -> Optional[Task]:
    """Return the MAIN_REPAIR task for a given car, or None."""
    for t in tasks:
        if t.car_id == car_id and t.stage == TaskStage.MAIN_REPAIR:
            return t
    return None

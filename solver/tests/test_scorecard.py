"""
solver/tests/test_scorecard.py
-------------------------------
Unit tests for solver/core/scorecard.py.
"""

from datetime import date, timedelta

from solver.core.models import (
    Assignment, Resource, ResourceType, Schedule, Task, TaskStage,
)
from solver.core.scorecard import compare_scorecards, compute_scorecard

TODAY = date(2026, 8, 12)


def _task(task_id, car_id, stage=TaskStage.MAIN_REPAIR, revenue=10000.0,
          days_in=20, customer='cust_A', priority=3, projected_out=None):
    return Task(
        id=task_id, car_id=car_id, stage=stage,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general'}),
        duration_hours=40.0,
        estimated_revenue=revenue,
        priority=priority,
        days_in_system=days_in,
        arrival_date=TODAY - timedelta(days=days_in),
        customer_id=customer,
        projected_outbound=projected_out or TODAY + timedelta(days=30),
        facility_id='fac_1',
    )


def _asgn(task_id, start_offset, duration_days, resource_id='r1'):
    start = TODAY + timedelta(days=start_offset)
    end   = start + timedelta(days=duration_days)
    return Assignment(task_id, resource_id, start, end)


# ── Basic metrics ─────────────────────────────────────────────────────────────

def test_total_car_days_one_car():
    """TAT = days already elapsed + days remaining after schedule."""
    task = _task('t1', 'car_1', days_in=10)
    asgn = _asgn('t1', start_offset=0, duration_days=5)   # ends in 5 days
    sched = Schedule(assignments=[asgn], solve_date=TODAY)

    sc = compute_scorecard(sched, [task])

    # Expected TAT: 10 already in + 5 remaining = 15
    assert sc.total_car_days == 15


def test_total_car_days_two_cars():
    tasks = [
        _task('t1', 'car_1', days_in=10),
        _task('t2', 'car_2', days_in=20),
    ]
    assignments = [
        _asgn('t1', start_offset=0, duration_days=5),    # TAT = 10 + 5 = 15
        _asgn('t2', start_offset=0, duration_days=10),   # TAT = 20 + 10 = 30
    ]
    sched = Schedule(assignments=assignments, solve_date=TODAY)
    sc = compute_scorecard(sched, tasks)
    assert sc.total_car_days == 45


def test_cars_exceeding_60_days():
    tasks = [
        _task('t1', 'car_1', days_in=55),   # 55 + 10 = 65 days → over 60
        _task('t2', 'car_2', days_in=10),   # 10 + 5  = 15 days → under 60
    ]
    assignments = [
        _asgn('t1', 0, 10),
        _asgn('t2', 0, 5),
    ]
    sched = Schedule(assignments=assignments, solve_date=TODAY)
    sc = compute_scorecard(sched, tasks)
    assert sc.cars_exceeding_60_days == 1


def test_no_cars_exceeding_60():
    tasks = [_task('t1', 'car_1', days_in=5)]
    sched = Schedule(assignments=[_asgn('t1', 0, 5)], solve_date=TODAY)
    sc = compute_scorecard(sched, tasks)
    assert sc.cars_exceeding_60_days == 0


# ── Per-customer metrics ──────────────────────────────────────────────────────

def test_per_customer_avg_tat():
    tasks = [
        _task('t1', 'car_1', days_in=10, customer='cust_A'),
        _task('t2', 'car_2', days_in=20, customer='cust_A'),
    ]
    assignments = [
        _asgn('t1', 0, 5),    # TAT 15
        _asgn('t2', 0, 5),    # TAT 25
    ]
    sched = Schedule(assignments=assignments, solve_date=TODAY)
    sc = compute_scorecard(sched, tasks)
    # Average for cust_A = (15 + 25) / 2 = 20
    assert sc.per_customer_avg_tat['cust_A'] == 20.0


def test_per_customer_worst_tat():
    tasks = [
        _task('t1', 'car_1', days_in=10, customer='cust_B'),
        _task('t2', 'car_2', days_in=50, customer='cust_B'),
    ]
    assignments = [
        _asgn('t1', 0, 5),    # TAT 15
        _asgn('t2', 0, 5),    # TAT 55
    ]
    sched = Schedule(assignments=assignments, solve_date=TODAY)
    sc = compute_scorecard(sched, tasks)
    assert sc.per_customer_worst_tat['cust_B'] == 55


# ── Revenue by month ──────────────────────────────────────────────────────────

def test_revenue_by_month():
    tasks = [
        _task('t1', 'car_1', revenue=10000.0),
        _task('t2', 'car_2', revenue=5000.0),
    ]
    # t1 ends in August, t2 ends in September
    a1 = Assignment('t1', 'r1', TODAY, date(2026, 8, 20))
    a2 = Assignment('t2', 'r1', date(2026, 9, 1), date(2026, 9, 10))
    sched = Schedule(assignments=[a1, a2], solve_date=TODAY)
    sc = compute_scorecard(sched, tasks)

    assert '2026-08' in sc.revenue_by_month
    assert '2026-09' in sc.revenue_by_month
    assert sc.revenue_by_month['2026-08'] == 10000.0
    assert sc.revenue_by_month['2026-09'] == 5000.0
    assert sc.total_scheduled_revenue == 15000.0


# ── Scheduled / unscheduled counts ───────────────────────────────────────────

def test_scheduled_and_unscheduled_counts():
    tasks = [
        _task('t1', 'car_1'),
        _task('t2', 'car_2'),
    ]
    sched = Schedule(
        assignments=[_asgn('t1', 0, 5)],
        unscheduled_task_ids=['t2'],
        solve_date=TODAY,
    )
    sc = compute_scorecard(sched, tasks)
    assert sc.scheduled_count == 1
    assert sc.unscheduled_count == 1


# ── Churn count ───────────────────────────────────────────────────────────────

def test_churn_count_no_change():
    task = _task('t1', 'car_1')
    asgn = _asgn('t1', 0, 5)
    old_sched = Schedule(assignments=[asgn], solve_date=TODAY)
    new_sched = Schedule(assignments=[asgn], solve_date=TODAY)
    sc = compute_scorecard(new_sched, [task], previous_schedule=old_sched)
    assert sc.churn_count == 0


def test_churn_count_start_moved():
    task = _task('t1', 'car_1')
    old_asgn = Assignment('t1', 'r1', TODAY, TODAY + timedelta(days=5))
    new_asgn = Assignment('t1', 'r1', TODAY + timedelta(days=10), TODAY + timedelta(days=15))

    old_sched = Schedule(assignments=[old_asgn], solve_date=TODAY)
    new_sched = Schedule(assignments=[new_asgn], solve_date=TODAY)
    sc = compute_scorecard(new_sched, [task], previous_schedule=old_sched)
    assert sc.churn_count == 1


# ── compare_scorecards ────────────────────────────────────────────────────────

def test_compare_scorecards_delta():
    from solver.core.models import Scorecard
    sc_a = Scorecard(total_car_days=100, cars_exceeding_60_days=2)
    sc_b = Scorecard(total_car_days=90,  cars_exceeding_60_days=1)
    cmp = compare_scorecards(sc_a, sc_b)

    assert cmp['total_car_days']['a'] == 100
    assert cmp['total_car_days']['b'] == 90
    assert cmp['total_car_days']['delta'] == -10
    assert cmp['cars_exceeding_60_days']['delta'] == -1

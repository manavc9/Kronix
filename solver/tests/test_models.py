"""
solver/tests/test_models.py
----------------------------
Unit tests for solver/core/models.py.
"""

from datetime import date, timedelta

import pytest

from solver.core.models import (
    Constraint, ConstraintType, DateRange,
    Objective, ObjectiveTerm, Resource, ResourceType,
    Schedule, Scorecard, Task, TaskStage,
)


# ── DateRange ─────────────────────────────────────────────────────────────────

def test_date_range_contains():
    dr = DateRange(date(2026, 1, 1), date(2026, 1, 31))
    assert dr.contains(date(2026, 1, 15))
    assert dr.contains(date(2026, 1, 1))
    assert dr.contains(date(2026, 1, 31))
    assert not dr.contains(date(2025, 12, 31))
    assert not dr.contains(date(2026, 2, 1))


def test_date_range_invalid():
    with pytest.raises(ValueError):
        DateRange(date(2026, 2, 1), date(2026, 1, 1))


# ── Resource ──────────────────────────────────────────────────────────────────

def _make_task(
    stage=TaskStage.MAIN_REPAIR,
    rtype=ResourceType.SHOP_SPOT,
    caps=frozenset({'general'}),
    facility='fac_1',
) -> Task:
    return Task(
        id='t1',
        car_id='car_1',
        stage=stage,
        resource_type=rtype,
        required_capabilities=caps,
        duration_hours=40.0,
        facility_id=facility,
    )


def test_resource_can_serve_matching():
    r = Resource('r1', ResourceType.SHOP_SPOT, frozenset({'general'}), 'fac_1')
    t = _make_task()
    assert r.can_serve(t)


def test_resource_rejects_wrong_type():
    r = Resource('r1', ResourceType.CLEANING_RACK, frozenset({'general'}), 'fac_1')
    t = _make_task(rtype=ResourceType.SHOP_SPOT)
    assert not r.can_serve(t)


def test_resource_rejects_wrong_facility():
    r = Resource('r1', ResourceType.SHOP_SPOT, frozenset({'general'}), 'fac_2')
    t = _make_task(facility='fac_1')
    assert not r.can_serve(t)


def test_resource_rejects_insufficient_capabilities():
    r = Resource('r1', ResourceType.SHOP_SPOT, frozenset({'general'}), 'fac_1')
    t = _make_task(caps=frozenset({'general', 'oversize'}))
    assert not r.can_serve(t)


def test_resource_accepts_superset_capabilities():
    r = Resource('r1', ResourceType.SHOP_SPOT, frozenset({'general', 'oversize', 'fall_arrest'}), 'fac_1')
    t = _make_task(caps=frozenset({'general', 'oversize'}))
    assert r.can_serve(t)


# ── Task ──────────────────────────────────────────────────────────────────────

def test_task_revenue_per_hour():
    t = Task(
        id='t1', car_id='c1', stage=TaskStage.MAIN_REPAIR,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general'}),
        duration_hours=40.0,
        estimated_revenue=8000.0,
    )
    assert t.revenue_per_hour == 200.0


def test_task_revenue_per_hour_zero_hours():
    t = Task(
        id='t1', car_id='c1', stage=TaskStage.MAIN_REPAIR,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general'}),
        duration_hours=0.0,
        estimated_revenue=8000.0,
    )
    # Should not divide by zero
    assert t.revenue_per_hour == 8000.0


# ── Constraint ────────────────────────────────────────────────────────────────

def test_constraint_material_eta():
    eta = date(2026, 4, 1)
    c = Constraint.material_eta('task_1', eta)
    assert c.constraint_type == ConstraintType.MATERIAL_ETA
    assert c.task_id == 'task_1'
    assert c.earliest_allowed_start() == eta


def test_constraint_approval_required():
    appr = date(2026, 3, 15)
    c = Constraint.approval_required('task_1', appr)
    assert c.constraint_type == ConstraintType.APPROVAL_REQUIRED
    assert c.earliest_allowed_start() == appr


def test_constraint_hard_lock():
    lock = date(2026, 3, 20)
    c = Constraint.hard_lock('task_1', lock)
    assert c.constraint_type == ConstraintType.HARD_LOCK
    assert c.earliest_allowed_start() == lock


def test_constraint_committed_pod_no_start():
    c = Constraint.committed_pod('task_1', date(2026, 4, 15))
    # committed_pod is not a start-date constraint
    assert c.earliest_allowed_start() is None


# ── Objective ─────────────────────────────────────────────────────────────────

def test_objective_default_weight():
    obj = Objective(ObjectiveTerm.MINIMIZE_CAR_DAYS)
    assert obj.weight == 1.0


def test_objective_custom_weight():
    obj = Objective(ObjectiveTerm.CUSTOMER_FAIRNESS, weight=3.5)
    assert obj.weight == 3.5


# ── Schedule ──────────────────────────────────────────────────────────────────

def test_schedule_assignment_for():
    from solver.core.models import Assignment
    a1 = Assignment('t1', 'r1', date(2026, 3, 1), date(2026, 3, 10))
    a2 = Assignment('t2', 'r2', date(2026, 3, 5), date(2026, 3, 15))
    s = Schedule(assignments=[a1, a2])
    assert s.assignment_for('t1') is a1
    assert s.assignment_for('t2') is a2
    assert s.assignment_for('t99') is None


def test_schedule_assignments_for_car():
    from solver.core.models import Assignment

    tasks = [
        Task('t1', 'car_1', TaskStage.CLEANING, ResourceType.CLEANING_RACK,
             frozenset({'general'}), 16.0),
        Task('t2', 'car_1', TaskStage.MAIN_REPAIR, ResourceType.SHOP_SPOT,
             frozenset({'general'}), 40.0),
        Task('t3', 'car_2', TaskStage.MAIN_REPAIR, ResourceType.SHOP_SPOT,
             frozenset({'general'}), 30.0),
    ]
    assignments = [
        Assignment('t1', 'r1', date(2026, 3, 1), date(2026, 3, 3)),
        Assignment('t2', 'r2', date(2026, 3, 4), date(2026, 3, 10)),
        Assignment('t3', 'r2', date(2026, 3, 10), date(2026, 3, 15)),
    ]
    s = Schedule(assignments=assignments)
    car1_asgns = s.assignments_for_car('car_1', tasks)
    assert len(car1_asgns) == 2
    car2_asgns = s.assignments_for_car('car_2', tasks)
    assert len(car2_asgns) == 1

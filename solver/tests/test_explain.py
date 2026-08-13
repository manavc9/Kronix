"""
solver/tests/test_explain.py
-----------------------------
Tests for the explain layer: diff.py and narrate.py.
"""

from datetime import date, timedelta

from solver.core.models import (
    Assignment, Constraint, Resource, ResourceType,
    Schedule, Task, TaskStage,
)
from solver.explain.diff import ScheduleChange, diff_schedules
from solver.explain.narrate import narrate_changes, narrate_schedule, narrate_unscheduled

TODAY = date(2026, 8, 12)


def _task(task_id, car_id, stage=TaskStage.MAIN_REPAIR, days_in=10):
    return Task(
        id=task_id, car_id=car_id, stage=stage,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general'}),
        duration_hours=40.0,
        days_in_system=days_in,
        arrival_date=TODAY - timedelta(days=days_in),
        facility_id='fac_1',
        estimated_revenue=8000.0,
    )


def _asgn(task_id, offset, duration=5, resource_id='r1', reason='resource_available'):
    start = TODAY + timedelta(days=offset)
    end   = start + timedelta(days=duration)
    return Assignment(task_id, resource_id, start, end,
                      metadata={'binding_reason': reason, 'binding_detail': ''})


# ── diff_schedules ────────────────────────────────────────────────────────────

def test_diff_no_change():
    tasks = [_task('t1', 'car_1')]
    asgn  = _asgn('t1', 0)
    old   = Schedule(assignments=[asgn], solve_date=TODAY)
    new   = Schedule(assignments=[asgn], solve_date=TODAY)
    changes = diff_schedules(old, new, tasks)
    assert changes == []


def test_diff_start_pushed_out():
    tasks = [_task('t1', 'car_1')]
    old_a = _asgn('t1', 0)
    new_a = _asgn('t1', 10)
    old   = Schedule(assignments=[old_a], solve_date=TODAY)
    new   = Schedule(assignments=[new_a], solve_date=TODAY)
    changes = diff_schedules(old, new, tasks)
    assert len(changes) == 1
    ch = changes[0]
    assert ch.delta_days == 10


def test_diff_start_pulled_forward():
    tasks = [_task('t1', 'car_1')]
    old_a = _asgn('t1', 10)
    new_a = _asgn('t1', 3)
    changes = diff_schedules(
        Schedule(assignments=[old_a], solve_date=TODAY),
        Schedule(assignments=[new_a], solve_date=TODAY),
        tasks,
    )
    assert len(changes) == 1
    assert changes[0].delta_days == -7


def test_diff_newly_scheduled():
    tasks = [_task('t1', 'car_1')]
    new_a = _asgn('t1', 5)
    old   = Schedule(assignments=[], solve_date=TODAY)
    new   = Schedule(assignments=[new_a], solve_date=TODAY)
    changes = diff_schedules(old, new, tasks)
    assert len(changes) == 1
    assert changes[0].is_newly_scheduled


def test_diff_newly_unscheduled():
    tasks = [_task('t1', 'car_1')]
    old_a = _asgn('t1', 0)
    old   = Schedule(assignments=[old_a], solve_date=TODAY)
    new   = Schedule(assignments=[], unscheduled_task_ids=['t1'], solve_date=TODAY)
    changes = diff_schedules(old, new, tasks)
    assert len(changes) == 1
    assert changes[0].is_newly_unscheduled


def test_diff_resource_changed():
    tasks = [_task('t1', 'car_1')]
    old_a = _asgn('t1', 0, resource_id='r1')
    new_a = _asgn('t1', 0, resource_id='r2')
    changes = diff_schedules(
        Schedule(assignments=[old_a], solve_date=TODAY),
        Schedule(assignments=[new_a], solve_date=TODAY),
        tasks,
    )
    assert len(changes) == 1
    assert changes[0].resource_changed


def test_diff_threshold_suppresses_small_moves():
    """Moves of ≤ threshold_days=2 are not reported."""
    tasks = [_task('t1', 'car_1')]
    old_a = _asgn('t1', 0)
    new_a = _asgn('t1', 2)   # 2-day shift
    changes = diff_schedules(
        Schedule(assignments=[old_a], solve_date=TODAY),
        Schedule(assignments=[new_a], solve_date=TODAY),
        tasks, threshold_days=2,
    )
    assert changes == []


def test_diff_multiple_tasks_only_changed_reported():
    tasks = [_task('t1', 'car_1'), _task('t2', 'car_2')]
    a1_old = _asgn('t1', 0)
    a1_new = _asgn('t1', 0)    # unchanged
    a2_old = _asgn('t2', 0)
    a2_new = _asgn('t2', 5)    # changed by 5 days
    changes = diff_schedules(
        Schedule(assignments=[a1_old, a2_old], solve_date=TODAY),
        Schedule(assignments=[a1_new, a2_new], solve_date=TODAY),
        tasks,
    )
    assert len(changes) == 1
    assert changes[0].task_id == 't2'


# ── narrate_changes ───────────────────────────────────────────────────────────

def test_narrate_pushed_out():
    task = _task('t1', 'car_1')
    change = ScheduleChange(
        task_id='t1', car_id='car_1', stage=TaskStage.MAIN_REPAIR,
        old_start=TODAY, new_start=TODAY + timedelta(days=5),
        old_end=TODAY + timedelta(days=5), new_end=TODAY + timedelta(days=10),
        old_resource_id='r1', new_resource_id='r1',
    )
    new_asgn = _asgn('t1', 5, reason='material_eta')
    new_sched = Schedule(assignments=[new_asgn], solve_date=TODAY)
    lines = narrate_changes([change], [task], [], new_sched)
    assert len(lines) == 1
    assert 'moved back' in lines[0]
    assert '5d' in lines[0]


def test_narrate_pulled_forward():
    task = _task('t1', 'car_1')
    change = ScheduleChange(
        task_id='t1', car_id='car_1', stage=TaskStage.MAIN_REPAIR,
        old_start=TODAY + timedelta(days=10), new_start=TODAY + timedelta(days=3),
        old_end=TODAY + timedelta(days=15), new_end=TODAY + timedelta(days=8),
        old_resource_id='r1', new_resource_id='r1',
    )
    new_asgn = _asgn('t1', 3, reason='resource_available')
    new_sched = Schedule(assignments=[new_asgn], solve_date=TODAY)
    lines = narrate_changes([change], [task], [], new_sched)
    assert 'pulled forward' in lines[0]
    assert '7d' in lines[0]


def test_narrate_newly_scheduled():
    task = _task('t1', 'car_1')
    change = ScheduleChange(
        task_id='t1', car_id='car_1', stage=TaskStage.MAIN_REPAIR,
        old_start=None, new_start=TODAY + timedelta(days=5),
        old_end=None, new_end=TODAY + timedelta(days=10),
        old_resource_id=None, new_resource_id='r1',
    )
    new_sched = Schedule(assignments=[_asgn('t1', 5)], solve_date=TODAY)
    lines = narrate_changes([change], [task], [], new_sched)
    assert 'newly scheduled' in lines[0]


def test_narrate_newly_unscheduled():
    task = _task('t1', 'car_1')
    change = ScheduleChange(
        task_id='t1', car_id='car_1', stage=TaskStage.MAIN_REPAIR,
        old_start=TODAY, new_start=None,
        old_end=TODAY + timedelta(days=5), new_end=None,
        old_resource_id='r1', new_resource_id=None,
    )
    new_sched = Schedule(assignments=[], unscheduled_task_ids=['t1'], solve_date=TODAY)
    lines = narrate_changes([change], [task], [], new_sched)
    assert 'dropped from schedule' in lines[0]


# ── narrate_unscheduled ───────────────────────────────────────────────────────

def test_narrate_unscheduled_material_reason():
    task = _task('t1', 'car_1')
    eta  = TODAY + timedelta(days=30)
    cst  = Constraint.material_eta('t1', eta)
    sched = Schedule(unscheduled_task_ids=['t1'], solve_date=TODAY)
    lines = narrate_unscheduled(sched, [task], [cst])
    assert len(lines) == 1
    assert 'material' in lines[0].lower()


def test_narrate_unscheduled_approval_reason():
    task = _task('t1', 'car_1')
    appr = TODAY + timedelta(days=14)
    cst  = Constraint.approval_required('t1', appr)
    sched = Schedule(unscheduled_task_ids=['t1'], solve_date=TODAY)
    lines = narrate_unscheduled(sched, [task], [cst])
    assert 'approval' in lines[0].lower()


# ── narrate_schedule ──────────────────────────────────────────────────────────

def test_narrate_schedule_returns_one_line_per_main_repair():
    tasks = [
        _task('t1', 'car_1', stage=TaskStage.CLEANING),
        _task('t2', 'car_1', stage=TaskStage.MAIN_REPAIR),
    ]
    assignments = [
        _asgn('t1', 0, resource_id='rack_1', reason='resource_available'),
        _asgn('t2', 3, resource_id='r1',    reason='dependency'),
    ]
    sched = Schedule(assignments=assignments, solve_date=TODAY)
    lines = narrate_schedule(sched, tasks, [], [], stages=[TaskStage.MAIN_REPAIR])
    assert len(lines) == 1
    assert 'Main Repair' in lines[0]

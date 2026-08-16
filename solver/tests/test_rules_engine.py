"""
solver/tests/test_rules_engine.py
-----------------------------------
Integration tests for the Phase 1 rules-based engine.

Tests use pure in-memory inputs — no Flask app context required.
"""

from datetime import date, timedelta

import pytest

from solver.core.models import (
    Assignment, Constraint, Objective, ObjectiveTerm,
    Resource, ResourceType, Schedule, Task, TaskStage,
)
from solver.core.rules_engine import RulesEngine

TODAY = date(2026, 8, 12)   # fixed for determinism


# ── Factories ─────────────────────────────────────────────────────────────────

def _shop_spot(resource_id: str, facility: str = 'fac_1') -> Resource:
    return Resource(resource_id, ResourceType.SHOP_SPOT, frozenset({'general'}), facility)


def _cleaning_rack(resource_id: str, facility: str = 'fac_1') -> Resource:
    return Resource(resource_id, ResourceType.CLEANING_RACK, frozenset({'general'}), facility)


def _repair_task(
    task_id: str,
    car_id: str,
    hours: float = 40.0,
    revenue: float = 8000.0,
    priority: int = 3,
    days_in: int = 10,
    earliest: date | None = None,
    facility: str = 'fac_1',
    deps: list | None = None,
) -> Task:
    return Task(
        id=task_id,
        car_id=car_id,
        stage=TaskStage.MAIN_REPAIR,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general'}),
        duration_hours=hours,
        dependencies=deps or [],
        earliest_start=earliest,
        facility_id=facility,
        estimated_revenue=revenue,
        priority=priority,
        days_in_system=days_in,
        projected_outbound=TODAY + timedelta(days=30),
    )


def _cleaning_task(
    task_id: str,
    car_id: str,
    hours: float = 16.0,
    deps: list | None = None,
) -> Task:
    return Task(
        id=task_id,
        car_id=car_id,
        stage=TaskStage.CLEANING,
        resource_type=ResourceType.CLEANING_RACK,
        required_capabilities=frozenset({'general'}),
        duration_hours=hours,
        dependencies=deps or [],
        facility_id='fac_1',
        days_in_system=5,
    )


def _objectives() -> list:
    return [Objective(ObjectiveTerm.MINIMIZE_CAR_DAYS)]


# ── Basic scheduling ──────────────────────────────────────────────────────────

def test_single_task_scheduled():
    """A single task with one resource is assigned."""
    engine = RulesEngine()
    tasks     = [_repair_task('t1', 'car_1')]
    resources = [_shop_spot('r1')]

    sched = engine.solve(
        tasks, resources, [], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    assert len(sched.assignments) == 1
    a = sched.assignments[0]
    assert a.task_id == 't1'
    assert a.resource_id == 'r1'
    assert a.start_date == TODAY


def test_two_tasks_one_resource_sequential():
    """Two tasks share one resource; they must be sequential (non-overlapping)."""
    engine = RulesEngine()
    tasks     = [_repair_task('t1', 'car_1'), _repair_task('t2', 'car_2')]
    resources = [_shop_spot('r1')]

    sched = engine.solve(
        tasks, resources, [], _objectives(),
        solve_date=TODAY, horizon_days=60, hours_per_day=8.0,
    )

    assert len(sched.assignments) == 2
    asgns = sorted(sched.assignments, key=lambda x: x.start_date)
    # Second task must start after the first ends
    assert asgns[1].start_date >= asgns[0].end_date


def test_two_tasks_two_resources_parallel():
    """Two tasks on two separate resources may run simultaneously."""
    engine = RulesEngine()
    tasks     = [_repair_task('t1', 'car_1', hours=40.0),
                 _repair_task('t2', 'car_2', hours=40.0)]
    resources = [_shop_spot('r1'), _shop_spot('r2')]

    sched = engine.solve(
        tasks, resources, [], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    assert len(sched.assignments) == 2
    # Both can start on the same day
    starts = {a.start_date for a in sched.assignments}
    assert len(starts) == 1   # both start TODAY


# ── Priority ordering ─────────────────────────────────────────────────────────

def test_higher_priority_scheduled_first():
    """Priority 1 car should be called in before priority 3 car."""
    engine = RulesEngine()
    # Both cars equally aged; priority differentiates them
    t_low  = _repair_task('t_low',  'car_low',  priority=3, days_in=10)
    t_high = _repair_task('t_high', 'car_high', priority=1, days_in=10)
    resources = [_shop_spot('r1')]

    sched = engine.solve(
        [t_low, t_high], resources, [], _objectives(),
        solve_date=TODAY, horizon_days=60,
    )

    asgns = {a.task_id: a for a in sched.assignments}
    # High-priority task should start first (on TODAY)
    assert asgns['t_high'].start_date < asgns['t_low'].start_date


def test_older_car_scheduled_first_over_younger():
    """Car with more days in system (past 60-day target) scores higher."""
    engine = RulesEngine()
    t_new = _repair_task('t_new', 'car_new', days_in=5,  priority=3)
    t_old = _repair_task('t_old', 'car_old', days_in=80, priority=3)
    resources = [_shop_spot('r1')]

    sched = engine.solve(
        [t_new, t_old], resources, [], _objectives(),
        solve_date=TODAY, horizon_days=120,
    )

    asgns = {a.task_id: a for a in sched.assignments}
    assert asgns['t_old'].start_date < asgns['t_new'].start_date


# ── Hard constraints ──────────────────────────────────────────────────────────

def test_material_eta_gate():
    """Task with future material ETA cannot start before that date."""
    engine = RulesEngine()
    eta = TODAY + timedelta(days=14)
    task      = _repair_task('t1', 'car_1')
    resources = [_shop_spot('r1')]
    cst       = Constraint.material_eta('t1', eta)

    sched = engine.solve(
        [task], resources, [cst], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    assert len(sched.assignments) == 1
    assert sched.assignments[0].start_date >= eta


def test_approval_gate():
    """Task cannot start before customer approval date."""
    engine = RulesEngine()
    appr = TODAY + timedelta(days=7)
    task      = _repair_task('t1', 'car_1')
    resources = [_shop_spot('r1')]
    cst       = Constraint.approval_required('t1', appr)

    sched = engine.solve(
        [task], resources, [cst], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    assert len(sched.assignments) == 1
    assert sched.assignments[0].start_date >= appr


def test_task_beyond_horizon_unscheduled():
    """Task with material ETA beyond horizon is left unscheduled."""
    engine = RulesEngine()
    eta = TODAY + timedelta(days=200)
    task      = _repair_task('t1', 'car_1')
    resources = [_shop_spot('r1')]
    cst       = Constraint.material_eta('t1', eta)

    sched = engine.solve(
        [task], resources, [cst], _objectives(),
        solve_date=TODAY, horizon_days=90,
    )

    assert sched.assignments == []
    assert 't1' in sched.unscheduled_task_ids


# ── Dependency (cleaning → repair) ────────────────────────────────────────────

def test_cleaning_before_repair():
    """MAIN_REPAIR task that depends on CLEANING cannot start until cleaning ends."""
    engine = RulesEngine()
    clean_task  = _cleaning_task('c1', 'car_1', hours=16.0)
    repair_task = _repair_task('r1', 'car_1', hours=40.0, deps=['c1'])
    resources   = [_cleaning_rack('rack_1'), _shop_spot('spot_1')]

    sched = engine.solve(
        [clean_task, repair_task], resources, [], _objectives(),
        solve_date=TODAY, horizon_days=30, hours_per_day=8.0,
    )

    asgns = {a.task_id: a for a in sched.assignments}
    assert 'c1' in asgns
    assert 'r1' in asgns

    # Repair must not start before cleaning ends
    assert asgns['r1'].start_date >= asgns['c1'].end_date


def test_cleaning_on_different_resource_type():
    """Cleaning must go to a CLEANING_RACK, not a SHOP_SPOT."""
    engine = RulesEngine()
    clean_task = _cleaning_task('c1', 'car_1')
    resources  = [_shop_spot('spot_1'), _cleaning_rack('rack_1')]

    sched = engine.solve(
        [clean_task], resources, [], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    assert len(sched.assignments) == 1
    assert sched.assignments[0].resource_id == 'rack_1'


# ── Capability matching ───────────────────────────────────────────────────────

def test_oversize_task_only_uses_oversize_resource():
    """A task requiring 'oversize' must not be placed on a 'general'-only resource."""
    engine = RulesEngine()
    task = Task(
        id='t1', car_id='car_1',
        stage=TaskStage.MAIN_REPAIR,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general', 'oversize'}),
        duration_hours=40.0,
        facility_id='fac_1',
    )
    general_only = Resource('r1', ResourceType.SHOP_SPOT, frozenset({'general'}), 'fac_1')
    oversize_res = Resource('r2', ResourceType.SHOP_SPOT, frozenset({'general', 'oversize'}), 'fac_1')

    sched = engine.solve(
        [task], [general_only, oversize_res], [], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    assert len(sched.assignments) == 1
    assert sched.assignments[0].resource_id == 'r2'


def test_no_matching_resource_leaves_task_unscheduled():
    """Task requiring 'oversize' with no oversize resource → unscheduled."""
    engine = RulesEngine()
    task = Task(
        id='t1', car_id='car_1',
        stage=TaskStage.MAIN_REPAIR,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general', 'oversize'}),
        duration_hours=40.0,
        facility_id='fac_1',
    )
    general_only = Resource('r1', ResourceType.SHOP_SPOT, frozenset({'general'}), 'fac_1')

    sched = engine.solve(
        [task], [general_only], [], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    assert sched.assignments == []
    assert 't1' in sched.unscheduled_task_ids


# ── Pinned tasks ──────────────────────────────────────────────────────────────

def test_pinned_task_is_not_rescheduled():
    """A pinned task is treated as already complete; the engine doesn't touch it."""
    engine = RulesEngine()
    pinned = Task(
        id='t_pinned', car_id='car_1',
        stage=TaskStage.MAIN_REPAIR,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general'}),
        duration_hours=40.0,
        facility_id='fac_1',
        is_pinned=True,
        earliest_start=TODAY + timedelta(days=5),
    )
    resources = [_shop_spot('r1')]

    sched = engine.solve(
        [pinned], resources, [], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    # The pinned task gets a synthetic assignment
    asgns = {a.task_id: a for a in sched.assignments}
    assert 't_pinned' in asgns
    assert asgns['t_pinned'].metadata.get('binding_reason') == 'pinned'


# ── Duration calculation ──────────────────────────────────────────────────────

def test_duration_rounds_up():
    """40 hours / 8 hours-per-day = exactly 5 days."""
    engine = RulesEngine()
    task = _repair_task('t1', 'car_1', hours=40.0)
    resources = [_shop_spot('r1')]

    sched = engine.solve(
        [task], resources, [], _objectives(),
        solve_date=TODAY, horizon_days=30, hours_per_day=8.0,
    )

    assert len(sched.assignments) == 1
    a = sched.assignments[0]
    assert (a.end_date - a.start_date).days == 5


def test_partial_day_rounds_up():
    """41 hours / 8 hours-per-day = 5.125 → rounds up to 6 days."""
    engine = RulesEngine()
    task = _repair_task('t1', 'car_1', hours=41.0)
    resources = [_shop_spot('r1')]

    sched = engine.solve(
        [task], resources, [], _objectives(),
        solve_date=TODAY, horizon_days=30, hours_per_day=8.0,
    )

    a = sched.assignments[0]
    assert (a.end_date - a.start_date).days == 6


# ── Multi-facility isolation ──────────────────────────────────────────────────

def test_tasks_stay_in_their_facility():
    """Tasks are only assigned to resources in the same facility."""
    engine = RulesEngine()
    task_a = _repair_task('ta', 'car_a', facility='fac_A')
    task_b = _repair_task('tb', 'car_b', facility='fac_B')
    res_a  = Resource('ra', ResourceType.SHOP_SPOT, frozenset({'general'}), 'fac_A')
    res_b  = Resource('rb', ResourceType.SHOP_SPOT, frozenset({'general'}), 'fac_B')

    sched = engine.solve(
        [task_a, task_b], [res_a, res_b], [], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    asgns = {a.task_id: a for a in sched.assignments}
    assert asgns['ta'].resource_id == 'ra'
    assert asgns['tb'].resource_id == 'rb'


# ── Metadata / explain ────────────────────────────────────────────────────────

def test_assignment_metadata_has_binding_reason():
    """Every assignment includes a binding_reason in metadata."""
    engine = RulesEngine()
    task      = _repair_task('t1', 'car_1')
    resources = [_shop_spot('r1')]

    sched = engine.solve(
        [task], resources, [], _objectives(), solve_date=TODAY, horizon_days=30,
    )

    assert len(sched.assignments) == 1
    assert 'binding_reason' in sched.assignments[0].metadata


def test_material_eta_binding_reason_recorded():
    """When material ETA gates a task, binding_reason == 'material_eta'."""
    engine = RulesEngine()
    eta = TODAY + timedelta(days=14)
    task      = _repair_task('t1', 'car_1')
    resources = [_shop_spot('r1')]
    cst       = Constraint.material_eta('t1', eta)

    sched = engine.solve(
        [task], resources, [cst], _objectives(),
        solve_date=TODAY, horizon_days=30,
    )

    a = sched.assignments[0]
    assert a.metadata['binding_reason'] == 'material_eta'


# ── Committed POD deadline enforcement ────────────────────────────────────────

def test_committed_pod_scheduled_before_deadline():
    """A committed car with a reachable deadline is scheduled; end_date <= pod_date."""
    # 24 hours = 3 days at 8 h/day.  POD = TODAY + 7. Latest start = TODAY + 4.
    # Resource is free from TODAY → task should start TODAY and finish TODAY + 3.
    engine = RulesEngine()
    task = _repair_task('t1', 'car_1', hours=24.0)
    pod  = TODAY + timedelta(days=7)
    cst  = Constraint.committed_pod('t1', pod)

    sched = engine.solve(
        [task], [_shop_spot('r1')], [cst], _objectives(),
        solve_date=TODAY, horizon_days=30, hours_per_day=8.0,
    )

    assert len(sched.assignments) == 1, 'Expected task to be scheduled'
    a = sched.assignments[0]
    assert a.end_date <= pod, f'end_date {a.end_date} must not exceed committed POD {pod}'


def test_committed_pod_miss_goes_unscheduled():
    """A committed car whose earliest start makes the deadline unreachable goes to unscheduled.

    Task B: 3 days duration, committed POD = TODAY+4, but earliest_start = TODAY+3.
    Earliest possible finish = TODAY+3+3 = TODAY+6 > POD → no valid slot exists → unscheduled.
    """
    engine = RulesEngine()
    pod = TODAY + timedelta(days=4)

    # earliest_start TODAY+3: the only possible finish is TODAY+6, which exceeds POD TODAY+4
    task_b = _repair_task('b', 'car_b', hours=24.0, days_in=1,
                          earliest=TODAY + timedelta(days=3))
    cst_b = Constraint.committed_pod('b', pod)

    sched = engine.solve(
        [task_b], [_shop_spot('r1')], [cst_b], _objectives(),
        solve_date=TODAY, horizon_days=30, hours_per_day=8.0,
    )

    assert 'b' not in {a.task_id for a in sched.assignments}, (
        'Committed task must not be scheduled when every possible finish exceeds its POD'
    )
    assert 'b' in sched.unscheduled_task_ids, 'Infeasible committed task must appear in unscheduled'


def test_committed_pod_urgency_wins_over_aging():
    """A committed car near its deadline beats a higher-aging uncommitted car for priority.

    With only one spot, the committed car (3 days, POD = TODAY+4) must be scheduled
    before the older uncommitted car (5 days, 80 days in system).
    """
    engine = RulesEngine()
    pod = TODAY + timedelta(days=4)

    task_old = _repair_task('old', 'car_old', hours=40.0, days_in=80)   # high aging
    task_pod = _repair_task('pod', 'car_pod', hours=24.0, days_in=2)    # near deadline
    cst_pod  = Constraint.committed_pod('pod', pod)

    sched = engine.solve(
        [task_old, task_pod], [_shop_spot('r1')], [cst_pod], _objectives(),
        solve_date=TODAY, horizon_days=30, hours_per_day=8.0,
    )

    asgns = {a.task_id: a for a in sched.assignments}
    assert 'pod' in asgns, 'Committed car must be scheduled'
    assert 'pod' in asgns and 'old' in asgns, 'Both tasks should be scheduled'
    assert asgns['pod'].start_date < asgns['old'].start_date, (
        'Committed car (near POD) must be scheduled before high-aging uncommitted car'
    )

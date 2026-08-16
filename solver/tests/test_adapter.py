"""
solver/tests/test_adapter.py
-----------------------------
Unit tests for solver/adapters/kronix_adapter.py.

Uses mock objects instead of a database so no Flask app context is needed.
"""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from solver.adapters.kronix_adapter import (
    _classify_spot, spot_to_resource, spots_to_resources,
    work_order_to_constraints, work_order_to_tasks,
)
from solver.core.models import ConstraintType, ResourceType, TaskStage

TODAY = date(2026, 8, 12)


# ── Mock builders ─────────────────────────────────────────────────────────────

def _spot(spot_id, name, is_active=True):
    return SimpleNamespace(id=spot_id, name=name, is_active=is_active)


def _car(car_id=1, customer_id=10, car_mark='KVLX', car_number='123456'):
    return SimpleNamespace(
        id=car_id, customer_id=customer_id,
        car_mark=car_mark, car_number=car_number,
    )


def _wo(
    wo_id=1,
    status='In Repair',
    is_closed=False,
    cleaning_required=True,
    cleaning_completed=None,
    repair_start_date=None,
    repair_completed_date=None,
    blast_paint_required=False,
    estimated_hours=40.0,
    estimated_revenue=8000.0,
    priority=3,
    car_type='Tank Car',
    parts_status='Available',
    parts_eta=None,
    estimate_approved=None,
    date_arrived=None,
    projected_outbound=None,
    actual_hours=0.0,
    bp_blast_hrs=0.0,
    bp_interior_coating_hrs=0.0,
    bp_lining_touchup_hrs=0.0,
    bp_buff_lining_hrs=0.0,
    bp_paint_booth_hrs=0.0,
):
    return SimpleNamespace(
        id=wo_id, status=status, is_closed=is_closed,
        cleaning_required=cleaning_required,
        cleaning_completed=cleaning_completed,
        repair_start_date=repair_start_date,
        repair_completed_date=repair_completed_date,
        blast_paint_required=blast_paint_required,
        estimated_hours=estimated_hours,
        estimated_revenue=estimated_revenue,
        priority=priority,
        car_type=car_type,
        parts_status=parts_status,
        parts_eta=parts_eta,
        estimate_approved=estimate_approved,
        date_arrived=date_arrived or (TODAY - timedelta(days=10)),
        projected_outbound=projected_outbound,
        actual_hours=actual_hours,
        bp_blast_hrs=bp_blast_hrs,
        bp_interior_coating_hrs=bp_interior_coating_hrs,
        bp_lining_touchup_hrs=bp_lining_touchup_hrs,
        bp_buff_lining_hrs=bp_buff_lining_hrs,
        bp_paint_booth_hrs=bp_paint_booth_hrs,
    )


# ── Spot classification ───────────────────────────────────────────────────────

@pytest.mark.parametrize('name,expected_type,expected_cap', [
    ('CL-1',    ResourceType.CLEANING_RACK, 'general'),
    ('CL-14',   ResourceType.CLEANING_RACK, 'general'),
    ('Bay-A-1', ResourceType.SHOP_SPOT,     'general'),
    ('Bay-B-3', ResourceType.SHOP_SPOT,     'general'),
    ('Bay-C-2', ResourceType.SHOP_SPOT,     'general'),
    ('Bay-D-5', ResourceType.SHOP_SPOT,     'general'),
    ('Bay-E-1', ResourceType.SHOP_SPOT,     'indoor'),
    ('Bay-F-2', ResourceType.SHOP_SPOT,     'outdoor'),
    ('SP-1',    ResourceType.SHOP_SPOT,     'surface_prep'),
    ('RW-3',    ResourceType.REPAIR_TRACK,  'general'),
])
def test_classify_spot(name, expected_type, expected_cap):
    rtype, caps = _classify_spot(name)
    assert rtype == expected_type
    assert expected_cap in caps


def test_unknown_spot_defaults_to_shop_spot():
    rtype, caps = _classify_spot('XYZ-99')
    assert rtype == ResourceType.SHOP_SPOT
    assert 'general' in caps


# ── spot_to_resource ──────────────────────────────────────────────────────────

def test_spot_to_resource_cleaning_rack():
    s = _spot(1, 'CL-3')
    r = spot_to_resource(s, 'fac_1')
    assert r.resource_type == ResourceType.CLEANING_RACK
    assert r.facility_id == 'fac_1'
    assert r.id == 'spot_1'
    assert r.display_label == 'CL-3'


def test_spot_to_resource_blast_booth():
    s = _spot(9, 'BB-1')
    r = spot_to_resource(s, 'fac_1')
    from solver.core.models import ResourceType
    assert r.resource_type == ResourceType.BLAST_BOOTH
    assert 'blast_paint' in r.capabilities
    assert r.display_label == 'BB-1'


def test_spots_to_resources_skips_inactive():
    spots = [_spot(1, 'Bay-A-1', is_active=True),
             _spot(2, 'Bay-A-2', is_active=False)]
    resources = spots_to_resources(spots, 'fac_1')
    assert len(resources) == 1
    assert resources[0].id == 'spot_1'


# ── work_order_to_tasks ───────────────────────────────────────────────────────

def test_closed_wo_produces_no_tasks():
    wo  = _wo(is_closed=True)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    assert tasks == []


def test_to_arrive_wo_produces_no_tasks():
    wo  = _wo(status='To Arrive', is_closed=False)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    assert tasks == []


def test_tank_car_with_cleaning_produces_two_tasks():
    wo  = _wo(cleaning_required=True, cleaning_completed=None)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    stages = {t.stage for t in tasks}
    assert TaskStage.CLEANING in stages
    assert TaskStage.MAIN_REPAIR in stages


def test_cleaning_already_done_skips_cleaning_task():
    wo  = _wo(cleaning_required=True, cleaning_completed=TODAY - timedelta(days=2))
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    stages = {t.stage for t in tasks}
    assert TaskStage.CLEANING not in stages
    assert TaskStage.MAIN_REPAIR in stages


def test_hopper_skips_cleaning():
    wo  = _wo(cleaning_required=True, car_type='Hopper')
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    stages = {t.stage for t in tasks}
    assert TaskStage.CLEANING not in stages


def test_gondola_skips_cleaning():
    wo  = _wo(cleaning_required=True, car_type='Gondola')
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    stages = {t.stage for t in tasks}
    assert TaskStage.CLEANING not in stages


def test_repair_task_depends_on_cleaning_task():
    wo  = _wo(cleaning_required=True, cleaning_completed=None)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    clean_task  = next(t for t in tasks if t.stage == TaskStage.CLEANING)
    repair_task = next(t for t in tasks if t.stage == TaskStage.MAIN_REPAIR)
    assert clean_task.id in repair_task.dependencies


def test_blast_paint_task_created():
    wo  = _wo(blast_paint_required=True, bp_blast_hrs=8.0, bp_paint_booth_hrs=4.0)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    stages = {t.stage for t in tasks}
    assert TaskStage.BLAST_PAINT in stages


def test_blast_paint_depends_on_main_repair():
    wo  = _wo(blast_paint_required=True, bp_blast_hrs=8.0)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    bp_task = next(t for t in tasks if t.stage == TaskStage.BLAST_PAINT)
    assert any('MAIN_REPAIR' in d for d in bp_task.dependencies)


def test_days_in_system_computed():
    arr = TODAY - timedelta(days=25)
    wo  = _wo(date_arrived=arr)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    main = next(t for t in tasks if t.stage == TaskStage.MAIN_REPAIR)
    assert main.days_in_system == 25


def test_revenue_attributed_to_main_repair():
    wo  = _wo(estimated_revenue=12000.0, cleaning_required=True)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    clean  = next(t for t in tasks if t.stage == TaskStage.CLEANING)
    repair = next(t for t in tasks if t.stage == TaskStage.MAIN_REPAIR)
    assert clean.estimated_revenue == 0.0
    assert repair.estimated_revenue == 12000.0


def test_repair_resource_type_is_shop_spot():
    wo  = _wo()
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    repair = next(t for t in tasks if t.stage == TaskStage.MAIN_REPAIR)
    assert repair.resource_type == ResourceType.SHOP_SPOT


def test_cleaning_resource_type_is_cleaning_rack():
    wo  = _wo(cleaning_required=True)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    clean = next(t for t in tasks if t.stage == TaskStage.CLEANING)
    assert clean.resource_type == ResourceType.CLEANING_RACK


# ── work_order_to_constraints ─────────────────────────────────────────────────

def test_available_parts_no_material_constraint():
    wo  = _wo(parts_status='Available')
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    csts  = work_order_to_constraints(wo, tasks, TODAY)
    material_csts = [c for c in csts if c.constraint_type == ConstraintType.MATERIAL_ETA]
    assert material_csts == []


def test_ordered_parts_adds_material_constraint():
    wo  = _wo(parts_status='Ordered')
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    csts  = work_order_to_constraints(wo, tasks, TODAY)
    material_csts = [c for c in csts if c.constraint_type == ConstraintType.MATERIAL_ETA]
    assert len(material_csts) == 1
    # Default lag for 'Ordered' is 14 days
    assert material_csts[0].parameters['eta'] == TODAY + timedelta(days=14)


def test_explicit_parts_eta_used_when_set():
    eta = TODAY + timedelta(days=30)
    wo  = _wo(parts_status='Ordered', parts_eta=eta)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    csts  = work_order_to_constraints(wo, tasks, TODAY)
    material_csts = [c for c in csts if c.constraint_type == ConstraintType.MATERIAL_ETA]
    assert material_csts[0].parameters['eta'] == eta


def test_future_approval_adds_constraint():
    appr = TODAY + timedelta(days=10)
    wo   = _wo(estimate_approved=appr)
    car  = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    csts  = work_order_to_constraints(wo, tasks, TODAY)
    appr_csts = [c for c in csts if c.constraint_type == ConstraintType.APPROVAL_REQUIRED]
    assert len(appr_csts) == 1


def test_past_approval_no_constraint():
    appr = TODAY - timedelta(days=5)   # already approved
    wo   = _wo(estimate_approved=appr)
    car  = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    csts  = work_order_to_constraints(wo, tasks, TODAY)
    appr_csts = [c for c in csts if c.constraint_type == ConstraintType.APPROVAL_REQUIRED]
    assert appr_csts == []


# ── display_label ─────────────────────────────────────────────────────────────

def test_task_display_label_is_car_mark_number():
    wo  = _wo()
    car = _car(car_mark='KVLX', car_number='183924')
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    for t in tasks:
        assert t.display_label == 'KVLX 183924'


def test_resource_display_label_is_spot_name():
    s = _spot(4, 'Bay-A-1')
    r = spot_to_resource(s, 'fac_1')
    assert r.display_label == 'Bay-A-1'


# ── Blast paint + MAIN_REPAIR_2 ───────────────────────────────────────────────

def test_blast_paint_task_requires_blast_booth_resource():
    wo  = _wo(blast_paint_required=True, bp_blast_hrs=8.0, bp_paint_booth_hrs=4.0)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    bp = next(t for t in tasks if t.stage == TaskStage.BLAST_PAINT)
    assert bp.resource_type == ResourceType.BLAST_BOOTH
    assert 'blast_paint' in bp.required_capabilities


def test_blast_paint_zero_hours_no_task():
    """If all bp fields are zero the stage is not generated."""
    wo  = _wo(blast_paint_required=True,
              bp_blast_hrs=0, bp_interior_coating_hrs=0,
              bp_lining_touchup_hrs=0, bp_buff_lining_hrs=0,
              bp_paint_booth_hrs=0)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    stages = {t.stage for t in tasks}
    assert TaskStage.BLAST_PAINT not in stages
    assert TaskStage.MAIN_REPAIR_2 not in stages


def test_main_repair_2_created_after_blast_paint():
    wo  = _wo(blast_paint_required=True, bp_blast_hrs=8.0, bp_paint_booth_hrs=4.0)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    stages = {t.stage for t in tasks}
    assert TaskStage.MAIN_REPAIR_2 in stages


def test_main_repair_2_depends_on_blast_paint():
    wo  = _wo(blast_paint_required=True, bp_blast_hrs=8.0)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    mr2  = next(t for t in tasks if t.stage == TaskStage.MAIN_REPAIR_2)
    bp   = next(t for t in tasks if t.stage == TaskStage.BLAST_PAINT)
    assert bp.id in mr2.dependencies


def test_main_repair_2_uses_shop_spot():
    wo  = _wo(blast_paint_required=True, bp_blast_hrs=8.0)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    mr2  = next(t for t in tasks if t.stage == TaskStage.MAIN_REPAIR_2)
    assert mr2.resource_type == ResourceType.SHOP_SPOT


def test_main_repair_2_is_optional():
    wo  = _wo(blast_paint_required=True, bp_blast_hrs=8.0)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    mr2  = next(t for t in tasks if t.stage == TaskStage.MAIN_REPAIR_2)
    assert mr2.is_optional is True


def test_blast_paint_not_required_no_mr2():
    wo  = _wo(blast_paint_required=False)
    car = _car()
    tasks = work_order_to_tasks(wo, car, 'fac_1', TODAY)
    stages = {t.stage for t in tasks}
    assert TaskStage.BLAST_PAINT not in stages
    assert TaskStage.MAIN_REPAIR_2 not in stages


# ── Duration formula (Bug 5) ──────────────────────────────────────────────────

def test_duration_halves_when_hours_per_day_doubles():
    """
    duration_days = ceil(hours / hours_per_day).
    40h / 8h = 5d. 40h / 4h = 10d. Factor of 2.
    """
    from solver.core.rules_engine import RulesEngine
    from solver.core.models import Objective, ObjectiveTerm, Resource, ResourceType, Task

    engine = RulesEngine()
    task = Task(
        id='t1', car_id='car_1',
        stage=TaskStage.MAIN_REPAIR,
        resource_type=ResourceType.SHOP_SPOT,
        required_capabilities=frozenset({'general'}),
        duration_hours=40.0,
        facility_id='fac_1',
    )
    resource = Resource('r1', ResourceType.SHOP_SPOT, frozenset({'general'}), 'fac_1')
    objectives = [Objective(ObjectiveTerm.MINIMIZE_CAR_DAYS)]

    from datetime import date
    solve_date = date(2026, 8, 12)

    sched8 = engine.solve([task], [resource], [], objectives,
                          solve_date=solve_date, horizon_days=30, hours_per_day=8.0)
    sched4 = engine.solve([task], [resource], [], objectives,
                          solve_date=solve_date, horizon_days=30, hours_per_day=4.0)

    dur8 = (sched8.assignments[0].end_date - sched8.assignments[0].start_date).days
    dur4 = (sched4.assignments[0].end_date - sched4.assignments[0].start_date).days
    assert dur8 == 5,  f'Expected 5 days at 8h/day, got {dur8}'
    assert dur4 == 10, f'Expected 10 days at 4h/day, got {dur4}'

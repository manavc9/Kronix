"""
solver/adapters/kronix_adapter.py
----------------------------------
The ONLY file in the solver package that knows about Kronix/Kronix's
domain model (Cars, WorkOrders, Spots, etc.).

Responsibilities:
  - Query the Kronix database (requires an active Flask app context)
  - Translate WorkOrders → Tasks
  - Translate Spots → Resources
  - Derive Constraints from work-order state (material ETAs, approvals)
  - Return lists ready for any Engine.solve() call

Design: functions accept already-loaded ORM objects so the translation
logic can be unit-tested without a database.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from solver.core.models import (
    Assignment, Constraint, ConstraintType, Resource, ResourceType,
    Schedule, Task, TaskStage,
)

# ── Default assumptions ───────────────────────────────────────────────────────

# Fallback material lead times when parts_eta is not set
_PARTS_STATUS_LAG: Dict[str, int] = {
    'Available':            0,
    'Partially Available': 7,
    'Ordered':             14,
    'Waiting ETA':         21,
    'Unknown':             28,
}

# Fraction of total estimated_hours attributed to the CLEANING stage
_CLEANING_HOURS_FRACTION = 0.15
_MIN_CLEANING_HOURS      = 8.0
_MAX_CLEANING_HOURS      = 24.0

# Car types that do NOT require cleaning regardless of cleaning_required flag
_NO_CLEAN_CAR_TYPES = frozenset({'Hopper', 'Gondola', 'Coal Car', 'Flat Car'})

# Spot-name prefix → (ResourceType, set of capability tags)
_SPOT_PREFIX_MAP: List[Tuple[str, ResourceType, FrozenSet[str]]] = [
    ('CL-',    ResourceType.CLEANING_RACK, frozenset({'general'})),
    ('BB-',    ResourceType.BLAST_BOOTH,   frozenset({'general', 'blast_paint'})),
    ('Bay-A-', ResourceType.SHOP_SPOT,    frozenset({'general'})),
    ('Bay-B-', ResourceType.SHOP_SPOT,    frozenset({'general'})),
    ('Bay-C-', ResourceType.SHOP_SPOT,    frozenset({'general'})),
    ('Bay-D-', ResourceType.SHOP_SPOT,    frozenset({'general'})),
    ('Bay-E-', ResourceType.SHOP_SPOT,    frozenset({'general', 'indoor'})),
    ('Bay-F-', ResourceType.SHOP_SPOT,    frozenset({'general', 'outdoor'})),
    ('SP-',    ResourceType.SHOP_SPOT,    frozenset({'general', 'surface_prep'})),
    ('RW-',    ResourceType.REPAIR_TRACK, frozenset({'general'})),
]


# ── Resource translation ──────────────────────────────────────────────────────

def spot_to_resource(spot: Any, facility_id: str) -> Resource:
    """
    Convert a Kronix Spot ORM object to a solver Resource.

    ``spot`` is expected to have: id (int), name (str), is_active (bool).
    """
    rtype, caps = _classify_spot(spot.name)
    return Resource(
        id=f'spot_{spot.id}',
        resource_type=rtype,
        capabilities=caps,
        facility_id=facility_id,
        switching_cost_per_move=0.0,   # Phase 1: not modelling switching cost
        display_label=spot.name,
    )


def spots_to_resources(spots: List[Any], facility_id: str) -> List[Resource]:
    """Convert a list of active Spots for one facility."""
    return [
        spot_to_resource(s, facility_id)
        for s in spots
        if getattr(s, 'is_active', True)
    ]


# ── Task translation ──────────────────────────────────────────────────────────

def work_order_to_tasks(
    work_order: Any,
    car: Any,
    facility_id: str,
    today: Optional[date] = None,
    hours_per_day: float = 8.0,
) -> List[Task]:
    """
    Derive the set of Tasks that still need to be scheduled for a WorkOrder.

    A work order may produce 1–3 tasks depending on its current state:
      CLEANING   — if cleaning_required and not yet cleaning_completed
      MAIN_REPAIR— always (unless already repair_completed_date is set)
      BLAST_PAINT— if blast_paint_required and not yet performed

    ``work_order`` fields used:
      id, status, is_closed, cleaning_required, cleaning_completed,
      repair_start_date, repair_completed_date, blast_paint_required,
      estimated_hours, estimated_revenue, priority, car_type,
      parts_status, parts_eta, estimate_approved, projected_outbound,
      date_arrived, bp_blast_hrs, bp_interior_coating_hrs,
      bp_lining_touchup_hrs, bp_buff_lining_hrs, bp_paint_booth_hrs.

    ``car`` fields used: id, customer_id, car_type (fallback), car_mark, car_number.
    Commitment fields (pod_committed, committed_pod_date) are on work_order, not car.
    """
    today = today or date.today()

    # Skip closed work orders
    if getattr(work_order, 'is_closed', False):
        return []

    # Skip cars not yet on site
    if getattr(work_order, 'status', '') == 'To Arrive':
        return []

    car_id    = f'car_{car.id}'
    wo_id     = work_order.id
    car_label = f'{getattr(car, "car_mark", "?")} {getattr(car, "car_number", "?")}'
    customer_id = str(getattr(car, 'customer_id', '') or '')

    # Days in system
    arrival = getattr(work_order, 'date_arrived', None)
    days_in = (today - arrival).days if arrival else 0

    # Revenue & hours
    est_rev  = float(getattr(work_order, 'estimated_revenue', 0) or 0)
    est_hrs  = float(getattr(work_order, 'estimated_hours', 0) or 0)
    priority = int(getattr(work_order, 'priority', 3) or 3)
    proj_out = getattr(work_order, 'projected_outbound', None)

    # Approval gate
    approved_on = getattr(work_order, 'estimate_approved', None)

    # Car type
    car_type = (
        getattr(work_order, 'car_type', None)
        or getattr(car, 'car_type', None)
        or 'Tank Car'
    )

    tasks: List[Task] = []
    cleaning_task_id: Optional[str] = None

    # ── CLEANING task ─────────────────────────────────────────────────────────
    cleaning_req   = bool(getattr(work_order, 'cleaning_required', False))
    cleaning_done  = getattr(work_order, 'cleaning_completed', None) is not None
    is_no_clean    = car_type in _NO_CLEAN_CAR_TYPES

    if cleaning_req and not cleaning_done and not is_no_clean:
        cleaning_task_id = f'wo_{wo_id}_CLEANING'
        clean_hrs = _cleaning_hours(est_hrs)

        # Cleaning can start as soon as car arrives and approval is received
        clean_earliest = _compute_earliest_start(
            work_order, today,
            material_gates=False,   # cleaning often precedes approval
            approval_gate=False,    # cleaning can start before customer approves
        )

        tasks.append(Task(
            id=cleaning_task_id,
            car_id=car_id,
            stage=TaskStage.CLEANING,
            resource_type=ResourceType.CLEANING_RACK,
            required_capabilities=frozenset({'general'}),
            duration_hours=clean_hrs,
            dependencies=[],
            earliest_start=clean_earliest,
            facility_id=facility_id,
            estimated_revenue=0.0,   # revenue attributed to MAIN_REPAIR
            priority=priority,
            customer_id=customer_id,
            days_in_system=days_in,
            arrival_date=arrival,
            projected_outbound=proj_out,
            display_label=car_label,
        ))

    # ── MAIN_REPAIR task ──────────────────────────────────────────────────────
    repair_done = getattr(work_order, 'repair_completed_date', None) is not None
    repair_started = getattr(work_order, 'repair_start_date', None) is not None

    if not repair_done:
        repair_task_id = f'wo_{wo_id}_MAIN_REPAIR'
        repair_hrs = _repair_hours(est_hrs, cleaning_req and not is_no_clean)

        # Adjust hours already done if repair has started
        if repair_started:
            actual = float(getattr(work_order, 'actual_hours', 0) or 0)
            repair_hrs = max(1.0, repair_hrs - actual)

        # Earliest start for repair: approval required
        repair_earliest = _compute_earliest_start(
            work_order, today,
            material_gates=True,
            approval_gate=True,
        )

        # Dependencies: cleaning must finish before repair starts
        deps: List[str] = []
        if cleaning_task_id:
            deps.append(cleaning_task_id)
        elif cleaning_req and not cleaning_done and not is_no_clean:
            # Cleaning was required but is listed as done — no dep needed
            pass

        tasks.append(Task(
            id=repair_task_id,
            car_id=car_id,
            stage=TaskStage.MAIN_REPAIR,
            resource_type=ResourceType.SHOP_SPOT,
            required_capabilities=_car_capabilities(car_type),
            duration_hours=repair_hrs,
            dependencies=deps,
            earliest_start=repair_earliest,
            facility_id=facility_id,
            estimated_revenue=est_rev,
            priority=priority,
            customer_id=customer_id,
            days_in_system=days_in,
            arrival_date=arrival,
            projected_outbound=proj_out,
            display_label=car_label,
        ))

    # ── BLAST_PAINT + MAIN_REPAIR_2 tasks ─────────────────────────────────────
    # Both are only generated when repair isn't done AND bp hours exist.
    bp_required = bool(getattr(work_order, 'blast_paint_required', False))
    if bp_required and not repair_done:
        bp_hrs = _blast_paint_hours(work_order)
        if bp_hrs > 0:
            bp_task_id = f'wo_{wo_id}_BLAST_PAINT'
            tasks.append(Task(
                id=bp_task_id,
                car_id=car_id,
                stage=TaskStage.BLAST_PAINT,
                resource_type=ResourceType.BLAST_BOOTH,
                required_capabilities=frozenset({'general', 'blast_paint'}),
                duration_hours=bp_hrs,
                dependencies=[f'wo_{wo_id}_MAIN_REPAIR'],
                earliest_start=repair_earliest,
                facility_id=facility_id,
                estimated_revenue=0.0,
                priority=priority,
                customer_id=customer_id,
                days_in_system=days_in,
                arrival_date=arrival,
                projected_outbound=proj_out,
                display_label=car_label,
            ))

            # MAIN_REPAIR_2: post-paint reassembly / touch-ups.
            # Hours derived from main repair (15 %, min 4 h) — no dedicated WO field.
            mr2_hrs = max(4.0, repair_hrs * 0.15)
            tasks.append(Task(
                id=f'wo_{wo_id}_MAIN_REPAIR_2',
                car_id=car_id,
                stage=TaskStage.MAIN_REPAIR_2,
                resource_type=ResourceType.SHOP_SPOT,
                required_capabilities=_car_capabilities(car_type),
                duration_hours=mr2_hrs,
                dependencies=[bp_task_id],
                is_optional=True,
                earliest_start=repair_earliest,
                facility_id=facility_id,
                estimated_revenue=0.0,
                priority=priority,
                customer_id=customer_id,
                days_in_system=days_in,
                arrival_date=arrival,
                projected_outbound=proj_out,
                display_label=car_label,
            ))

    return tasks


def work_orders_to_tasks(
    work_orders_and_cars: List[Tuple[Any, Any]],
    facility_id: str,
    today: Optional[date] = None,
) -> List[Task]:
    """Batch-convert a list of (work_order, car) tuples."""
    today = today or date.today()
    result: List[Task] = []
    for wo, car in work_orders_and_cars:
        result.extend(work_order_to_tasks(wo, car, facility_id, today))
    return result


# ── Constraint extraction ─────────────────────────────────────────────────────

def work_order_to_constraints(
    work_order: Any,
    tasks: List[Task],
    today: Optional[date] = None,
) -> List[Constraint]:
    """
    Derive hard constraints for a work order's tasks.

    Currently extracts:
      - MATERIAL_ETA: for the MAIN_REPAIR task if parts not yet available
      - APPROVAL_REQUIRED: if estimate_approved is set and not yet reached
    """
    today = today or date.today()
    constraints: List[Constraint] = []

    wo_id = work_order.id
    repair_task_id = f'wo_{wo_id}_MAIN_REPAIR'
    repair_task = next((t for t in tasks if t.id == repair_task_id), None)
    if repair_task is None:
        return constraints

    # Material ETA constraint
    parts_eta = getattr(work_order, 'parts_eta', None)
    parts_status = getattr(work_order, 'parts_status', 'Unknown') or 'Unknown'

    if parts_status != 'Available':
        if parts_eta and parts_eta > today:
            eta = parts_eta
        else:
            lag = _PARTS_STATUS_LAG.get(parts_status, 28)
            if lag > 0:
                eta = today + timedelta(days=lag)
            else:
                eta = None
        if eta:
            constraints.append(Constraint.material_eta(repair_task_id, eta))

    # Approval constraint — only meaningful if not yet approved
    approved_on = getattr(work_order, 'estimate_approved', None)
    if approved_on and approved_on > today:
        constraints.append(Constraint.approval_required(repair_task_id, approved_on))

    # Committed POD deadline — car must finish no later than this date
    if getattr(work_order, 'pod_committed', False):
        committed_pod = getattr(work_order, 'committed_pod_date', None)
        if committed_pod:
            constraints.append(Constraint.committed_pod(repair_task_id, committed_pod))

    return constraints


# ── DB loading (requires Flask app context) ───────────────────────────────────

def load_for_facility(
    location_id: int,
    hours_per_day: float = 8.0,
) -> Tuple[List[Task], List[Resource], List[Constraint]]:
    """
    Load all active work orders and spots for a facility and build the
    solver inputs.  Must be called inside an active Flask app context.

    Returns (tasks, resources, constraints).
    """
    from app.models import WorkOrder, Car, Spot, Location  # noqa: import inside fn

    location = Location.query.get(location_id)
    if not location:
        raise ValueError(f'Location {location_id} not found')
    facility_id = str(location_id)

    # Active spots
    spots = Spot.query.filter_by(location_id=location_id, is_active=True).all()
    resources = spots_to_resources(spots, facility_id)

    # Active work orders
    active_wos = (
        WorkOrder.query
        .filter_by(location_id=location_id, is_closed=False)
        .join(Car)
        .all()
    )

    today = date.today()
    all_tasks: List[Task] = []
    all_constraints: List[Constraint] = []

    for wo in active_wos:
        car = wo.car
        tasks = work_order_to_tasks(wo, car, facility_id, today,
                                    hours_per_day=hours_per_day)
        all_tasks.extend(tasks)
        all_constraints.extend(work_order_to_constraints(wo, tasks, today))

    return all_tasks, resources, all_constraints


# ── Reverse mapping ───────────────────────────────────────────────────────────

def assignment_to_human(
    assignment: Assignment,
    task_map: Dict[str, Task],
    resource_map: Dict[str, Resource],
) -> Dict[str, str]:
    """
    Convert an Assignment into a human-readable dict for display.
    """
    task     = task_map.get(assignment.task_id, None)
    resource = resource_map.get(assignment.resource_id, None)

    return {
        'task_id':     assignment.task_id,
        'car_id':      task.car_id if task else '',
        'stage':       task.stage.name if task else '',
        'resource_id': assignment.resource_id,
        'resource':    resource.id if resource else '',
        'start_date':  assignment.start_date.isoformat(),
        'end_date':    assignment.end_date.isoformat(),
        'duration_days': str(assignment.duration_days),
        'binding_reason': assignment.metadata.get('binding_reason', ''),
        'binding_detail': assignment.metadata.get('binding_detail', ''),
    }


# ── Private helpers ───────────────────────────────────────────────────────────

def _classify_spot(name: str) -> Tuple[ResourceType, FrozenSet[str]]:
    for prefix, rtype, caps in _SPOT_PREFIX_MAP:
        if name.startswith(prefix):
            return rtype, caps
    # Unknown prefix → treat as a generic shop spot
    return ResourceType.SHOP_SPOT, frozenset({'general'})


def _car_capabilities(car_type: str) -> FrozenSet[str]:
    """Return required capabilities based on car type."""
    caps = {'general'}
    # Future: oversize, fall_arrest flags would be added here
    return frozenset(caps)


def _cleaning_hours(total_hours: float) -> float:
    hours = max(_MIN_CLEANING_HOURS, total_hours * _CLEANING_HOURS_FRACTION)
    return min(hours, _MAX_CLEANING_HOURS)


def _repair_hours(total_hours: float, cleaning_required: bool) -> float:
    if cleaning_required:
        clean = _cleaning_hours(total_hours)
        return max(1.0, total_hours - clean)
    return max(1.0, total_hours)


def _blast_paint_hours(work_order: Any) -> float:
    fields = [
        'bp_blast_hrs', 'bp_interior_coating_hrs',
        'bp_lining_touchup_hrs', 'bp_buff_lining_hrs', 'bp_paint_booth_hrs',
    ]
    return sum(float(getattr(work_order, f, 0) or 0) for f in fields)


def _compute_earliest_start(
    work_order: Any,
    today: date,
    material_gates: bool = True,
    approval_gate: bool = True,
) -> Optional[date]:
    """
    Compute the earliest permitted start date for a task from work order state.
    Returns None if no gate applies (task can start as soon as a resource is free).
    """
    gates: List[date] = []

    if approval_gate:
        approved_on = getattr(work_order, 'estimate_approved', None)
        if approved_on and approved_on > today:
            gates.append(approved_on)

    if material_gates:
        parts_status = getattr(work_order, 'parts_status', 'Unknown') or 'Unknown'
        parts_eta    = getattr(work_order, 'parts_eta', None)
        if parts_status != 'Available':
            if parts_eta and parts_eta > today:
                gates.append(parts_eta)
            else:
                lag = _PARTS_STATUS_LAG.get(parts_status, 28)
                if lag > 0:
                    gates.append(today + timedelta(days=lag))

    return max(gates) if gates else None

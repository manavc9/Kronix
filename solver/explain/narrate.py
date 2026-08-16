"""
solver/explain/narrate.py
-------------------------
Plain-language explanation of scheduling decisions and changes.

All explanations are derived deterministically from solver output.
No LLM, no heuristic text generation — only data lookups.

Two entry points:
  narrate_schedule(schedule, tasks, resources, constraints)
    → list of human-readable strings for every assignment

  narrate_changes(changes, tasks, resources, schedule)
    → list of human-readable strings for every ScheduleChange

Explanation format (per spec):
  "Car KVLX 183924 moved back 3 days — Bay-A-2 occupied by CREX 318274 until Mar 15."
  "Car PRAX 364817 cannot start before Apr 2 — material ETA Apr 1, approval Mar 28."
"""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from solver.core.models import (
    Assignment, Constraint, ConstraintType,
    Resource, Schedule, Task, TaskStage,
)
from solver.explain.diff import ScheduleChange


# ── Public API ────────────────────────────────────────────────────────────────

def narrate_assignment(
    assignment: Assignment,
    tasks: List[Task],
    resources: List[Resource],
    constraints: List[Constraint],
) -> str:
    """
    Produce one sentence explaining why a task was assigned when/where it was.

    Example outputs:
      "MAIN_REPAIR for car_42 starts Mar 15 on spot_7 — resource available."
      "MAIN_REPAIR for car_42 starts Apr 2 on spot_7 — material ETA Apr 1."
    """
    task_map     = {t.id: t for t in tasks}
    resource_map = {r.id: r for r in resources}
    cst_map      = _constraint_index(constraints)

    task     = task_map.get(assignment.task_id)
    resource = resource_map.get(assignment.resource_id)

    if task is None:
        return f'[unknown task {assignment.task_id}]'

    car_label  = _car_label(task)
    stage_name = _stage_label(task.stage)
    res_label  = (resource.display_label or resource.id) if resource else assignment.resource_id
    start_str  = _fmt_date(assignment.start_date)

    reason  = assignment.metadata.get('binding_reason', 'resource_available')
    detail  = assignment.metadata.get('binding_detail', '')

    explanation = _reason_sentence(reason, detail, cst_map.get(assignment.task_id, []))

    return (
        f'{stage_name} for {car_label} scheduled {start_str} '
        f'on {res_label} — {explanation}.'
    )


def narrate_schedule(
    schedule: Schedule,
    tasks: List[Task],
    resources: List[Resource],
    constraints: List[Constraint],
    stages: Optional[List[TaskStage]] = None,
) -> List[str]:
    """
    Narrate every assignment in a schedule.

    Pass ``stages`` to filter output to specific stages (e.g. MAIN_REPAIR only).
    """
    task_map = {t.id: t for t in tasks}
    if stages:
        stage_set = set(stages)
        relevant = {
            a.task_id
            for a in schedule.assignments
            if task_map.get(a.task_id) and task_map[a.task_id].stage in stage_set
        }
    else:
        relevant = None

    return [
        narrate_assignment(a, tasks, resources, constraints)
        for a in sorted(schedule.assignments, key=lambda x: x.start_date)
        if relevant is None or a.task_id in relevant
    ]


def narrate_changes(
    changes: List[ScheduleChange],
    tasks: List[Task],
    resources: List[Resource],
    new_schedule: Schedule,
) -> List[str]:
    """
    Produce one sentence for each meaningful schedule change.

    Example outputs:
      "Car KVLX 183924 moved back 3 days (Mar 12 → Mar 15) — spot_3 busy until Mar 15."
      "Car PRAX 364817 pulled forward 5 days (Apr 7 → Apr 2) — material cleared Mar 31."
      "Car DRTX 529103 newly scheduled — starts May 4 on spot_5."
      "Car MRAX 603947 dropped from schedule — no resource available in horizon."
    """
    task_map     = {t.id: t for t in tasks}
    resource_map = {r.id: r for r in resources}
    asgn_map     = {a.task_id: a for a in new_schedule.assignments}

    lines: List[str] = []
    for ch in changes:
        task = task_map.get(ch.task_id)
        car_label = _car_label(task) if task else ch.car_id
        lines.append(
            _narrate_single_change(ch, car_label, resource_map, asgn_map)
        )
    return lines


def narrate_unscheduled(
    schedule: Schedule,
    tasks: List[Task],
    constraints: List[Constraint],
) -> List[str]:
    """
    Explain why each unscheduled task could not be placed.
    """
    task_map = {t.id: t for t in tasks}
    cst_map  = _constraint_index(constraints)
    lines: List[str] = []

    for task_id in schedule.unscheduled_task_ids:
        task = task_map.get(task_id)
        if task is None or task.stage != TaskStage.MAIN_REPAIR:
            continue
        car_label = _car_label(task)
        csts = cst_map.get(task_id, [])
        reason = _unscheduled_reason(task, csts)
        lines.append(f'{car_label} not scheduled — {reason}.')

    return lines


# ── Internal helpers ──────────────────────────────────────────────────────────

def _narrate_single_change(
    ch: ScheduleChange,
    car_label: str,
    resource_map: Dict[str, Resource],
    asgn_map: Dict[str, Assignment],
) -> str:
    if ch.is_newly_scheduled:
        start_str = _fmt_date(ch.new_start) if ch.new_start else '?'
        res       = resource_map.get(ch.new_resource_id or '', None)
        res_label = res.id if res else (ch.new_resource_id or '?')
        return f'{car_label} newly scheduled — starts {start_str} on {res_label}.'

    if ch.is_newly_unscheduled:
        return (
            f'{car_label} dropped from schedule — '
            f'no resource available within horizon.'
        )

    delta = ch.delta_days
    if delta is None:
        return f'{car_label} schedule changed (details unavailable).'

    direction = 'moved back' if delta > 0 else 'pulled forward'
    abs_delta = abs(delta)
    old_str   = _fmt_date(ch.old_start) if ch.old_start else '?'
    new_str   = _fmt_date(ch.new_start) if ch.new_start else '?'

    # Reason: look at the new assignment's metadata
    new_asgn = asgn_map.get(ch.task_id)
    if new_asgn:
        reason_code   = new_asgn.metadata.get('binding_reason', '')
        reason_detail = new_asgn.metadata.get('binding_detail', '')
        reason_clause = _reason_sentence(reason_code, reason_detail, [])
    else:
        reason_clause = 'reason unknown'

    if ch.resource_changed:
        old_res = ch.old_resource_id or '?'
        new_res = ch.new_resource_id or '?'
        return (
            f'{car_label} {direction} {abs_delta}d ({old_str} → {new_str}), '
            f'moved from {old_res} to {new_res} — {reason_clause}.'
        )

    return (
        f'{car_label} {direction} {abs_delta}d ({old_str} → {new_str}) '
        f'— {reason_clause}.'
    )


def _reason_sentence(
    reason: str,
    detail: str,
    constraints: List[Constraint],
) -> str:
    if reason == 'material_eta':
        # detail already contains the full phrase "material ETA <date>" from the engine
        return detail if detail else 'waiting on material'
    if reason == 'approval_pending':
        return f'approval {detail}' if detail else 'waiting on customer approval'
    if reason == 'hard_lock':
        return f'pinned — {detail}' if detail else 'user-pinned'
    if reason == 'dependency':
        return f'{detail}' if detail else 'prior stage not yet complete'
    if reason == 'resource_available':
        return 'resource available'
    if reason == 'pinned':
        return 'committed (POD locked)'
    return detail or reason


def _unscheduled_reason(task: Task, constraints: List[Constraint]) -> str:
    reasons: List[str] = []
    for c in constraints:
        if c.constraint_type == ConstraintType.MATERIAL_ETA:
            eta = c.parameters.get('eta')
            if eta:
                reasons.append(f'material ETA {_fmt_date(eta)}')
        elif c.constraint_type == ConstraintType.APPROVAL_REQUIRED:
            appr = c.parameters.get('approved_on')
            if appr:
                reasons.append(f'approval pending until {_fmt_date(appr)}')
    if reasons:
        return '; '.join(reasons)
    if task.estimated_revenue == 0:
        return 'no revenue estimate — work order incomplete'
    return 'no compatible resource available within horizon'


def _constraint_index(constraints: List[Constraint]) -> Dict[str, List[Constraint]]:
    from collections import defaultdict
    idx: Dict[str, List[Constraint]] = defaultdict(list)
    for c in constraints:
        idx[c.task_id].append(c)
    return dict(idx)


def _car_label(task: Optional[Task]) -> str:
    if task is None:
        return 'unknown car'
    if getattr(task, 'display_label', ''):
        return task.display_label
    # Fallback: strip "car_" prefix so "car_42" → "car 42"
    raw = task.car_id
    if raw.startswith('car_'):
        return f'car {raw[4:]}'
    return raw


def _stage_label(stage: TaskStage) -> str:
    return stage.name.replace('_', ' ').title()


def _fmt_date(d: Optional[date]) -> str:
    if d is None:
        return '?'
    if not hasattr(d, 'strftime'):
        return str(d)
    # Cross-platform zero-stripped day (%-d is Linux-only)
    return d.strftime('%b') + ' ' + str(d.day)

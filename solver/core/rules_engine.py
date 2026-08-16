"""
solver/core/rules_engine.py
---------------------------
Phase 1 scheduling engine: priority-queue heuristic.

Implements the Engine interface using an event-driven simulation.
Core decision: given a resource opening on day D, which ready task
(material-cleared, approved, dependencies met) scores highest?

Phase 1 scope:
  - One facility at a time
  - SHOP_SPOT + CLEANING_RACK resources
  - Material and approval gating
  - Single objective: minimize car-days (via aging + POD urgency scoring)
  - No trade-level capacity (hours_per_day treated as a flat input)
  - No multi-objective weighting

Architectural rule: this file MUST NOT import from app/ or any
Kronix-specific module.  All domain knowledge lives in the adapter.
"""

from __future__ import annotations

import heapq
import math
from collections import defaultdict
from datetime import date, timedelta
from typing import Dict, List, Optional, Set, Tuple

from .engine_base import Engine
from .models import (
    Assignment, Constraint, ConstraintType, Objective, ObjectiveTerm,
    Resource, Schedule, Task, TradeCapacity,
)


# ── Constants ─────────────────────────────────────────────────────────────────

_AGING_TARGET_DAYS   = 60    # days before aging penalty kicks in
_NO_MOVE_WINDOW_DAYS = 7     # tasks starting within this many days are locked
_MAX_IDLE_ADVANCE    = 1     # days to skip forward when no task is ready


class RulesEngine(Engine):
    """
    Heuristic rule-based engine.

    Uses a min-heap of (date, resource_id) events.  On each event:
      1. Build the ready pool for that resource.
      2. Score every ready task.
      3. Assign the top scorer; push the resource's next opening.
      4. If ready pool is empty, advance to the next possible opening.
    """

    def name(self) -> str:
        return 'RulesEngine (Phase 1)'

    def supported_objectives(self) -> List[str]:
        return [ObjectiveTerm.MINIMIZE_CAR_DAYS.name]

    # ── Public interface ──────────────────────────────────────────────────────

    def solve(
        self,
        tasks: List[Task],
        resources: List[Resource],
        constraints: List[Constraint],
        objectives: List[Objective],
        trade_capacities: Optional[List[TradeCapacity]] = None,
        previous_schedule: Optional[Schedule] = None,
        solve_date: Optional[date] = None,
        horizon_days: int = 90,
        hours_per_day: float = 8.0,
    ) -> Schedule:
        today        = solve_date or date.today()
        horizon_end  = today + timedelta(days=horizon_days)

        # ── Pre-processing ────────────────────────────────────────────────────
        resource_map: Dict[str, Resource]  = {r.id: r for r in resources}
        task_map:     Dict[str, Task]      = {t.id: t for t in tasks}

        # Constraint index: task_id → list[Constraint]
        constraint_idx: Dict[str, List[Constraint]] = defaultdict(list)
        for c in constraints:
            constraint_idx[c.task_id].append(c)

        # Pin tasks that fall within the no-move window or are explicitly locked
        pinned: Set[str] = set()
        pinned_assignments: List[Assignment] = []
        for task in tasks:
            if task.is_pinned or task.is_hard_locked:
                pinned.add(task.id)
                # Treat pinned tasks as already completing on their earliest_start
                pin_start = task.earliest_start or today
                pin_end   = pin_start + timedelta(
                    days=self._duration_days(task, hours_per_day))
                pinned_assignments.append(Assignment(
                    task_id=task.id,
                    resource_id='__pinned__',
                    start_date=pin_start,
                    end_date=pin_end,
                    metadata={'binding_reason': 'pinned'},
                ))

        # completed: task_id → end_date (for dependency resolution)
        completed: Dict[str, date] = {
            a.task_id: a.end_date for a in pinned_assignments
        }

        # Tasks still to schedule (excluding pinned)
        unscheduled: Set[str] = {t.id for t in tasks if t.id not in pinned}

        # ── Event heap ────────────────────────────────────────────────────────
        # Each entry: (date, tiebreak_int, resource_id)
        # tiebreak ensures determinism when dates are equal.
        heap: List[Tuple[date, int, str]] = []
        _tb = 0
        for r in resources:
            heapq.heappush(heap, (today, _tb, r.id))
            _tb += 1

        assignments: List[Assignment] = list(pinned_assignments)
        # Track which resource is occupied until when
        resource_free_at: Dict[str, date] = {r.id: today for r in resources}

        # ── Simulation ────────────────────────────────────────────────────────
        visited: Set[Tuple[date, str]] = set()   # prevent duplicate events

        while heap:
            event_date, _, resource_id = heapq.heappop(heap)

            if event_date > horizon_end:
                break
            if (event_date, resource_id) in visited:
                continue
            visited.add((event_date, resource_id))

            resource = resource_map[resource_id]

            # ── Build ready pool ──────────────────────────────────────────────
            ready = self._ready_pool(
                resource, event_date,
                unscheduled, task_map, completed, constraint_idx,
                hours_per_day,
            )

            if not ready:
                # Jump forward to the next date when a task might be ready
                nxt = self._next_possible_date(
                    resource, event_date + timedelta(days=_MAX_IDLE_ADVANCE),
                    unscheduled, task_map, completed, constraint_idx,
                    horizon_end, hours_per_day,
                )
                if nxt and nxt <= horizon_end and (nxt, resource_id) not in visited:
                    heapq.heappush(heap, (nxt, _tb, resource_id))
                    _tb += 1
                continue

            # ── Score and pick ────────────────────────────────────────────────
            best = max(
                ready,
                key=lambda t: self._score(t, event_date, constraint_idx),
            )

            # ── Build assignment ──────────────────────────────────────────────
            days    = self._duration_days(best, hours_per_day)
            end_dt  = event_date + timedelta(days=days)

            reason, detail = self._binding_reason(best, event_date, constraint_idx, completed)
            assignments.append(Assignment(
                task_id=best.id,
                resource_id=resource_id,
                start_date=event_date,
                end_date=end_dt,
                metadata={
                    'binding_reason':   reason,
                    'binding_detail':   detail,
                    'ready_pool_size':  len(ready),
                },
            ))

            completed[best.id]            = end_dt
            resource_free_at[resource_id] = end_dt
            unscheduled.discard(best.id)

            # ── Next event for this resource ──────────────────────────────────
            if end_dt <= horizon_end and (end_dt, resource_id) not in visited:
                heapq.heappush(heap, (end_dt, _tb, resource_id))
                _tb += 1

            # ── Wake up resources for tasks newly unblocked by this completion ─
            # Without this, a resource that found no ready tasks on its first
            # check (e.g. a BLAST_BOOTH waiting for MAIN_REPAIR to finish) is
            # never revisited even after the dependency is satisfied.
            for tid in list(unscheduled):
                t = task_map[tid]
                if best.id not in t.dependencies:
                    continue   # not a downstream task of what just completed
                new_earliest = self._compute_earliest(t, completed, constraint_idx)
                if new_earliest is None:
                    continue   # still has other unsatisfied dependencies
                wake = max(new_earliest, end_dt)
                if wake > horizon_end:
                    continue
                for r in resources:
                    if r.can_serve(t) and (wake, r.id) not in visited:
                        heapq.heappush(heap, (wake, _tb, r.id))
                        _tb += 1

        return Schedule(
            assignments=assignments,
            unscheduled_task_ids=sorted(unscheduled),
            solve_date=today,
            horizon_end=horizon_end,
        )

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _ready_pool(
        self,
        resource: Resource,
        on_date: date,
        unscheduled: Set[str],
        task_map: Dict[str, Task],
        completed: Dict[str, date],
        constraint_idx: Dict[str, List[Constraint]],
        hours_per_day: float,
    ) -> List[Task]:
        """Return tasks eligible to start on this resource on this date."""
        ready = []
        for task_id in unscheduled:
            task = task_map[task_id]
            if not resource.can_serve(task):
                continue
            earliest = self._compute_earliest(task, completed, constraint_idx)
            if earliest is None:
                continue   # dependency not yet scheduled
            if earliest > on_date:
                continue   # gate not yet cleared
            if self._misses_committed_pod(task, on_date, constraint_idx, hours_per_day):
                continue   # starting here would breach committed deadline
            ready.append(task)
        return ready

    def _misses_committed_pod(
        self,
        task: Task,
        start_date: date,
        constraint_idx: Dict[str, List[Constraint]],
        hours_per_day: float,
    ) -> bool:
        """True if scheduling task to start on start_date would finish after its committed POD."""
        for c in constraint_idx.get(task.id, []):
            if c.constraint_type == ConstraintType.COMMITTED_POD:
                pod_date = c.parameters.get('pod_date')
                if pod_date:
                    end_date = start_date + timedelta(days=self._duration_days(task, hours_per_day))
                    return end_date > pod_date
        return False

    def _compute_earliest(
        self,
        task: Task,
        completed: Dict[str, date],
        constraint_idx: Dict[str, List[Constraint]],
    ) -> Optional[date]:
        """
        Compute the earliest date this task may start.
        Returns None if any dependency is not yet scheduled.
        """
        earliest = task.earliest_start or date(2000, 1, 1)

        # Dependency gates
        for dep_id in task.dependencies:
            if dep_id not in completed:
                return None          # dependency unscheduled → not ready yet
            earliest = max(earliest, completed[dep_id])

        # Hard constraint gates
        for c in constraint_idx.get(task.id, []):
            gate = c.earliest_allowed_start()
            if gate:
                earliest = max(earliest, gate)

        return earliest

    def _next_possible_date(
        self,
        resource: Resource,
        from_date: date,
        unscheduled: Set[str],
        task_map: Dict[str, Task],
        completed: Dict[str, date],
        constraint_idx: Dict[str, List[Constraint]],
        horizon_end: date,
        hours_per_day: float,
    ) -> Optional[date]:
        """
        Find the earliest date on which at least one unscheduled task
        could become ready for this resource.
        """
        candidates: List[date] = []
        for task_id in unscheduled:
            task = task_map[task_id]
            if not (
                task.resource_type == resource.resource_type
                and task.facility_id == resource.facility_id
                and task.required_capabilities.issubset(resource.capabilities)
            ):
                continue
            earliest = self._compute_earliest(task, completed, constraint_idx)
            if earliest is None:
                continue
            candidate_start = max(earliest, from_date)
            if self._misses_committed_pod(task, candidate_start, constraint_idx, hours_per_day):
                continue   # no future date in this direction will help
            candidates.append(candidate_start)

        return min(candidates) if candidates else None

    @staticmethod
    def _duration_days(task: Task, hours_per_day: float) -> int:
        return max(1, math.ceil(task.duration_hours / hours_per_day))

    def _score(
        self,
        task: Task,
        on_date: date,
        constraint_idx: Dict[str, List[Constraint]],
    ) -> float:
        """
        Phase 1 scoring function.
        Higher score = higher priority = called in first.

        Components:
          1. Aging: grows linearly with days in system, steeper past 60 days
          2. POD urgency: grows as projected_outbound approaches
          3. Priority: work-order priority level (1=highest)
          4. Revenue per hour: secondary tie-breaker
        """
        # 1. Aging component
        days = task.days_in_system
        aging = float(days) + max(0.0, days - _AGING_TARGET_DAYS) * 3.0

        # 2. POD urgency
        pod_urgency = 0.0
        if task.projected_outbound:
            remaining = (task.projected_outbound - on_date).days
            if remaining < 45:
                pod_urgency = (45 - remaining) * 2.5

        # Committed POD adds a stronger urgency on top (5× multiplier, 60-day window)
        for c in constraint_idx.get(task.id, []):
            if c.constraint_type == ConstraintType.COMMITTED_POD:
                pod_date = c.parameters.get('pod_date')
                if pod_date:
                    remaining = (pod_date - on_date).days
                    if remaining < 60:
                        pod_urgency += max(0.0, (60 - remaining) * 5.0)
                break

        # 3. Priority modifier (priority 1 → 30, 2 → 20, 3 → 10)
        priority_component = (4 - task.priority) * 10.0

        # 4. Revenue per hour as secondary tie-breaker (scaled down)
        rev_component = task.revenue_per_hour * 0.5

        return aging + pod_urgency + priority_component + rev_component

    @staticmethod
    def _binding_reason(
        task: Task,
        start_date: date,
        constraint_idx: Dict[str, List[Constraint]],
        completed: Dict[str, date],
    ) -> Tuple[str, str]:
        """
        Identify the constraint or condition that determined start_date.
        Returns (reason_code, human_readable_detail).
        """
        reasons: List[Tuple[date, str, str]] = []

        # Constraint gates
        for c in constraint_idx.get(task.id, []):
            gate = c.earliest_allowed_start()
            if gate and gate == start_date:
                if c.constraint_type == ConstraintType.MATERIAL_ETA:
                    reasons.append((gate, 'material_eta',
                                    f'material ETA {gate.isoformat()}'))
                elif c.constraint_type == ConstraintType.APPROVAL_REQUIRED:
                    reasons.append((gate, 'approval_pending',
                                    f'approval received {gate.isoformat()}'))
                elif c.constraint_type == ConstraintType.HARD_LOCK:
                    reasons.append((gate, 'hard_lock',
                                    f'pinned start {gate.isoformat()}'))

        # Dependency gates
        for dep_id in task.dependencies:
            dep_end = completed.get(dep_id)
            if dep_end and dep_end == start_date:
                reasons.append((dep_end, 'dependency',
                                f'depends on task {dep_id}, ends {dep_end.isoformat()}'))

        if reasons:
            # Return the binding reason (the one whose date matches start_date)
            reasons.sort(key=lambda x: x[0], reverse=True)
            return reasons[0][1], reasons[0][2]

        # No gate bound the start — resource was the bottleneck
        return 'resource_available', f'resource free on {start_date.isoformat()}'

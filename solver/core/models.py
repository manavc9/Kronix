"""
solver/core/models.py
---------------------
Domain-agnostic data model for the scheduling engine.

This module MUST NOT import from app/ or any Kronix-specific code.
All railcar vocabulary lives in solver/adapters/kronix_adapter.py.

Hierarchy:
  Resource  — a physical slot that can hold one Task at a time
  Task      — a unit of work that occupies a Resource for some duration
  Constraint— a hard gate on when a Task may start
  Objective — a weighted term in the scoring function
  Assignment— a Task bound to a Resource with start/end dates
  Schedule  — the full result of a solve
  Scorecard — metrics derived from a Schedule
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum, auto
from typing import Dict, FrozenSet, List, Optional


# ── Enumerations ──────────────────────────────────────────────────────────────

class ResourceType(Enum):
    """Physical categories of resources."""
    SHOP_SPOT     = auto()   # main repair bay
    CLEANING_RACK = auto()   # tank-car cleaning
    BLAST_BOOTH   = auto()   # blast & paint booth
    REPAIR_TRACK  = auto()   # outdoor / rework track (lower value)


class TaskStage(Enum):
    """Ordered stages of a car's repair route."""
    CLEANING      = auto()
    MAIN_REPAIR   = auto()
    BLAST_PAINT   = auto()
    MAIN_REPAIR_2 = auto()   # optional post-paint reassembly


class ConstraintType(Enum):
    """Kinds of hard gates on task start times."""
    MATERIAL_ETA      = auto()  # parts must arrive first
    APPROVAL_REQUIRED = auto()  # customer approval must be on file
    COMMITTED_POD     = auto()  # pinned promised-out-date
    HARD_LOCK         = auto()  # user-pinned start; cannot be moved
    NO_MOVE_WINDOW    = auto()  # within the 7-8 day frozen horizon


class ObjectiveTerm(Enum):
    """Named terms that may appear in the objective function."""
    MINIMIZE_CAR_DAYS          = auto()
    MINIMIZE_SWITCHING_MOVES   = auto()
    MINIMIZE_MISSED_PODS       = auto()
    REVENUE_FLOOR              = auto()
    TRADE_UTILIZATION_BALANCE  = auto()
    CUSTOMER_FAIRNESS          = auto()
    SCHEDULE_STABILITY         = auto()


# ── Value objects ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class DateRange:
    start: date
    end: date

    def contains(self, d: date) -> bool:
        return self.start <= d <= self.end

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError(f'DateRange end {self.end} is before start {self.start}')


# ── Core domain objects ───────────────────────────────────────────────────────

@dataclass(frozen=True)
class Resource:
    """
    A physical slot that can hold one Task at a time.

    Capability matching:
      task.required_capabilities ⊆ resource.capabilities
    """
    id: str
    resource_type: ResourceType
    capabilities: FrozenSet[str]
    facility_id: str
    # Per-move switching cost (e.g. ~$375 at third-party facilities, ~$0 own locos)
    switching_cost_per_move: float = 0.0
    # Human-readable name set by the adapter (e.g. "Bay-A-1"); core never interprets it
    display_label: str = ''

    def can_serve(self, task: 'Task') -> bool:
        """Return True iff this resource satisfies the task's requirements."""
        return (
            self.resource_type == task.resource_type
            and self.facility_id == task.facility_id
            and task.required_capabilities.issubset(self.capabilities)
        )


@dataclass(frozen=True)
class TradeCapacity:
    """
    Crew availability for a specific trade at a facility over a date range.

    Not used in Phase 1 (no trade-level scheduling), but defined here
    so the interface is stable for Phase 2.
    """
    facility_id: str
    trade: str
    date_range: DateRange
    headcount: int
    hours_per_day: float
    overtime_allowed: bool = False

    @property
    def daily_hours(self) -> float:
        return self.headcount * self.hours_per_day


@dataclass
class Task:
    """
    A single stage of work for one car.

    Tasks are decoupled: each has its own start-time decision variable.
    The only inter-task constraint is ordering via 'dependencies'
    (cleaning finishes before repair starts), NOT adjacency.
    """
    id: str                          # unique, e.g. "wo_42_MAIN_REPAIR"
    car_id: str                      # which car this belongs to
    stage: TaskStage
    resource_type: ResourceType
    required_capabilities: FrozenSet[str]
    duration_hours: float            # total hours of work for this stage

    # Task ordering within a car
    dependencies: List[str] = field(default_factory=list)   # task IDs that must end first
    is_optional: bool = False        # e.g. MAIN_REPAIR_2 may not be needed

    # Hard scheduling gates
    earliest_start: Optional[date] = None  # max(material ETA, approval date)

    # Context carried from the work order (used for scoring and reporting)
    facility_id: str = ''
    estimated_revenue: float = 0.0   # whole-car revenue (on the MAIN_REPAIR task)
    priority: int = 3                # 1 = highest urgency
    customer_id: str = ''
    days_in_system: int = 0          # days already elapsed since car arrived
    arrival_date: Optional[date] = None
    projected_outbound: Optional[date] = None

    # Lock flags — respected by all engines
    is_pinned: bool = False          # committed POD; engine cannot reschedule
    is_hard_locked: bool = False     # within no-move window
    # Human-readable car/job label set by the adapter (e.g. "KVLX 183924"); core never interprets it
    display_label: str = ''

    @property
    def revenue_per_hour(self) -> float:
        return self.estimated_revenue / max(1.0, self.duration_hours)

    @property
    def duration_days(self, hours_per_day: float = 8.0) -> int:
        """Ceiling of hours / hours_per_day."""
        return max(1, math.ceil(self.duration_hours / hours_per_day))


@dataclass
class Constraint:
    """A hard gate on when a Task may start."""
    constraint_type: ConstraintType
    task_id: str
    parameters: Dict = field(default_factory=dict)

    # ── Factories ─────────────────────────────────────────────────────────────

    @classmethod
    def material_eta(cls, task_id: str, eta: date) -> 'Constraint':
        return cls(ConstraintType.MATERIAL_ETA, task_id, {'eta': eta})

    @classmethod
    def approval_required(cls, task_id: str, approved_on: date) -> 'Constraint':
        return cls(ConstraintType.APPROVAL_REQUIRED, task_id, {'approved_on': approved_on})

    @classmethod
    def committed_pod(cls, task_id: str, pod_date: date) -> 'Constraint':
        return cls(ConstraintType.COMMITTED_POD, task_id, {'pod_date': pod_date})

    @classmethod
    def hard_lock(cls, task_id: str, pinned_start: date) -> 'Constraint':
        return cls(ConstraintType.HARD_LOCK, task_id, {'pinned_start': pinned_start})

    def earliest_allowed_start(self) -> Optional[date]:
        """Return the earliest date this constraint permits, or None if not date-based."""
        if self.constraint_type == ConstraintType.MATERIAL_ETA:
            return self.parameters.get('eta')
        if self.constraint_type == ConstraintType.APPROVAL_REQUIRED:
            return self.parameters.get('approved_on')
        if self.constraint_type == ConstraintType.HARD_LOCK:
            return self.parameters.get('pinned_start')
        return None


@dataclass
class Objective:
    """A weighted term in the solver's objective function."""
    term: ObjectiveTerm
    weight: float = 1.0


# ── Schedule output ───────────────────────────────────────────────────────────

@dataclass
class Assignment:
    """A Task bound to a Resource over a date range."""
    task_id: str
    resource_id: str
    start_date: date
    end_date: date
    # Reason attribution for the explain layer
    metadata: Dict = field(default_factory=dict)

    @property
    def duration_days(self) -> int:
        return (self.end_date - self.start_date).days


@dataclass
class Schedule:
    """The complete output of one solver run."""
    assignments: List[Assignment] = field(default_factory=list)
    unscheduled_task_ids: List[str] = field(default_factory=list)
    solve_date: Optional[date] = None
    facility_id: str = ''
    horizon_end: Optional[date] = None

    def assignment_for(self, task_id: str) -> Optional[Assignment]:
        for a in self.assignments:
            if a.task_id == task_id:
                return a
        return None

    def assignments_for_car(self, car_id: str, tasks: List[Task]) -> List[Assignment]:
        task_ids = {t.id for t in tasks if t.car_id == car_id}
        return [a for a in self.assignments if a.task_id in task_ids]


@dataclass
class Scorecard:
    """
    Standard metrics computed from any Schedule.
    Identical structure regardless of which engine produced the schedule,
    so scenarios can be compared side by side.
    """
    # Flow
    total_car_days: int = 0
    cars_exceeding_60_days: int = 0
    median_tat_days: float = 0.0
    per_customer_avg_tat: Dict[str, float] = field(default_factory=dict)
    per_customer_worst_tat: Dict[str, int] = field(default_factory=dict)

    # Revenue
    revenue_by_month: Dict[str, float] = field(default_factory=dict)  # "YYYY-MM" -> float
    total_scheduled_revenue: float = 0.0

    # Cost
    switching_moves: int = 0
    switching_cost: float = 0.0

    # Utilization
    trade_utilization: Dict[str, float] = field(default_factory=dict)  # trade -> %

    # Stability
    churn_count: int = 0   # cars whose start date changed vs previous schedule

    # Coverage
    scheduled_count: int = 0
    unscheduled_count: int = 0

    def as_dict(self) -> Dict:
        return {
            'total_car_days':         self.total_car_days,
            'cars_exceeding_60_days': self.cars_exceeding_60_days,
            'median_tat_days':        self.median_tat_days,
            'per_customer_avg_tat':   self.per_customer_avg_tat,
            'per_customer_worst_tat': self.per_customer_worst_tat,
            'revenue_by_month':       self.revenue_by_month,
            'total_scheduled_revenue':self.total_scheduled_revenue,
            'switching_moves':        self.switching_moves,
            'switching_cost':         self.switching_cost,
            'trade_utilization':      self.trade_utilization,
            'churn_count':            self.churn_count,
            'scheduled_count':        self.scheduled_count,
            'unscheduled_count':      self.unscheduled_count,
        }

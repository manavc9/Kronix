"""
solver/core/engine_base.py
--------------------------
Abstract Engine interface that every solver implementation must satisfy.

Both the rule-based engine (Phase 1) and the CP-SAT engine (Phase 2)
implement this interface so callers are engine-agnostic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import Dict, List, Optional

from .models import (
    Assignment, Constraint, Objective, Resource,
    Schedule, Scorecard, Task, TradeCapacity,
)


class Engine(ABC):
    """
    Abstract scheduling engine.

    Implementations receive a fully specified problem and return a Schedule.
    The interface is intentionally narrow: engines know nothing about
    railcars, Kronix, or any other domain.
    """

    @abstractmethod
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
        """
        Solve the scheduling problem and return a Schedule.

        Parameters
        ----------
        tasks
            All tasks to be scheduled.  Each carries its own dependencies,
            resource requirements, and scheduling gates.
        resources
            All available resources.  Capacity = 1 car at a time each.
        constraints
            Hard constraints (material ETAs, approval dates, locks).
        objectives
            Weighted objective terms.  Engines may ignore terms they
            do not implement; Phase 1 implements MINIMIZE_CAR_DAYS only.
        trade_capacities
            Time-varying crew availability.  Not used in Phase 1.
        previous_schedule
            The last accepted schedule; used to compute stability penalty
            and churn count.  May be None on first solve.
        solve_date
            The date from which planning begins.  Defaults to today.
        horizon_days
            Planning horizon in days from solve_date.
        hours_per_day
            Default working hours per day (used when trade_capacities
            is not provided or trade is unspecified).

        Returns
        -------
        Schedule
            Contains: assigned tasks, unscheduled task IDs, and metadata.
        """

    def name(self) -> str:
        """Human-readable engine name for reporting."""
        return self.__class__.__name__

    def supported_objectives(self) -> List[str]:
        """
        Return the list of ObjectiveTerm names this engine implements.
        Callers can use this to warn when an unsupported objective is requested.
        """
        return []

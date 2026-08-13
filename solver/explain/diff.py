"""
solver/explain/diff.py
----------------------
Schedule-vs-schedule comparison.

Produces a list of ScheduleChange objects that describe every task whose
planned start date, end date, or resource changed between two schedules.
The narrate module consumes these to produce plain-language explanations.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional

from solver.core.models import Assignment, Schedule, Task, TaskStage


@dataclass
class ScheduleChange:
    """
    Records how one task's assignment changed between two schedules.
    Either schedule may have the task unscheduled (None start/end).
    """
    task_id: str
    car_id: str
    stage: TaskStage

    old_start:       Optional[date]
    new_start:       Optional[date]
    old_end:         Optional[date]
    new_end:         Optional[date]
    old_resource_id: Optional[str]
    new_resource_id: Optional[str]

    @property
    def delta_days(self) -> Optional[int]:
        """
        Positive = pushed out (later start).
        Negative = pulled in (earlier start).
        None if either schedule has this task unscheduled.
        """
        if self.old_start and self.new_start:
            return (self.new_start - self.old_start).days
        return None

    @property
    def is_newly_scheduled(self) -> bool:
        return self.old_start is None and self.new_start is not None

    @property
    def is_newly_unscheduled(self) -> bool:
        return self.old_start is not None and self.new_start is None

    @property
    def resource_changed(self) -> bool:
        return (
            self.old_resource_id is not None
            and self.new_resource_id is not None
            and self.old_resource_id != self.new_resource_id
        )


def diff_schedules(
    old: Schedule,
    new: Schedule,
    tasks: List[Task],
    threshold_days: int = 1,
) -> List[ScheduleChange]:
    """
    Compare two schedules and return all meaningful changes.

    A change is "meaningful" if:
      - the task was added or removed from the schedule, OR
      - the start date shifted by more than threshold_days, OR
      - the task moved to a different resource.

    Parameters
    ----------
    old
        The previously accepted schedule.
    new
        The new candidate schedule.
    tasks
        All tasks (provides car_id and stage for context).
    threshold_days
        Shifts of ≤ this many days are ignored (reduces noise).
    """
    task_map: Dict[str, Task] = {t.id: t for t in tasks}

    old_map: Dict[str, Assignment] = {a.task_id: a for a in old.assignments}
    new_map: Dict[str, Assignment] = {a.task_id: a for a in new.assignments}

    # Collect all task IDs mentioned in either schedule
    all_ids = set(old_map) | set(new_map)

    changes: List[ScheduleChange] = []
    for task_id in sorted(all_ids):
        task = task_map.get(task_id)
        if task is None:
            continue

        old_a = old_map.get(task_id)
        new_a = new_map.get(task_id)

        # Build the change record
        old_start       = old_a.start_date       if old_a else None
        new_start       = new_a.start_date       if new_a else None
        old_end         = old_a.end_date         if old_a else None
        new_end         = new_a.end_date         if new_a else None
        old_resource_id = old_a.resource_id      if old_a else None
        new_resource_id = new_a.resource_id      if new_a else None

        # Determine whether this constitutes a meaningful change
        is_meaningful = False
        if old_a is None or new_a is None:
            is_meaningful = True   # appeared or disappeared
        else:
            delta = abs((new_start - old_start).days)
            if delta > threshold_days:
                is_meaningful = True
            if old_resource_id != new_resource_id:
                is_meaningful = True

        if is_meaningful:
            changes.append(ScheduleChange(
                task_id=task_id,
                car_id=task.car_id,
                stage=task.stage,
                old_start=old_start,
                new_start=new_start,
                old_end=old_end,
                new_end=new_end,
                old_resource_id=old_resource_id,
                new_resource_id=new_resource_id,
            ))

    return changes

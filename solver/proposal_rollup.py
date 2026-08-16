"""
solver/proposal_rollup.py
--------------------------
Pure-Python helper: groups solver proposal assignments into the
three-level month → week → rows rollup used by the proposal view.

No Flask, DB, or ORM imports — safe to test without app context.
"""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple


def _fmt(d: date) -> str:
    """'Sep 7' — no leading zero, cross-platform."""
    return d.strftime('%b') + ' ' + str(d.day)


def _week_monday(iso_year: int, iso_week: int) -> date:
    return date.fromisocalendar(iso_year, iso_week, 1)


def build_rollup(
    assignments: List[Dict[str, Any]],
    solve_date: date,
    horizon_end: date,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Group assignments into a three-level structure: month → week → rows.

    Each row is assigned to the calendar month of its own end_date, so a
    week straddling a month boundary appears in both month sections, each
    showing only the rows that fall within that month.

    Partial-month rules
    -------------------
    - First month: labelled "(partial — from <date>)" when the horizon
      starts after the 1st of that month.
    - Last month: labelled "(partial — to <date>)" when the horizon ends
      before the last day of that month.
    - Both conditions on the same month (horizon fully within one month):
      "(partial — from X · to Y)".

    Invariant (tested)
    ------------------
    sum(m['car_count'] for m in months) == grand_total['cars']
    sum(m['hours']     for m in months) == grand_total['hours']
    sum(m['revenue']   for m in months) == grand_total['revenue']

    Returns
    -------
    months : list[dict]
        Sorted chronologically.  Each dict:
            label        str   e.g. "September 2026" or
                               "August 2026 (partial — from Aug 14)"
            partial_note str   e.g. "from Aug 14" | "to Oct 8" | ""
            year         int
            month        int
            weeks        list[dict]
                label        str  "Week of Sep 7 – Sep 13"
                iso_year     int
                iso_week     int
                rows         list[dict]   assignment rows for this month-week
                revenue      float
                hours        float
                car_count    int
                committed_count int
            revenue      float
            hours        float
            car_count    int

    grand_total : dict
        Keys: cars, hours, revenue
    """
    # bucket[(yr, mo)][(iso_yr, iso_wk)] = [rows]
    bucket: Dict[Tuple, Dict[Tuple, List]] = defaultdict(lambda: defaultdict(list))

    for row in assignments:
        end_str = row.get('end_date') or ''
        try:
            end = date.fromisoformat(end_str)
        except (ValueError, TypeError):
            continue
        iso_yr, iso_wk, _ = end.isocalendar()
        bucket[(end.year, end.month)][(iso_yr, iso_wk)].append(row)

    months: List[Dict[str, Any]] = []

    for (yr, mo) in sorted(bucket.keys()):
        weeks_in_month: List[Dict[str, Any]] = []

        for (wk_yr, wk) in sorted(bucket[(yr, mo)].keys()):
            rows = sorted(bucket[(yr, mo)][(wk_yr, wk)],
                          key=lambda r: r.get('end_date', ''))
            monday = _week_monday(wk_yr, wk)
            sunday = monday + timedelta(days=6)

            weeks_in_month.append({
                'label':           f'Week of {_fmt(monday)} – {_fmt(sunday)}',
                'iso_year':        wk_yr,
                'iso_week':        wk,
                'rows':            rows,
                'revenue':         sum(r.get('estimated_revenue') or 0 for r in rows),
                'hours':           sum(r.get('estimated_hours')   or 0 for r in rows),
                'car_count':       len(rows),
                'committed_count': sum(1 for r in rows if r.get('is_committed')),
            })

        mo_rev  = sum(w['revenue']   for w in weeks_in_month)
        mo_hrs  = sum(w['hours']     for w in weeks_in_month)
        mo_cars = sum(w['car_count'] for w in weeks_in_month)

        # Partial-month annotation
        is_first    = (yr == solve_date.year  and mo == solve_date.month)
        is_last     = (yr == horizon_end.year and mo == horizon_end.month)
        starts_mid  = solve_date.day > 1
        last_day    = calendar.monthrange(yr, mo)[1]
        ends_early  = horizon_end.day < last_day

        partial_note: str = ''
        if is_first and is_last:
            parts = []
            if starts_mid:
                parts.append(f'from {_fmt(solve_date)}')
            if ends_early:
                parts.append(f'to {_fmt(horizon_end)}')
            if parts:
                partial_note = ' · '.join(parts)
        elif is_first and starts_mid:
            partial_note = f'from {_fmt(solve_date)}'
        elif is_last and ends_early:
            partial_note = f'to {_fmt(horizon_end)}'

        base_label = f'{calendar.month_name[mo]} {yr}'
        label = (f'{base_label} (partial — {partial_note})'
                 if partial_note else base_label)

        months.append({
            'label':        label,
            'title':        base_label,   # "August 2026" — no partial annotation
            'partial_note': partial_note,
            'year':         yr,
            'month':        mo,
            'weeks':        weeks_in_month,
            'revenue':      mo_rev,
            'hours':        mo_hrs,
            'car_count':    mo_cars,
        })

    grand_total: Dict[str, Any] = {
        'cars':    sum(m['car_count'] for m in months),
        'hours':   sum(m['hours']     for m in months),
        'revenue': sum(m['revenue']   for m in months),
    }

    return months, grand_total

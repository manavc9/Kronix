"""Tests for solver.proposal_rollup.build_rollup()."""
import pytest
from datetime import date

from solver.proposal_rollup import build_rollup


def _row(end: date, hours: float = 10.0, revenue: float = 5000.0,
         committed: bool = False) -> dict:
    iso_yr, iso_wk, _ = end.isocalendar()
    return {
        'end_date':          end.isoformat(),
        'estimated_hours':   hours,
        'estimated_revenue': revenue,
        'is_committed':      committed,
        'iso_year':          iso_yr,
        'iso_week':          iso_wk,
    }


# ── helpers ────────────────────────────────────────────────────────────────

def test_empty_assignments():
    months, gt = build_rollup([], date(2026, 8, 1), date(2026, 9, 30))
    assert months == []
    assert gt == {'cars': 0, 'hours': 0.0, 'revenue': 0.0}


def test_grand_total_equals_sum_of_month_totals():
    rows = [
        _row(date(2026, 8, 20), hours=8,  revenue=4000),
        _row(date(2026, 9,  3), hours=12, revenue=6000),
        _row(date(2026, 9, 25), hours=6,  revenue=3000),
    ]
    months, gt = build_rollup(rows, date(2026, 8, 1), date(2026, 9, 30))
    assert gt['cars']    == sum(m['car_count'] for m in months)
    assert gt['hours']   == sum(m['hours']     for m in months)
    assert gt['revenue'] == sum(m['revenue']   for m in months)


# ── straddling weeks ────────────────────────────────────────────────────────

def test_straddling_week_appears_in_both_months():
    # ISO week 36 of 2026 runs Mon Aug 31 – Sun Sep 6.
    # A row on Aug 31 → August; a row on Sep 4 → September.
    rows = [
        _row(date(2026, 8, 31)),  # Aug row in straddle week
        _row(date(2026, 9,  4)),  # Sep row in straddle week
    ]
    months, gt = build_rollup(rows, date(2026, 8, 1), date(2026, 9, 30))
    assert len(months) == 2
    aug, sep = months[0], months[1]
    assert aug['month'] == 8
    assert sep['month'] == 9

    aug_weeks = {(w['iso_year'], w['iso_week']) for w in aug['weeks']}
    sep_weeks = {(w['iso_year'], w['iso_week']) for w in sep['weeks']}
    aug_yr, aug_wk, _ = date(2026, 8, 31).isocalendar()
    sep_yr, sep_wk, _ = date(2026, 9,  4).isocalendar()

    assert (aug_yr, aug_wk) in aug_weeks
    assert (sep_yr, sep_wk) in sep_weeks
    # Week 36 is in both months
    assert aug_wk == sep_wk == 36


def test_month_totals_equal_grand_total_with_straddling_week():
    rows = [
        _row(date(2026, 8, 31), hours=8,  revenue=4000),
        _row(date(2026, 9,  4), hours=12, revenue=6000),
    ]
    months, gt = build_rollup(rows, date(2026, 8, 1), date(2026, 9, 30))
    assert gt['cars']    == sum(m['car_count'] for m in months) == 2
    assert gt['hours']   == sum(m['hours']     for m in months) == 20.0
    assert gt['revenue'] == sum(m['revenue']   for m in months) == 10000.0


# ── partial month labels ────────────────────────────────────────────────────

def test_partial_month_first_labelled():
    rows = [_row(date(2026, 8, 20))]
    months, _ = build_rollup(rows, date(2026, 8, 14), date(2026, 9, 30))
    aug = next(m for m in months if m['month'] == 8)
    assert 'partial' in aug['label']
    assert 'from Aug 14' in aug['label']
    assert aug['partial_note'] == 'from Aug 14'


def test_partial_month_last_labelled():
    rows = [_row(date(2026, 9, 25))]
    months, _ = build_rollup(rows, date(2026, 9, 1), date(2026, 9, 25))
    sep = months[0]
    assert 'partial' in sep['label']
    assert 'to Sep 25' in sep['label']
    assert sep['partial_note'] == 'to Sep 25'


def test_partial_first_and_last_both_labelled():
    rows = [_row(date(2026, 8, 20)), _row(date(2026, 9, 25))]
    months, _ = build_rollup(rows, date(2026, 8, 14), date(2026, 9, 25))
    aug = next(m for m in months if m['month'] == 8)
    sep = next(m for m in months if m['month'] == 9)
    assert 'from Aug 14' in aug['label']
    assert 'to Sep 25'   in sep['label']


def test_single_month_horizon_partial():
    rows = [_row(date(2026, 8, 20))]
    months, _ = build_rollup(rows, date(2026, 8, 14), date(2026, 8, 25))
    aug = months[0]
    assert 'from Aug 14' in aug['label']
    assert 'to Aug 25'   in aug['label']
    assert '·' in aug['partial_note']


def test_full_month_not_labelled_partial():
    rows = [_row(date(2026, 9, 15))]
    # Sep 1 – Sep 30 = full month
    months, _ = build_rollup(rows, date(2026, 9, 1), date(2026, 9, 30))
    sep = months[0]
    assert 'partial' not in sep['label']
    assert sep['partial_note'] == ''


# ── week label format ───────────────────────────────────────────────────────

def test_week_label_has_date_range():
    rows = [_row(date(2026, 9, 7))]
    months, _ = build_rollup(rows, date(2026, 9, 1), date(2026, 9, 30))
    week = months[0]['weeks'][0]
    # ISO week containing Sep 7 2026 starts on Mon Sep 7
    assert 'Sep 7' in week['label']
    assert '–' in week['label']
    assert 'Sep 13' in week['label']

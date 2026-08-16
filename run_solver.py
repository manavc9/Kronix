"""
run_solver.py
-------------
CLI entry point for the Phase 1 scheduling solver.

Usage:
    python run_solver.py [FACILITY] [--horizon DAYS] [--date YYYY-MM-DD]

Examples:
    python run_solver.py
    python run_solver.py Thornfield
    python run_solver.py Delverton --horizon 56
    python run_solver.py Harwick --horizon 30 --date 2026-09-01

FACILITY defaults to "Thornfield". Horizon defaults to 56 days (8 weeks).
"""

import argparse
import os
import sys
from datetime import date

os.environ.setdefault('FLASK_ENV', 'development')
os.environ.setdefault('SECRET_KEY', 'kronix-dev-key-2026')

from app import create_app

app = create_app()


def _parse_args():
    p = argparse.ArgumentParser(description='Run the Phase 1 RailOps scheduling solver.')
    p.add_argument('facility', nargs='?', default='Thornfield',
                   help='Facility name (default: Thornfield)')
    p.add_argument('--horizon', type=int, default=56, metavar='DAYS',
                   help='Planning horizon in days (default: 56 = 8 weeks)')
    p.add_argument('--date', default=None, metavar='YYYY-MM-DD',
                   help='Solve date (default: today)')
    p.add_argument('--hours-per-day', type=float, default=8.0, metavar='HRS',
                   help='Working hours per day (default: 8.0)')
    p.add_argument('--narrate', type=int, default=10, metavar='N',
                   help='Number of narrated decisions to print (default: 10, 0 = all)')
    p.add_argument('--show-cleaning', action='store_true',
                   help='Also print the cleaning-stage schedule')
    return p.parse_args()


def _fmt(d) -> str:
    if d is None:
        return '?'
    return d.strftime('%b') + ' ' + str(d.day)


def main():
    args = _parse_args()

    solve_date = date.fromisoformat(args.date) if args.date else date.today()

    with app.app_context():
        from app.models import Location
        from solver.adapters.kronix_adapter import load_for_facility
        from solver.core.models import Objective, ObjectiveTerm, TaskStage
        from solver.core.rules_engine import RulesEngine
        from solver.core.scorecard import compute_scorecard
        from solver.explain.narrate import narrate_schedule, narrate_unscheduled

        loc = Location.query.filter(Location.name.ilike(f'%{args.facility}%')).first()
        if loc is None:
            available = [l.name for l in Location.query.all()]
            print(f"ERROR: No facility matching '{args.facility}'.")
            print(f"Available: {', '.join(available)}")
            sys.exit(1)

        print(f"\nLoading {loc.name} (id={loc.id})...")
        tasks, resources, constraints = load_for_facility(loc.id)
        print(f"  {len(tasks)} tasks  |  {len(resources)} resources  |  {len(constraints)} constraints")

        objectives = [Objective(ObjectiveTerm.MINIMIZE_CAR_DAYS)]

        print(f"\nSolving {args.horizon}-day horizon from {solve_date} ...")
        engine = RulesEngine()
        sched = engine.solve(
            tasks, resources, constraints, objectives,
            solve_date=solve_date,
            horizon_days=args.horizon,
            hours_per_day=args.hours_per_day,
        )

        task_map     = {t.id: t for t in tasks}
        resource_map = {r.id: r for r in resources}

        # ── MAIN REPAIR SCHEDULE ──────────────────────────────────────────────
        repair = sorted(
            [a for a in sched.assignments
             if task_map.get(a.task_id) and task_map[a.task_id].stage == TaskStage.MAIN_REPAIR],
            key=lambda a: a.start_date,
        )

        W = 80
        horizon_end = solve_date.__class__.fromordinal(solve_date.toordinal() + args.horizon)
        print()
        print('=' * W)
        print(f'  {loc.name.upper()} — MAIN REPAIR SCHEDULE')
        print(f'  Horizon: {solve_date} to {horizon_end}  (start-date gate; jobs may overrun)')
        print(f'  {len(repair)} scheduled, {len(sched.unscheduled_task_ids)} unscheduled')
        print('=' * W)
        print(f"  {'Car':<16} {'Spot':<10} {'Start':<10} {'End':<12} {'Days':>4}  Reason")
        print('  ' + '-' * (W - 2))
        for a in repair:
            t        = task_map[a.task_id]
            res_obj  = resource_map.get(a.resource_id)
            spot_lbl = (res_obj.display_label or res_obj.id) if res_obj else a.resource_id
            dur      = (a.end_date - a.start_date).days
            reason   = a.metadata.get('binding_reason', '')
            detail   = a.metadata.get('binding_detail', '')
            car_lbl  = t.display_label or (
                t.car_id.replace('car_', 'car ') if t.car_id.startswith('car_') else t.car_id
            )
            overrun  = ' [overruns]' if a.end_date > horizon_end else ''
            r_str    = reason
            if detail and reason == 'dependency':
                if 'CLEANING' in detail and 'ends' in detail:
                    end_part = detail.split('ends ')[-1].strip()
                    try:
                        end_d = date.fromisoformat(end_part)
                        r_str = f'after cleaning ({_fmt(end_d)})'
                    except ValueError:
                        r_str = detail
                else:
                    r_str = detail
            elif reason == 'material_eta' and detail:
                # detail already contains "material ETA <date>"
                r_str = detail
            elif reason == 'approval_pending' and detail:
                r_str = f'approval pending {detail}'
            end_str = str(a.end_date) + overrun
            print(f"  {car_lbl:<16} {spot_lbl:<10} {str(a.start_date):<10} {end_str:<22} {dur:>4}  {r_str}")

        # ── CLEANING SCHEDULE (optional) ──────────────────────────────────────
        if args.show_cleaning:
            cleaning = sorted(
                [a for a in sched.assignments
                 if task_map.get(a.task_id) and task_map[a.task_id].stage == TaskStage.CLEANING],
                key=lambda a: a.start_date,
            )
            if cleaning:
                print()
                print(f"  {'--- Cleaning Stage (' + str(len(cleaning)) + ' assignments) ---':}")
                print(f"  {'Car':<14} {'Rack':<10} {'Start':<10} {'End':<10} {'Days':>4}")
                print('  ' + '-' * 52)
                for a in cleaning:
                    t       = task_map[a.task_id]
                    res_obj = resource_map.get(a.resource_id)
                    rack    = (res_obj.display_label or res_obj.id) if res_obj else a.resource_id
                    dur     = (a.end_date - a.start_date).days
                    car_lbl = t.display_label or (
                        t.car_id.replace('car_', 'car ') if t.car_id.startswith('car_') else t.car_id
                    )
                    print(f"  {car_lbl:<14} {rack:<10} {str(a.start_date):<10} {str(a.end_date):<10} {dur:>4}")

        # ── SCORECARD ─────────────────────────────────────────────────────────
        sc = compute_scorecard(sched, tasks)

        print()
        print('=' * W)
        print('  SCORECARD')
        print('=' * W)
        print(f"  Total car-days in shop:        {sc.total_car_days:>8,}")
        print(f"  Cars exceeding 60-day target:  {sc.cars_exceeding_60_days:>8}")
        print(f"  Median TAT (days):             {sc.median_tat_days:>8.1f}")
        print(f"  Total scheduled revenue:       ${sc.total_scheduled_revenue:>12,.2f}")
        print(f"  Scheduled tasks:               {sc.scheduled_count:>8}")
        print(f"  Unscheduled tasks:             {sc.unscheduled_count:>8}")
        print(f"  Schedule churn:                {sc.churn_count:>8}")
        print(f"  Switching moves / cost:        {sc.switching_moves:>4} moves  "
              f"${sc.switching_cost:,.2f}")
        print(f"  Trade utilization:             {'N/A':>8}  (Phase 2 — requires TradeCapacity)")

        if sc.revenue_by_month:
            print()
            print('  Revenue by month:')
            for ym, rev in sorted(sc.revenue_by_month.items()):
                print(f"    {ym}   ${rev:>12,.2f}")

        if sc.per_customer_avg_tat:
            print()
            print('  Per-customer TAT (worst first):')
            ranked = sorted(sc.per_customer_avg_tat.items(),
                            key=lambda x: -sc.per_customer_worst_tat.get(x[0], 0))
            for cust, avg in ranked:
                worst = sc.per_customer_worst_tat.get(cust, '?')
                print(f"    customer {cust:<16}  avg {avg:>5.0f}d   worst {worst:>5}d")

        # ── NARRATIONS ────────────────────────────────────────────────────────
        n = args.narrate
        lines = narrate_schedule(sched, tasks, resources, constraints,
                                 stages=[TaskStage.MAIN_REPAIR])
        if n != 0:
            print()
            print('=' * W)
            limit = len(lines) if n == 0 else n
            print(f'  NARRATED CALL-IN DECISIONS (first {min(limit, len(lines))} of {len(lines)})')
            print('=' * W)
            for i, line in enumerate(lines[:limit], 1):
                print(f"  {i:>3}. {line}")

        # ── UNSCHEDULED ───────────────────────────────────────────────────────
        if sched.unscheduled_task_ids:
            print()
            print('=' * W)
            print(f'  UNSCHEDULED ({len(sched.unscheduled_task_ids)} tasks)')
            print('=' * W)
            for line in narrate_unscheduled(sched, tasks, constraints):
                print(f"  - {line}")

        print()


if __name__ == '__main__':
    main()

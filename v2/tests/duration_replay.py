"""Offline fictional one-bay replay. Run from v2: python3 -B tests/duration_replay.py."""
import math
import random

from validate_plan import validate_plan


SEED = 4601
SAMPLES = 128
ORDERS = ((1, 2, 3), (1, 3, 2))
DUE = {1: 52, 2: 56, 3: 61}


def replay(order, extra_b, extra_c):
    days = {1: 50, 2: 4 + extra_b, 3: 5 + extra_c}
    visits = [dict(id=i, car=f"DEMO {800000+i}", facility="Demo", repair_days=n,
                   stage="repair" if i == 1 else "ready", bay=1 if i == 1 else None,
                   approval="confirmed", materials="confirmed") for i, n in days.items()]
    workspace = dict(revision=0, facilities=[dict(name="Demo", bays=1, crews=1)], visits=visits)
    by_id = {v["id"]: v for v in visits}
    rows, exceptions = [], []
    start = 0
    for i in order:
        end = start + days[i]
        if end <= 60:
            rows.append(dict(visit_id=i, car=by_id[i]["car"], bay=1, start=start, end=end, fixed=i == 1))
        else:
            exceptions.append(dict(visit_id=i, car=by_id[i]["car"], reason="Frozen sequence exceeds horizon"))
        start = end  # Never reorder, skip ahead or backfill after seeing a duration.
    validate_plan(workspace, "Demo", dict(revision=0, rows=rows, exceptions=exceptions, coverage=len(rows)))
    return {r["visit_id"]: r["end"] for r in rows}


def summarize(order, draws, promises=DUE):
    met = late = overflow = 0
    finishes = {i: [] for i in DUE}
    on_time = dict.fromkeys(promises, 0)
    for b, c in draws:
        ends = replay(order, b, c)
        for i, due in promises.items():
            if i not in ends:
                overflow += 1
                continue
            finishes[i].append(ends[i])
            if ends[i] + 2 <= due:
                met += 1
                on_time[i] += 1
            else:
                late += 1
    assert met + late + overflow == len(draws) * len(DUE)
    percentiles = {}
    for i, values in finishes.items():
        values.sort()
        if values:
            percentiles[i] = (len(values), values[math.ceil(len(values)*0.50)-1],
                              values[math.ceil(len(values)*0.80)-1])
    assert met == sum(on_time.values())
    return met, late, overflow, percentiles, on_time


def main():
    # Four equally weighted hand cases: only the zero-shock pair fits both repairs.
    hand = [(0, 0), (0, 2), (3, 0), (3, 2)]
    assert replay(ORDERS[0], 0, 0) == {1: 50, 2: 54, 3: 59}
    assert replay(ORDERS[1], 0, 0) == {1: 50, 3: 55, 2: 59}
    assert summarize(ORDERS[0], hand) == (7, 2, 3, {1: (4,50,50), 2: (4,54,57), 3: (1,59,59)}, {1: 4, 2: 2, 3: 1})
    assert summarize(ORDERS[1], hand) == (8, 1, 3, {1: (4,50,50), 2: (1,59,59), 3: (4,55,57)}, {1: 4, 2: 0, 3: 4})

    # A shared disruption lengthens both jobs together; individual duration distributions stay the same.
    # Over four hand draws, two short-short draws fit both; two long-long draws lose the second.
    shared_hand = [(0, 0), (0, 0), (3, 2), (3, 2)]
    for order, expected in zip(ORDERS, ({1: 4, 2: 2, 3: 2}, {1: 4, 2: 0, 3: 4})):
        met, late, overflow, _, per_visit = summarize(order, shared_hand)
        assert (met, late, overflow, per_visit) == (8, 2, 2, expected)

    # Stress a promise one day before C's earliest possible modeled ship-ready day (50+5+2).
    # Even C-first cannot meet day 56. B-first can still meet B's day 56 in both short-B cases.
    tight = {**DUE, 3: 56}
    for order, totals in zip(ORDERS, ((6, 3, 3), (4, 5, 3))):
        assert summarize(order, hand, tight)[:3] == totals

    rng = random.Random(SEED)
    draws = [(rng.choice((0, 3)), rng.choice((0, 2))) for _ in range(SAMPLES)]
    print(f"Fictional seed={SEED}; {SAMPLES} paired draws; one bay/crew; fixed A=[0,50).")
    print("B=4 or 7 days, C=5 or 7 days; independent equal probabilities; frozen orders.")
    print("Deadlines A/B/C=52/56/61; modeled ship-ready=repair end+2; horizon=60.")
    shared = [(b, 2 if b else 0) for b, _ in draws]
    for label, paired, promises in [
        ("Independent durations", draws, DUE),
        ("Shared delay: B and C both short or both long", shared, DUE),
        ("Tight C promise: day 56; independent durations unchanged", draws, tight),
    ]:
        print(label)
        for order in ORDERS:
            met, late, overflow, percentiles, on_time = summarize(order, paired, promises)
            print(f"{order}: met={met}/{3*SAMPLES}, placed late={late}, overflow={overflow}")
            for i in order:
                count = 0
                finish = "P50/P80 undefined"
                if i in percentiles:
                    count, p50, p80 = percentiles[i]
                    finish = f"conditional finish day P50={p50}, P80={p80} (nearest rank)"
                print(f"  visit {i}: on time={on_time[i]}/{SAMPLES}, finished={count}/{SAMPLES}; {finish}")


if __name__ == "__main__":
    main()

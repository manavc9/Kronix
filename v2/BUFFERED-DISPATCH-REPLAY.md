# KRX-014 · Buffered next-bay replay

**Decision.** In the untouched fictional Thornfield seed, both dispatch sheets start DEMO 120005 in bay 3 on day 0. Four later repairs start earlier under the planner. Modeled deadline attainment is identical. This is one deterministic comparison with a hand-authored dispatch sheet; planner labor time and human planning time are unmeasured. [Observed replay output](https://github.com/manavc9/Kronix/actions/runs/48932582276/job/150498197126)

## Inputs and policy

Use workspace revision 0, all 18 nonclosed Thornfield visits, four bays, three interchangeable crews and a 60-day horizon. Each repair continuously occupies one bay and one crew over its half-open interval. IDs 1 and 2 are already in repair in bays 1 and 2 on days [0, 2) and [0, 3). Only IDs 3, 4, 5, 7 and 8 have ready stage and both gates confirmed. The eleven other visits remain visible as exceptions. ID 6 has pending materials. Day 0 is relative to the demo anchor; calculations are independent of its calendar date. [Seed](https://github.com/manavc9/Kronix/blob/3a2eac15d9709b681b28e71a18e2fa910f63f83b/v2/src/domain.rs#L106)

The manual dispatcher protects the dated work first. ID 5 needs six repair days and is due on day 9, so a day-0 start allows one spare day beyond the two-day ship-ready allowance. For the undated ready work, the sheet uses higher priority and then older age, giving IDs 8, 4, 7 and 3. Bay 4 stays available as a spare and each reused bay gets one full day between repairs. No dedicated crew reserve is assumed. The planner receives the same physical limits and gates, with its normal greedy ordering and no additional turnaround buffer. These different headroom policies matter when interpreting earlier starts. [Manual sheet and checks](https://github.com/manavc9/Kronix/blob/bfb4e064842996ea3007dec5d5317c5ce9b0c5bb/v2/tests/buffered_dispatch_replay.py) · [Planner](https://github.com/manavc9/Kronix/blob/3a2eac15d9709b681b28e71a18e2fa910f63f83b/v2/src/planner.rs)

## Observations

| Future visit ID | Manual bay | Planner bay | Manual start day | Planner start day |
|---|---:|---:|---:|---:|
| 5 | 3 | 3 | 0 | 0 |
| 8 | 1 | 1 | 3 | 2 |
| 4 | 2 | 2 | 4 | 3 |
| 7 | 3 | 1 | 7 | 6 |
| 3 | 1 | 3 | 8 | 6 |

**Deadline denominator.** Five visits have commitments. With estimated ship-ready day equal to repair end plus two, both plans meet the dates for IDs 1 and 5, miss zero among placed work, and have no placement for committed IDs 9, 13 and 17. That is two modeled on-time placements out of five commitments, or two of two among the placed, dated visits. Four future starts and two future bays differ out of five eligible future repairs. Existing repairs keep their actual bays and remaining durations.

**Sensitivity.** Holding placements fixed and scoring with a four-day allowance instead moves IDs 1 and 5 past their dates in both sheets. The three unplaced commitments stay unplaced. Neither allowance establishes actual departure, on-time delivery, dispatch productivity or the relative value of keeping spare capacity under disruption.

## Reproduce

From `v2/`, run `cargo test --test readiness_workflow -- --nocapture`. The integration test launches the ordinary preview with a fresh temporary database and reads `/api/workspace` and `/api/plan?facility=Thornfield` before issuing any commands. It passes the exact workspace and baseline to the replay. Both sheets go through the independent feasibility and coverage validator; the harness also checks the manual buffer and prints separate start, bay and deadline results. The replay uses the scheduler's HTTP entry point. The seeded browser interactions elsewhere in the suite cover other workflows. [HTTP test](https://github.com/manavc9/Kronix/blob/bfb4e064842996ea3007dec5d5317c5ce9b0c5bb/v2/tests/readiness_workflow.rs)

## KRX-015 · Matched materials hold

### Replay rules fixed before scoring

Reuse the original seed, physical capacity, manual sheet and ordinary planner baseline above. Apply the hold to the **common next repair** identified by KRX-014, visit 5, before day 0 starts. The served synthetic materials-hold scenario changes only its materials gate to pending through day 60. No active repair has started on visit 5. Both policies see the same changed input and neither receives a release date.

- Manual recovery removes the held repair. Keep the remaining bookings on their original days and bays when feasible. Removing a single booking from this feasible sheet cannot add a conflict. Keep the one-day bay turnaround and bay 4 reserve.
- Planner recovery uses the existing materials-hold GET and its ordinary greedy recomputation on the same revision. Active occupancy stays fixed. Its physical limits match the manual sheet; the manual turnaround and standby bay are policy choices.
- Score each policy against **its own** original placements. Count newly unplaced and newly scheduled visits separately. Among future visits placed in both versions, list changed start days and changed bays separately. Count all five commitments, including those with no slot, using modeled repair end plus two days. This evaluates one material disruption. It does not test recovery after materials arrive.

### Matched recovery results

Each row compares a recovery with that policy's own baseline. Start and bay counts use the four future repairs that still have slots.

| Policy | Newly unplaced / newly placed | Changed starts | Changed bays | Modeled on time / all commitments |
|---|---|---:|---:|---:|
| Buffered manual | Visit 5 / none | 0 of 4 | 0 of 4 | 2/5 before, 1/5 after |
| Current planner | Visit 5 / none | 4 of 4 | 3 of 4 | 2/5 before, 1/5 after |

In the planner recovery, start days moved earlier for visits 3 (6 → 4), 4 (3 → 2), 7 (6 → 3) and 8 (2 → 0). Bays changed for visits 4 (2 → 1), 7 (1 → 2) and 8 (1 → 3). Both policies kept active visit 1 in bay 1 on [0, 2) and visit 2 in bay 2 on [0, 3). The independent validator checked readiness, occupancy, crew capacity and coverage on both baselines and both recoveries.

Both policies had one on-time commitment (visit 1), zero placed late commitments and four unplaced commitments (5, 9, 13, 17) after the hold. The manual sheet kept its turnaround gaps and standby bay; removing a booking created capacity, so neither buffer needed to be consumed. Booking stability followed from the retain-bookings recovery rule. The planner used released capacity to advance undated work. Neither policy could repair visit 5 with materials still pending. Timing, labor and actual shipment were unmeasured. [Policy recorded before scoring](https://github.com/manavc9/Kronix/commit/2c4a4348b79e5c607c8288ce3291dcd42d5334d9) · [Observed replay](https://github.com/manavc9/Kronix/actions/runs/48964694269/job/150601690288)

The same reproduction command above now reads the served materials-hold GET for visit 5 and verifies the ordinary workspace and plan after the replay.

## KRX-021 · Recovery with a fragmented repair horizon

Integrated KRX-020 head `3099d63` passed [CI 49025010758](https://github.com/manavc9/Kronix/actions/runs/49025010758). This evaluation compares recoveries from **one shared ordinary greedy baseline**, in contrast to KRX-015's separate initial dispatch sheets.

### Fixture and acceptance fixed before scoring

Use a fresh temporary synthetic snapshot at revision 0 with one Thornfield bay, one crew, and a 60-day horizon. Retain fixed visit 1 on bay 1, days [0, 2), commitment day 5. Three confirmed-ready visits have (repair days, commitment day) of (10, 15) for ID 3, (35, 44) for ID 4, and (20, 60) for ID 5. These lengths deliberately test fragmented free time near the horizon. This is a boundary case, not a representative workload.

Evaluate an unchanged control, a hold on the first ten-day booking (3), and a hold on the longer downstream booking (4). Each materials hold lasts the entire horizon. The greedy result comes from the existing served hold endpoint. Conservative repair freezes every still-feasible existing slot, drops only the held booking, then tries previously deferred ready work in earliest-commitment/ID order, using the earliest contiguous free interval. It cannot move surviving bookings to combine gaps.

Predefined checks: validate the shared baseline and every recovery independently for facility coverage, readiness, durations, bay/crew capacity and horizon. Require exact fixed occupancy, identical input revision and four dated visits throughout. Reconcile active, ready placed, ready deferred and blocked visits. Compare future start-day changes, bay-only changes, newly placed and newly unplaced IDs with the shared baseline. Score placed on-time, placed late and unplaced out of all four commitments under both end-plus-two and end-plus-four allowances. The unchanged control must reproduce the baseline placements. Earlier starts alone are not a score. Actual shipping, planner effort and recovery labor are unmeasured.

### Observed results

All cases retained visit 1 in bay 1 on [0, 2). The no-shock control placed visit 3 on [2, 12) and visit 4 on [12, 47); visit 5 could not fit. Both recoveries independently passed the validator on both shocks. With one bay, the bay-only change count was zero throughout.

| Case / policy | Ready placed / ready | Ready deferred | All unplaced IDs | Changed starts among surviving bookings | Newly placed / newly unplaced IDs | On time +2 / all | On time +4 / all |
|---|---:|---|---|---|---|---:|---:|
| Control, both policies | 2/3 | 5 | 5 | None | None / none | 2/4 | 0/4 |
| Hold 3, greedy | 2/2 | None | 3 | Visit 4: day 12 → 2 | 5 / 3 | 3/4 | 1/4 |
| Hold 3, retain and fill | 1/2 | 5 | 3, 5 | None | None / 3 | 1/4 | 0/4 |
| Hold 4, both policies | 2/2 | None | 4 | None | 5 / 4 | 3/4 | 1/4 |

On hold 3, retaining the 35-day booking leaves two gaps of 10 and 13 days. Neither can take visit 5's uninterrupted 20 days. Greedy advances visit 4 by ten days, then places visit 5 on [37, 57). Under the longer allowance visit 5 misses day 60, even though it fits the repair horizon. On hold 4, the open interval after day 12 is already large enough. Both policies place visit 5 on [12, 32) without moving visit 3. Thus preserving a feasible booking costs coverage in the first shock and costs nothing measured in the second. We did not measure the operational cost of moving visit 4.

Reproduce with the same `cargo test --test readiness_workflow -- --nocapture` command. The runner loads four fictional visits in a separate temporary SQLite database and captures the ordinary plan and both materials-hold GET responses. The scorer checks that the responses share the baseline, evaluates both policies offline, and the runner rereads the workspace and ordinary plan to verify no mutation. [Frozen acceptance criteria](https://github.com/manavc9/Kronix/commit/63470dbfae4a86042189ae2ee717528e57d10401) · [Replay output](https://github.com/manavc9/Kronix/actions/runs/49036150200/job/150831355530)

## KRX-029 · At most one surviving booking may move

This offline comparison uses the same four commitments, ordinary baseline and two served hold previews as KRX-021. Start each candidate from the original surviving bookings. Try only the changed bay/day placement suggested by the served greedy plan for one surviving future visit at a time, retain every other surviving booking and all active occupancy, then fill gaps with the existing due-date/ID rule. Reject overlaps and independently validate each feasible candidate.

Keep retain-and-fill on ties. A candidate must improve at least one of coverage, on-time count at +2 days, or on-time count at +4 days, with no decline in the other measures. Among qualifying alternatives, compare those three counts in that order, with the lowest moved visit ID breaking ties. This rule is solely for the replay. All four commitments remain in each deadline denominator, including held or unplaced work.

| Input | Bounded result relative to original baseline | Placed including fixed | On time +2 | On time +4 |
|---|---|---:|---:|---:|
| Unchanged | No movement; visit 5 remains deferred | 3/4 | 2/4 | 0/4 |
| Hold 3 | Move visit 4 from day 12 to 2; place visit 5 on [37,57); visit 3 becomes unplaced | 3/4 | 3/4 | 1/4 |
| Hold 4 | Keep visit 3 at day 2; place visit 5 on [12,32); visit 4 becomes unplaced | 3/4 | 3/4 | 1/4 |

On hold 3, retain-and-fill alone places 2/4 and meets 1/4 (+2) or 0/4 (+4). One move matches full greedy. On hold 4 and the control all policies agree. Every case keeps visit 1 fixed in bay 1 on [0,2); bay-only changes are zero. This one-bay fixture establishes when one change suffices. It cannot establish how often the cap prevents multiple moves, the cost of moving a booking, or actual shipments. Rerun from `v2/` with `cargo test --test readiness_workflow -- --nocapture`.

## KRX-030 · Several surviving bookings move in Thornfield

The multi-bay replay reuses the ordinary revision-0 Thornfield plan and the served hypothetical materials hold on visit 5. It applies the KRX-029 rule to this same captured input, using all four bays and three modeled crews. Each attempted placement checks both bay availability and daily crew headcount. The independent validator checks the three resulting plans. Visit 5 remains blocked throughout the horizon.

| Policy after hold | Changed starts | Bay-only moves | Ready placed / ready | On time +2 / all dated | On time +4 / all dated |
|---|---|---:|---:|---:|---:|
| Retain and fill | None | 0 | 4/4 | 1/5 | 0/5 |
| At most one surviving move | None | 0 | 4/4 | 1/5 | 0/5 |
| Served full greedy | 3, 4, 7, 8 | 0 | 4/4 | 1/5 | 0/5 |

Of 18 visits, two active repairs keep their exact original slots, four confirmed-ready visits receive placements, none of the ready work is deferred, and twelve visits are blocked including the newly held visit. No new placement replaces visit 5. The five dated visits include four unplaced (5, 9, 13, 17). Visit 1 meets its date at +2 and misses it at +4. Three of the four changed starts also switch bay; they count once under changed starts.

In this fixture the extra moves bring work forward without increasing repair coverage or modeled on-time attainment. KRX-029's fragmented fixture shows the opposite tradeoff when a move makes another repair fit. Neither replay measures disruption cost, actual shipment or planner effort. Reproduce both via `cargo test --test readiness_workflow -- --nocapture` from `v2/`.

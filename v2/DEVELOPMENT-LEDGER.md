# Kronix development ledger

Source of truth for reviewable Kronix 2.0 checkpoints, separate from Mach. All development fixtures are synthetic. `main` is the unchanged Flask reference. `kronix-v2` is the development integration branch; use isolated checkpoint branches for implementation and do not merge to `main` or deploy without explicit approval.

## KRX-000 · 2026-12-11 UTC · Baseline inspection
- Founder approved active development and local-time reporting. Draft [PR #1](https://github.com/manavc9/Kronix/pull/1) has head `3ae820ac7b2f041b8799907534cea2155a4b413c` at inspection and targets legacy `main` at `d53e738de7002e34a6aa76ba947a46d0413d50c3`. No merge.
- Read AGENTS.md, v2/README.md, v2/ARCHITECTURE.md, v2/ADAPTIVE-SOLVER.md and the accessible Plan Kronix Rebuild conversation. Product direction: shared role-based operational state, traceable readiness, safe disruption-aware scheduling and simulation. Predictive claims, live connectors and production readiness are unverified.
- Observed [CI run 48710629534](https://github.com/manavc9/Kronix/actions/runs/48710629534) for the pinned baseline: cargo test, cargo build and HTTP smoke test each concluded success. This supersedes the older “no build verification yet” text on the draft PR for that commit only. No independent local run recorded at this checkpoint.
- Cloud: the saved environment listing exposed only generic defaults with no repository bound. Do not infer a separately provisioned Kronix environment from GitHub access.

## KRX-001 · First substantive engineering checkpoint
- Objective: validate the Rust preview through its actual workflow entry points; add the highest-value missing, testable end-to-end coverage or behavior before adaptive-solver expansion.
- Acceptance: prove a representative synthetic mutation and subsequent scheduler read; exercise stale-revision rejection and restart persistence where reproducible; document pinned source, actual cargo/build/HTTP results, known limits and reviewable commit. Report unmet criteria explicitly.
- Integration: only after reading back the checkpoint branch changes and test evidence. No changes to production, real systems or legacy main.

### KRX-001 integration evidence · 2026-12-11 UTC
- Codex implemented one standalone [HTTP integration test](https://github.com/manavc9/Kronix/blob/bb78dda9db464f4152447bdb76f196d01dab24ee/v2/tests/readiness_workflow.rs). The test confirms materials as CSR, verifies stale update rejection with no mutation, confirms scheduler visibility, and checks workspace/plan equality after restarting against the same local SQLite database.
- Parent inspected all assertions and process isolation, confirmed the [checkpoint CI job](https://github.com/manavc9/Kronix/actions/runs/48713589964) passed cargo test, cargo build and HTTP smoke, and integrated the exact test blob into `kronix-v2` at `bb78dda9db464f4152447bdb76f196d01dab24ee`. Current integration-head CI: awaiting independent confirmation for the integrated commit.
- Limitations: loopback port 8080 and curl required; browser two-tab polling is untested. No production code, schema, deployment, or legacy main change. The cloud task used GitHub/CI after a private checkout and Rust toolchain were unavailable on its runner.

- Follow-up: integrated KRX-001 branch head `3a053f9` passed [its own CI](https://github.com/manavc9/Kronix/actions/runs/48713804657), including cargo test/build and HTTP smoke.

## KRX-002 · 2026-12-11 UTC · Independent preview plan validation
- Reviewed and fast-forwarded `kronix-v2` to `f21137795439d70235617997b501645feb1436b8` (draft PR #1, main untouched). Existing HTTP test now feeds actual baseline and what-if outputs to the independent Python validator.
- Validator checks preview revision, bay occupancy, crew capacity, fixed repairs, repair horizon/duration, readiness and exact coverage by a slot or explained exception. Fifteen positive/negative validator tests were reported within the HTTP integration test. [CI job 48714243190](https://github.com/manavc9/Kronix/actions/runs/48714243190) job and steps were fetched independently and show cargo test, cargo build and HTTP smoke success; the branch-head commit lookup did not return that run. Check the integrated CI run before claiming verification on the new integration head.
- This adds tests, not a replacement solver or new model. Shift calendars, trade qualifications, decision optimality and real operating safety remain unverified. Next: reproduce and document one synthetic disruption scenario on the existing model before proposing broader scheduler changes.

- Integrated KRX-002 head `09b7773` separately passed [CI](https://github.com/manavc9/Kronix/actions/runs/48714461271): cargo test/build and HTTP smoke.

## KRX-003 · 2026-12-11 UTC · Read-only synthetic materials-hold scenario
- Reviewed and integrated `bb7ea2d6be07aaee04cb80168a2b9dafaba1b0c6` into `kronix-v2`. Endpoint runs baseline and hypothetical plans from one cloned revision; writes no commands, actual state or audit. DEMO 120006 was deferred from bay 2, days [8, 10), with all other placements unchanged in the fixture. The independent checker validated both plans and their complete placement differences, with workspace and plan equality before and after restart checked in HTTP tests.
- [Checkpoint CI](https://github.com/manavc9/Kronix/actions/runs/48715855998) job steps report cargo test/build and HTTP smoke passed. Integrated-head confirmation remains separate.
- Limits: API-only, fictional preview, hold spans the planning horizon because release time is not modeled. No forecast, authorization, or new capacity model. Next: verify integrated CI, then surface this verified scenario in the local scheduler UI without exposing new write actions.

- Integrated KRX-003 head `8af17bc` passed [its own CI](https://github.com/manavc9/Kronix/actions/runs/48716003552).

## KRX-004 · 2026-12-11 UTC · Materials-hold preview in scheduler UI
- Integrated `714f69b3970a01a6e2684899fec910f1ffd01074`. Eligible scheduler visits can preview baseline vs held placements and deferral reason via GET, with no scenario writes. UI discards stale and failed responses and labels the planning-horizon assumption.
- Independently reviewed UI and browser regression. [Checkpoint CI](https://github.com/manavc9/Kronix/actions/runs/48766649299) job passed cargo test (ChromeDriver required by the test in GitHub Actions), build and HTTP smoke. Chrome test covers actual GET/placements, eligibility/role, stale revision and HTTP error handling. Exact integrated CI remains a separate check. No main, deployment or authorized-role model changes.
- Next: verify the integrated commit's CI; then choose the smallest lifecycle workflow improvement or browser multi-role proof. Do not call the preview production-ready.

- Integrated KRX-004 head `154bd7b` passed [CI 48767026939](https://github.com/manavc9/Kronix/actions/runs/48767026939).

## KRX-005 · 2026-12-11 UTC · Two-tab readiness and stale-write regression
- Reviewed and fast-forwarded `kronix-v2` to `387d1d2ed00221e6fbdf8e7eb2c2244111d49a3c`. Only test code changed. CSR confirmed materials for fictional DEMO 120024; the scheduler tab observed the newer revision through polling without reload, displayed the ready option, and opened the hold preview. A stale note did not change state or audit.
- Independently inspected the assertions and [CI job 48785300760](https://github.com/manavc9/Kronix/actions/runs/48785300760) steps: cargo test, cargo build and HTTP smoke passed. Exact integrated-head result is tracked separately. Local synthetic, two tabs in one Chrome profile; authenticated roles, other browsers and cross-device behavior still unverified.
- Next: verify exact integrated CI and prepare the next bounded lifecycle slice with explicit state and rejection evidence. No main change or deployment.

- Integrated KRX-005 head `63a8094` passed [CI 48785583350](https://github.com/manavc9/Kronix/actions/runs/48785583350).

## KRX-006 · 2026-12-11 UTC · Post-repair lifecycle
- Integrated `34088feeaba2e49d7ed57536ef7e1f2818c10d9d`. On fictional DEMO 120001, the existing path Repair → Quality → Disposition → Closed released one bay while preserving other fixed placements. Quality and Disposition now explain the real preview stage rather than implying unfinished pre-repair work. Closing removes the visit from the active plan but retains its audit. Wrong-role and repeated close requests left the full workspace unchanged.
- Independently reviewed domain/planner changes and full HTTP assertions. [Checkpoint CI job](https://github.com/manavc9/Kronix/actions/runs/48806667517) passed cargo test/build/smoke. Exact integrated head still needs verification. This checks synthetic lifecycle state, not physical QA sign-off, shipment, or authentication.
- Next: confirm integrated CI. Moving beyond stage labels into authenticated release or a jointly redesigned data model needs an explicit architecture decision; otherwise choose a bounded read-only evidence/decision slice.

- Integrated KRX-006 head `b4c334a` passed [CI 48807088783](https://github.com/manavc9/Kronix/actions/runs/48807088783).

## KRX-007 · 2026-12-11 UTC · Visit decision evidence
- Integrated `8ae0ac1d40f20dea11eb538ed59243b47f051dca`. The read-only detail pane displays current stage/readiness and up to eight recent recorded audit actions (revision, demo role, action and time). It does not show historical field values or individual actors because the records lack them.
- [Checkpoint CI job](https://github.com/manavc9/Kronix/actions/runs/48828212090) passed cargo test, build and HTTP smoke. Served Chrome regression exercises the empty list, a CSR material confirmation, and the automatic scheduler update whose audit fields match the persisted event. Chrome startup required more time on a prior run. Integrated-head confirmation remains separate.
- No main change or deployment. Next: verify integrated CI and assess the next bounded workflow against existing domain rules.

- Integrated KRX-007 head `48e525b` passed [CI 48828552632](https://github.com/manavc9/Kronix/actions/runs/48828552632): Rust tests (including Chrome), build and HTTP smoke.

## KRX-008 · 2026-12-11 UTC · Read-only crew disruption impact
- Integrated `62f419be213d1dc034ecf0bf65e80873c920989f`. Scheduling now compares ordinary placements with a hypothetical one-crew reduction across the existing 60-day model. Displays all changed repair slots and available deferral reasons; cannot reduce staffing below the existing fixed workload. No changes to actual visits, audit, or ordinary plan.
- Independently reviewed the snapshot-only GET, fixed-occupancy constraint, and browser assertions. Fictional Thornfield went from three crews to two, changing six future placements while both active repairs retained their bays and dates. Browser regression validates both plans and each displayed difference, repeatability, stale and failed responses, and unchanged workspace and ordinary plan. [Branch CI](https://github.com/manavc9/Kronix/actions/runs/48850576139) passed Rust tests, required browser and 15 validator checks, build, and HTTP smoke. Exact integrated-head CI pending.
- Limits: constant facility capacity across the horizon; no shift-level availability or trade qualifications. No main change or deployment. Next: verify integrated CI and advance the next bounded scheduler decision workflow.

- Integrated KRX-008 head `80603f6` passed [CI 48850862038](https://github.com/manavc9/Kronix/actions/runs/48850862038): Rust tests (including Chrome), build and HTTP smoke.

## KRX-009 · 2026-12-11 UTC · Next-bay priority decision
- Integrated `6f09bccca0fa635d76eb0e2fd45c10eb49af252e`. The existing priority preview now tells whether the selected car moves to first among future repairs, was already first, or the request could not be honored. It displays all affected future placements, including bay-only moves, while separating estimated ship-ready days from repair dates.
- Independently reviewed revision and outstanding-request guards, placement comparison, and served Chrome assertions. Fictional DEMO 120008 changed from bay 1 [2, 6) to bay 3 [0, 4); four other visits changed and active occupancy did not. An invalid selection visibly cleared the previous result and the actual workspace and ordinary plan were unchanged. [Branch CI](https://github.com/manavc9/Kronix/actions/runs/48872149908) passed Rust tests, browser/validator tests, build and HTTP smoke. Integrated-head CI to verify separately.
- Limits: no new solver, forecast, write action or real commitment. The fixture covers the invalid selection, not a valid selection whose request could not be honored. No main change or deployment. Next: verify integrated CI, then strengthen end-to-end decision proof or address a material acceptance gap within authorized scope.

- Integrated KRX-009 head `298125f` passed [CI 48872451481](https://github.com/manavc9/Kronix/actions/runs/48872451481): Rust tests (including Chrome), build and HTTP smoke.

## KRX-010 · 2026-12-11 UTC · Copyable next-bay decision brief
- Integrated `371c94c92d76be524a95255a651aebb0f541e6ec`. For an honored, current priority preview, a read-only text field captures facility, workspace revision, day-zero date, ordering rule, selected car, outcome and the same selected/affected repair placements as the visible table. No saved plan, audit or workspace change.
- Independently inspected the shared rows, readiness/revision guards and actual Chrome assertions. [Branch CI](https://github.com/manavc9/Kronix/actions/runs/48892286954) passed browser/validator tests, Rust build and HTTP smoke. Test compares the brief with returned plans, selects full text and confirms no brief when cleared, stale, rejected or unhonored (fault-injected). It does not test system clipboard transfer. Exact integrated-head CI pending.
- No new data model, solver, dispatch action or deployment; main unchanged. Next: verify integrated CI, then run a synthetic end-to-end acceptance sequence that tests a scheduler decision across an upstream readiness change rather than adding another preview control.

- Integrated KRX-010 head `6830213` passed [CI 48892524263](https://github.com/manavc9/Kronix/actions/runs/48892524263): Rust tests (including Chrome), build and HTTP smoke. Text selection is verified; OS clipboard transfer is not.

## KRX-011 · 2026-12-11 UTC · Cross-role next-bay decision regression
- Integrated `ff712688de7fbad1d9a999970c274149d71e34a6` (tests only). In fictional Harwick, a scheduler preview for 120026 at revision 1 lost its brief without reload when CSR confirmed materials on 120024. Its rerun at revision 2 included 120024 in bay 1 [8, 10). Browser text matches both returned plans; a reconstructed workspace shows the CSR event is the sole change and the Rust integration check proves persistence across restart.
- In a separate actual planner unit test, an active repair occupies the single bay on [0, 58). A confirmed-ready priority visit needing three days is deferred, forced_applied is false, and a two-day visit occupies [58, 60). This refusal was tested at planner level, not served UI.
- Independently inspected pinned tests and [branch CI](https://github.com/manavc9/Kronix/actions/runs/48893370191): browser/validator tests, cargo build and HTTP smoke passed. Exact integrated-head CI pending. Demo roles, one Chrome profile and simulated data only; no main change or deployment. Next: verify integrated CI and map coverage to the approved rebuild plan, then choose the highest-value eligible gap.

- Integrated KRX-011 head `7f871f0` passed [CI 48893609943](https://github.com/manavc9/Kronix/actions/runs/48893609943): Rust tests (including Chrome), build and HTTP smoke.

## KRX-012 · 2026-12-12 UTC · Legacy acceptance map and shop-duration impact
- Integrated `599f2a24b840c2b074951742f2ccf7772c239b38`. [Acceptance map](https://github.com/manavc9/Kronix/blob/599f2a24b840c2b074951742f2ccf7772c239b38/v2/WORKFLOW-ACCEPTANCE.md) separates source-inspected legacy behavior from verified, partial, and absent v2 workflows. First and returning visit intake is the next uncovered workflow; proposed first arrival, duplicate open visit, and return-after-close cases do not authorize a new identity schema or migration.
- Scheduler now displays which active repairs and modeled remaining days were used. In served Chrome, Shop revised fictional 120019 from two to nine days in the same bay. The previous scheduler brief cleared without reload; the rerun showed another visit move to a different bay and later start. Assertions verified the sole update/audit event and fixed bay in both plans.
- Independently inspected the map, UI change and tests. [Branch CI](https://github.com/manavc9/Kronix/actions/runs/48908051829) passed Rust tests (including Chrome), build and HTTP smoke. Exact integrated-head CI pending. No main change or deployment. Next: verify integrated CI; assess whether first/return intake is safely separable from the material identity/model decision before implementation.

- Integrated KRX-012 head `c1725ca` passed [CI 48908266341](https://github.com/manavc9/Kronix/actions/runs/48908266341): Rust tests (including Chrome), build and HTTP smoke.

## KRX-013 · 2026-12-12 UTC · Intake contract and seeded-readiness test
- Integrated `f55db173a60edf2f6000569cdfcf59b0c2e1643c` (docs and tests only). [Proposed intake contract](https://github.com/manavc9/Kronix/blob/f55db173a60edf2f6000569cdfcf59b0c2e1643c/v2/INTAKE-CONTRACT.md) separates a narrow fictional label/visit design from durable normalized identity; specifies first arrival, duplicates across facilities, return after closure, stale retries, and unknown readiness. New write path, canonical identity, replay receipts and authority are not implemented or approved.
- Independently reviewed the seeded HTTP intake test. Pending approval denied advance and unknown materials denied repair start; allowed commands incremented the expected versions, a replay did not change state, and confirmed gates made seeded DEMO 120016 eligible for scheduling. [Branch CI](https://github.com/manavc9/Kronix/actions/runs/48920857018) passed tests, build and HTTP smoke; exact integration-head CI follows separately. Main untouched.

- Integrated KRX-013 head `3a4cf80` passed [CI 48921021306](https://github.com/manavc9/Kronix/actions/runs/48921021306): Rust tests (including Chrome), build and HTTP smoke. Intake creation remains a proposal.

## KRX-014 · 2026-12-12 UTC · Buffered manual next-bay replay
- Integrated `ee1a3fdd9923244fa0d88aa3005538ad64e7a650`. [Replay](https://github.com/manavc9/Kronix/blob/ee1a3fdd9923244fa0d88aa3005538ad64e7a650/v2/BUFFERED-DISPATCH-REPLAY.md) ran through the scheduler HTTP entry point and independently validated both plans. On one fictional Thornfield snapshot, the hand-authored manual sheet and planner chose DEMO 120005 first, bay 3 on day 0. Planner began four of five future repairs earlier and used different bays for two. The manual board kept one spare bay and one clear turnaround day; earlier starts do not prove a better response to disruption.
- With a two-day ship-ready allowance, both plans met two of five commitments with three unplaced; the two placed commitments both missed at four days. Actual shipping and planner time were not measured. No workspace mutation, main change or deployment. [Branch CI](https://github.com/manavc9/Kronix/actions/runs/48932751560) passed tests, build and HTTP smoke; exact integrated-head CI pending. Next: verify integrated CI and compare both policies under the same bounded disruption before interpreting the value of the buffer.

- Integrated KRX-014 head `5e03d8f` passed [CI 48932916457](https://github.com/manavc9/Kronix/actions/runs/48932916457): Rust tests (including browser and replay), build and HTTP smoke.

## KRX-015 · 2026-12-12 UTC · Matched materials-hold replay
- Integrated `3a54ecb6f42d8125c240467b08e292e121033128`. On the same fictional snapshot, both policies held the common first repair and preserved two active repairs. Relative to each policy's baseline, manual recovery kept all four other starts and bays; the planner advanced all four and changed three bays. Both fell from two to one modeled on-time commitment out of five. Manual stability is due to its retain-bookings rule, not proof of a buffer benefit; cancellation freed capacity in this case. Actual shipping and human time were unmeasured.
- Independently reviewed all four plan validations and [branch CI](https://github.com/manavc9/Kronix/actions/runs/48964806094) (tests/build/HTTP passed). [Rules/results](https://github.com/manavc9/Kronix/blob/3a54ecb6f42d8125c240467b08e292e121033128/v2/BUFFERED-DISPATCH-REPLAY.md#krx-015--matched-materials-hold). No workspace or main change, no production deployment; exact integrated-head CI pending. Next: verify CI and distinguish comparison evidence from a decision to change the solver.

- Integrated KRX-015 head `7a61e39` passed [CI 48964979923](https://github.com/manavc9/Kronix/actions/runs/48964979923): browser and replay tests, build and HTTP smoke.

## KRX-016 · 2026-12-12 UTC · First and returning synthetic visits
- Integrated `ba6e34a8e1fc8e5e52dd85ec2bcb9294d5e78fb9`. Existing CSR demo workstation records first and returning visits using exact fictional labels and explicit modeled duration. Each arrives with unknown readiness, no bay, no commitment and a fresh ID. Cross-facility open duplicates, stale submissions and wrong demo role are rejected without mutation. Existing snapshot persists the visit and its one audit event before publishing. No change to persisted layout, identity architecture or real permissions.
- Independently reviewed mutation and source assertions. Chrome recorded DEMO 900001 in Harwick as visit 55 and then in Thornfield as visit 56 after closure; the old history was preserved, neither arrival scheduled, and concurrent same-revision intake committed once. Restart was covered by the HTTP integration. [Branch CI](https://github.com/manavc9/Kronix/actions/runs/48976216510) passed tests, build and HTTP smoke. Integrated-head CI pending. Scope: loopback-only synthetic preview; no durable identity, aliases, authenticated authorization, or replay receipts. Main untouched.

- Integrated KRX-016 head `073e952` passed [CI 48976438272](https://github.com/manavc9/Kronix/actions/runs/48976438272): Rust tests (including Chrome), build and HTTP smoke.

## KRX-017 · 2026-12-12 UTC · Returning-car visit history
- Integrated `d1401ddc72f0533f82485128111992a56612b577`. Visit details can show previous closed visits with the exact same fictional car label, using the existing local workspace only. The read-only section separates historical facility, visit ID, recorded commitment and audit from the current visit’s gates, version and audit. No API or permission change.
- Independently reviewed rendering and [branch CI](https://github.com/manavc9/Kronix/actions/runs/48987161432). Chrome showed new Thornfield visit 56 with unknown gates and its intake action, while prior Harwick visit 55 retained the old commitment and 14 actions. Expanding history generated no write and did not change workspace. Branch tests/build/HTTP smoke passed; exact integrated CI is pending. Demo audit roles are not authenticated; recorded commitment is not shipment. Main untouched.

- Integrated KRX-017 head `7b63562` passed [CI 48987350118](https://github.com/manavc9/Kronix/actions/runs/48987350118): Rust tests (including Chrome), build and HTTP smoke.

## KRX-018 · 2026-12-12 UTC · CSR follow-up queue
- Integrated `c2a39cbba861c0fed4bc1e21c38e312912e2f304`. Customer service now sees distinct gate follow-up, CSR workflow, shop workflow, and post-repair groups, with facility, revision, and recorded demo age. Existing visit controls remain available. No new API, write action, clock, or source of truth.
- Independently reviewed UI and [branch CI](https://github.com/manavc9/Kronix/actions/runs/48999708319). Chrome verified DEMO 120024 moved from materials follow-up to ready after exactly one permitted update and audit action, distinguished combined gates, cleaning and quality, and excluded closed visits. Branch tests, build and HTTP smoke passed. Exact integrated CI is pending; main unchanged. Next: verify integrated CI and address the highest-value remaining operator workflow.

- Integrated KRX-018 head `4585c7c` passed [CI 48999933462](https://github.com/manavc9/Kronix/actions/runs/48999933462): Rust tests (including Chrome), build and HTTP smoke.

## KRX-019 · 2026-12-12 UTC · Manager facility commitments
- Integrated `318ca0f8109d6b793b88c29297ec2775b6bd1dac`. The read-only Control tower counts every recorded dated visit once against the baseline at the same revision and surfaces no-slot reasons where known. Rows distinguish stage, modeled placement and ship-ready estimate; unplaced includes any recorded dated visits without a baseline slot, including historical closed visits, not a claim of missed real shipments.
- Independently reviewed rendering and [branch CI](https://github.com/manavc9/Kronix/actions/runs/49011939430). Chrome compared each Harwick row and total with the served snapshot: six dated visits, one modeled on time, one modeled late, four unplaced. Simulated stale/failed responses removed the counts and refresh restored them. Only local GETs; no mutation. Branch tests/build/HTTP smoke passed; exact integrated CI pending. Main untouched; no real-time shipment, deployment or API change.

- Integrated KRX-019 head `fa8b2c9` passed [CI 49012128496](https://github.com/manavc9/Kronix/actions/runs/49012128496): browser tests, Rust build and HTTP smoke.

## KRX-020 · 2026-12-12 UTC · Materials-hold placement and commitment tradeoff
- Integrated `5eeb771b59bb1cb2f3f0b108f7b8fcbb682ac1a3`. The scheduler’s existing read-only hold preview now classifies changed starts, bay-only moves, newly placed and newly unplaced visits. It scores both plans against the same dated denominator, including unplaced work, and labels the existing two-day ship-ready assumption. No solver, API or state change.
- Independently inspected rendering and [branch CI](https://github.com/manavc9/Kronix/actions/runs/49024309989). Served Chrome matched each display against actual plans: hold 120008 kept 2/5 modeled on-time commitments despite multiple movements; hold 120005 reduced 2/5 to 1/5. The browser check has its own revision and must not be conflated with the untouched manual replay fixture. Fixed occupancy, ordinary plan and workspace remained unchanged. Both fixtures had zero newly placed visits. Tests/build/HTTP smoke passed on the branch; integrated CI pending. No actual shipments or measured planner time. Main unchanged.

- Integrated KRX-020 head `3099d63` passed [CI 49025010758](https://github.com/manavc9/Kronix/actions/runs/49025010758): tests, Rust build and HTTP smoke.

## KRX-021 · 2026-12-12 UTC · Recovering without moving existing bookings
- Integrated `3126006df7a53ab020caf96927b1500cf6506f61`. [Synthetic replay](https://github.com/manavc9/Kronix/blob/3126006df7a53ab020caf96927b1500cf6506f61/v2/BUFFERED-DISPATCH-REPLAY.md#krx-021--recovery-with-a-fragmented-repair-horizon) compares served greedy recovery with an offline retain-and-fill policy against the same initial plan. Control matched; both holds kept active occupancy unchanged and passed the independent validator. Workspace and ordinary plan reread unchanged.
- Under hold 3, retaining bookings leaves no contiguous 20-day slot, placing one of two ready repairs vs two for greedy. At repair end +2 days, modeled on-time was 1/4 vs 3/4; at +4, 0/4 vs 1/4. Hold 4 tied at two ready repairs placed and 3/4 (+2) or 1/4 (+4). This is one deliberately tight fixture, not an operational cost or shipment measurement. No served solver change.
- Verified [branch CI](https://github.com/manavc9/Kronix/actions/runs/49036270825/job/150831747943) checked out the reviewed SHA and reproduced scores; tests, build, and HTTP smoke passed. Integrated CI pending; main untouched. Next: validate integrated CI and review how to present stability-versus-coverage tradeoffs without changing the served policy.

- Integrated KRX-021 head `03b1b045` passed [CI 49036493299](https://github.com/manavc9/Kronix/actions/runs/49036493299): tests, build and smoke.

## KRX-022 · 2026-12-12 UTC · Estimate is not readiness
- Integrated `c319e9e74457771fa25e83ae56ed1f1f5f4f31c2`. Loopback HTTP and an independent validator confirmed that unconfirmed materials keep the candidate out of the schedule with either a one- or four-day estimate. Active A and ready B retained their intervals; B kept its modeled date. Priority/start attempts were rejected with no effect. In the one-day fixture, a single CSR confirmation placed C after B at revision 1; stale replay added no audit entry. Four days was a separate fixture, not a supported pre-repair edit. No served planner changes.
- Updated the [acceptance map](https://github.com/manavc9/Kronix/blob/c319e9e74457771fa25e83ae56ed1f1f5f4f31c2/v2/WORKFLOW-ACCEPTANCE.md) without replacing the historical inventory; first/return intake and history use existing evidence. No provisional capacity display, authentic role proof, or actual departures. Reviewed exact source and [feature CI 49036896673](https://github.com/manavc9/Kronix/actions/runs/49036896673/job/150833785926). Exact integrated CI pending; main untouched.

- Integrated KRX-022 head `576c268` passed [CI 49037073955](https://github.com/manavc9/Kronix/actions/runs/49037073955): tests, build and smoke.

## KRX-023 · 2026-12-13 UTC · Provisional repair demand
- Integrated `07ab9f9eb4e9a8cafe34b78e948974bd5c7f195d`. Scheduling lists pre-repair visits not confirmed ready, with their rough duration and readiness blocker, scoped to the current facility and workspace revision. The list reserves no resources, offers no actions, and excludes dispatch-ready, active, post-repair and closed visits. No scheduling policy, API, or schema changed.
- Independently inspected UI and [branch CI](https://github.com/manavc9/Kronix/actions/runs/49047617696/job/150868731287). Chrome verified Harwick DEMO 120024 appeared with an estimated two days and pending materials, then left the list and received bay 2 days [8, 10) after CSR confirmed materials in a second tab. Active and already-ready dated placements matched before and after; the provisional display generated no write. Results are fictional, not booked capacity, time saved, or actual shipments. Exact integrated CI pending; main untouched.

- Integrated KRX-023 head `f2626c5` passed [CI 49047807793](https://github.com/manavc9/Kronix/actions/runs/49047807793): tests, build and smoke.

## KRX-024 · 2026-12-13 UTC · One continuous operator journey
- Integrated `43665427d39bea8aadbc1afe5228300106215bcb`. The [fresh local walkthrough](https://github.com/manavc9/Kronix/blob/43665427d39bea8aadbc1afe5228300106215bcb/v2/README.md#follow-one-fictional-arrival-through-closure) describes one fictional arrival from provisional demand through gates, scheduling, actual repair, closure and return.
- Independently reviewed source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49058533694/job/150904372655). Chrome followed Harwick 55 until closed, with one version/revision increment and one audit action per accepted command, no pre-readiness slot, and no effects from premature advancement or refused starts. Bay 3 was occupied and then released. Return 56 began fresh in Thornfield and retained read-only history for 55 (14 actions). The HTTP workspace and Harwick plan matched after SQLite restart. Audit retains stage actions, not individual before/after stage values. No real identity, actual departure, deployment, or runtime change. Integrated CI pending; main untouched.

- Integrated KRX-024 head `92e2c5b` passed [CI 49058701304](https://github.com/manavc9/Kronix/actions/runs/49058701304): tests, build and smoke.

## KRX-025 · 2026-12-13 UTC · Deterministic scale replay
- Integrated `20d98eebbc65a50022d57f1f403e435c44b62483`. An independent validator checked repeated ordinary loopback scheduling GETs with 50, 200 and 500 fictional visits, all due day 7 with insufficient planned capacity. Fixed repairs, placed ready, materials blocked and deferred ready reconciled to 5/15/20/10, 20/60/80/40 and 50/150/200/100, respectively. Three same-input requests per size yielded identical plans; fixed occupancy, readiness, crew and bay limits held and no workspace write occurred.
- Reviewed exact source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49068297121/job/150935696508). Sequential loopback plus decode samples were 5.44–5.84, 8.33–8.62 and 15.59–15.74 ms on one CI runner. No timing gate, browser scale, load/concurrency claim, planner effort or shipment evidence. Test-only change; integrated CI pending; main untouched.

- Integrated KRX-025 head `270c0be` passed [CI 49068458038](https://github.com/manavc9/Kronix/actions/runs/49068458038): tests, build and smoke.

## KRX-026 · 2026-12-13 UTC · Start built preview without a checkout
- Integrated `83f5060640e30f04657b5f722187e6537441d003`. [Branch CI](https://github.com/manavc9/Kronix/actions/runs/49100016584/job/151035745825) copied the Linux debug executable into a temporary folder, started it from an empty working directory with explicit local SQLite state, and verified the sole TCP listener was 127.0.0.1:8080. Embedded HTML matched source; the scheduler preview was read-only. After one explicit demo gate change, restart returned the same full workspace and plan. The empty directory stayed empty.
- The existing Ubuntu CI job now exercises this stronger smoke test; no permission, runner, dependency, application, or deployment changes. [Private local instructions](https://github.com/manavc9/Kronix/blob/83f5060640e30f04657b5f722187e6537441d003/v2/README.md#run-the-built-preview-outside-the-checkout-on-linux). Windows and Linux cross-distribution portability not verified; no artifact published. Exact integrated CI pending; main untouched.

- Integrated KRX-026 head `a0fe9e3` passed [CI 49100233687](https://github.com/manavc9/Kronix/actions/runs/49100233687): tests, build, standalone Linux smoke.

## KRX-027 · 2026-12-13 UTC · Restore a cleanly stopped local demo
- Integrated `e719a3c8d7c7e4b5d587643d603dab5f57b02a6b`. Independently reviewed [feature CI](https://github.com/manavc9/Kronix/actions/runs/49110841916/job/151069986232) and test source: a cleanly stopped synthetic SQLite snapshot restored the exact revision-1 workspace, audit and ordinary plan; the original kept its distinct revision-2 workspace and plan. The confirmed demo car remained in the restored plan but not in the newer original plan after a materials hold. Temporary files only.
- [Local recovery walkthrough](https://github.com/manavc9/Kronix/blob/e719a3c8d7c7e4b5d587643d603dab5f57b02a6b/v2/README.md#back-up-and-restore-a-stopped-linux-demo) verified on same-host Linux. No runtime, schema, runner or permission changes. Live copies, Windows, and production recovery remain unverified. Integrated CI pending; main untouched.

- Integrated KRX-027 head `9864a86` passed [CI 49111035739](https://github.com/manavc9/Kronix/actions/runs/49111035739): tests, build and stopped-demo restore.

## KRX-028 · 2026-12-13 UTC · Reconcile fictional legacy work orders offline
- Integrated `974464ddbe90c999f8af3f1a069633293f34ca82`. The release-gap assessment identified read-only import reconciliation as a testable next step before choosing identity or storage. An offline script classified all seven fictional rows: three candidate visits (first open, separate closed and returning visits) and four for review (cross-facility open conflict and ambiguous labels). A return needed linked, earlier closure evidence; missing approval and materials remained unknown. No destination IDs or writes.
- Exact [feature CI](https://github.com/manavc9/Kronix/actions/runs/49111409978/job/151071804372) confirmed byte-identical reruns, order independence, duplicate-ID and chronology holds, and unchanged fixture, workspace, audit and ordinary plan. Only test files changed. CLI is fixed to a bundled synthetic fixture, not a general importer or schema validation. Real identity, source completeness and production migration remain open. Windows still unverified; no authorized Windows host found in read-only environment inventory. Integrated CI pending; main untouched.

- Integrated KRX-028 head `fe26aa6` passed [CI 49111597363](https://github.com/manavc9/Kronix/actions/runs/49111597363): tests, build and Linux smoke.

## KRX-029 · 2026-12-13 UTC · Bounded replay with at most one move
- Integrated `0288cd32f545ac7d9300804b85e729b48b13a03c`. Offline only: the comparison tries a single changed placement suggested by the regular planner, retains other bookings and accepts a move only if it improves coverage or modeled date counts without worsening the other measures. In hold 3, moving one booking opened a 20-day slot and matched greedy (1/4 to 3/4 modeled on time at +2; 0/4 to 1/4 at +4 versus retaining every booking). No move on the unchanged control or hold 4. Fixed occupancy unchanged; all four dates counted including unplaced.
- Independently reviewed exact source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49123820334/job/151110931528). This one-bay example does not test a case in which greedy moves multiple surviving bookings; operational cost and actual shipments unmeasured. No change to the served planner. Integrated CI pending; main untouched.

- Integrated KRX-029 head `6dfd5fd` passed [CI 49124062902](https://github.com/manavc9/Kronix/actions/runs/49124062902): tests, build and Linux smoke.

## KRX-030 · 2026-12-13 UTC · Multi-bay stability replay
- Integrated `3abb4f92daf5fab61c0f1a01642980d22a8178dd`. In the unchanged-seed Thornfield hold of visit 5, the full greedy replan moved four surviving start dates (three also switched bays); retain-and-fill and the one-move policy moved none. Each kept two active repairs fixed, placed four ready repairs, and accounted for twelve blocked visits. All three had 1/5 modeled on time with +2 days and 0/5 with +4; unplaced commitments remained in the denominator.
- Independently reviewed exact source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49136427870/job/151151143294). This complements the fragmented one-bay fixture in which a move helped. No served behavior changed and no real disruption costs, shipment results, or scheduler workload were measured. Integrated CI pending; main untouched.

- Integrated KRX-030 head `5733b42` passed [CI 49136639180](https://github.com/manavc9/Kronix/actions/runs/49136639180): tests, build and Linux smoke.

## KRX-031 · 2026-12-13 UTC · Quality stage is not a recorded inspection result
- Integrated `0be099dd805f925b6950b3c47ff4d95762576f89`. [Served regression and acceptance map](https://github.com/manavc9/Kronix/blob/0be099dd805f925b6950b3c47ff4d95762576f89/v2/WORKFLOW-ACCEPTANCE.md#krx-031--pending-quality-and-unsuccessful-inspection) distinguish release of the repair bay from a recorded inspection. The test confirms an old completion command cannot advance the newer visit; a pending Quality visit cannot be prioritized, restarted, edited as active repair, or directly closed by CSR. Rejecting those actions leaves the workspace, audit and ordinary plan unchanged.
- The demo has no failed inspection or rework outcome, and a fresh Shop advance still reaches Disposition without pass evidence. This is a production workflow/authority gap, not protection against a failed inspection. No change to runtime, roles or schema. Exact [feature CI](https://github.com/manavc9/Kronix/actions/runs/49148979043) passed; integrated CI pending; main untouched.

- Integrated KRX-031 head `ed3b201` passed [CI 49149194992](https://github.com/manavc9/Kronix/actions/runs/49149194992): tests, build and Linux smoke.

## KRX-032 · 2026-12-13 UTC · Quality and rework acceptance proposal
- Integrated the [docs-only proposal](https://github.com/manavc9/Kronix/blob/a5606b014c9095c36b71dd461b845e438d67abc1/v2/QUALITY-REWORK-PROPOSAL.md). It recommends keeping rework on the original visit. Failure would block disposition and closure; a capacity-checked start can occupy a bay, and rework completion alone does not clear the hold. Six acceptance cases require current, linked inspection evidence with preserved history. Authenticated quality authority, durable representation, and execution are not approved or implemented.
- Reviewed exact source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49162030769/job/151232935349). CI exercised the existing preview, not the proposed workflow. Exact integrated CI pending; main untouched.

- Integrated KRX-032 head `d535ca3` passed [CI 49174717075](https://github.com/manavc9/Kronix/actions/runs/49174717075) for existing behavior only; docs proposal not implemented.

## KRX-033 · 2026-12-14 UTC · Current versus historical commitments
- Integrated `0778c6d81b4eef181165c2778214b1700b59398a`. The read-only manager view accounts for every dated visit at the same revision. Closed visits appear as historical with departure unverified; current Quality/Disposition visits show post-repair status instead of missing repair placement. Open pre-repair views still distinguish modeled date results and absent placement, with no change to solver or data.
- Reviewed exact diff and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49186775048/job/151312193278). Chrome reconciled five open and one closed dated Harwick visit, blocked and placed examples, and the same new visit in Quality/Disposition. Stale or failed refresh clears the figures; refreshing restores them. No state or audit write from the read-only view. Exact integrated CI pending; main untouched.

- Integrated KRX-033 head `17daf3c` passed [CI 49186991192](https://github.com/manavc9/Kronix/actions/runs/49186991192): tests, build and Linux smoke.

## KRX-034 · 2026-12-14 UTC · Private Linux preview evidence and remaining gates
- Integrated the [current evidence section](https://github.com/manavc9/Kronix/blob/bfb49a920e8ffa291ce3ebbfd0d84f83655a99b4/v2/WORKFLOW-ACCEPTANCE.md#krx-034--private-linux-synthetic-preview-evidence). It connects the arrival-to-closure/return and restart, cross-tab readiness, manager classification, and stopped backup to pinned integrated tests. It preserves each later pilot gate as open and supplies a two-case decision exercise based only on KRX-029/030. No release or user handoff.
- Documents the proposed quality case of conflict after entry to Disposition and before closure. The owner has not approved a durable quality schema or authenticated authority. Reviewed exact source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49200918986/job/151358045211), which verifies existing behavior only. Exact integrated CI pending; main untouched.

- Integrated KRX-034 head `8aa8110` passed [CI 49201143182](https://github.com/manavc9/Kronix/actions/runs/49201143182).

## KRX-035 · 2026-12-14 UTC · Quality acceptance tabletop
- Integrated `3fc5645faf5a325fb37b4ea538d25a68001a3f6e`. [Expected snapshots](https://github.com/manavc9/Kronix/blob/3fc5645faf5a325fb37b4ea538d25a68001a3f6e/v2/tests/quality_tabletop.rs) cover 17 fictional events. Rework completion does not clear a failure. A conflict after entering Disposition holds closure, preserves observations, and needs explicit resolution and a fresh linked pass. Exact [feature CI](https://github.com/manavc9/Kronix/actions/runs/49215157177/job/151403779473) ran the fixture consistency check and passed. The app still has no structured inspection result or authenticated quality authority; no workspace was opened by the tabletop. Durable evidence and authority remain owner decisions. Integrated CI pending; main unchanged.

- Integrated KRX-035 head `7b5b97a` passed [CI 49215381115](https://github.com/manavc9/Kronix/actions/runs/49215381115) for the tabletop and existing preview. The inspection safeguard is still proposed.

## KRX-036 · 2026-12-14 UTC · Shop repair starts competing for the last crew
- Integrated test source `75cc6af3592f563650997dd70fdfeda5327db0ed`. Two confirmed-ready fictional visits at current versions compete for the last crew using two separate free bays. The served HTTP test observes exactly one start, one additional audit event and one fixed placement; the independent validator checks the plan. The rejected visit still receives a capacity denial at its current version after refresh and restart. A replay of the winner's old version receives a stale-visit denial; both denials leave the workspace, audit and ordinary plan unchanged.
- Independently reviewed exact test source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49313150859/job/151735847501), which recorded visit 3 starting and visit 4 denied for capacity. Existing single-process Linux demo only; no browser-click or multi-process contention claims. No application behavior, quality policy, roles or database schema changed. Integrated CI pending; main unchanged.

- Integrated KRX-036 head `5d271d6` passed [CI 49313592408](https://github.com/manavc9/Kronix/actions/runs/49313592408).

## KRX-037 · 2026-12-14 UTC · Synthetic inspection gate
- Founder selected “Build the synthetic quality gate” on Dec. 14 (reply `Sentinel_ed44c37a1c4c81919676ad1be5434b3e` to `Sentinel_2d1a3e0dcd7881919520e248396cafe9`). Scope: original visit, fictional inspection history in the existing local demo database, demo roles only, no real data, production permissions or deployment.
- Integrated test and app source `51d2d34a9d60aa2116249a1b13f5e1bf8681718a`. A recorded current pass is required to leave Quality and to close from Disposition. A new failed or disputed inspection blocks closure; resolution leaves the visit held until a fresh pass linked to the latest entry. New entries preserve history and require the current visit version. Inspection has no effect on bay occupancy or unrelated visits.
- Independently checked source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49337750823/job/151824145865). Served Chrome covered dispute after Disposition, persistence on reload, closure denial after resolution alone, linked pass, closure, and previous-visit evidence on return. HTTP verified denied wrong-role, stale, duplicate and incorrect-link requests; SQLite restart preserved workspace. Older open Disposition without recorded evidence cannot close. No authenticated authority, physical QA, rework allocation, or deployment. Integrated CI pending; main unchanged.

- Integrated KRX-037 head `37451a3` passed [CI 49338269215](https://github.com/manavc9/Kronix/actions/runs/49338269215): tests, build and Linux smoke.

## KRX-038 · 2026-12-14 UTC · First failed inspection stays held after restart
- Integrated test source `dc1c863aabea756fc231af8fc7f7a8728e52b417` with no runtime change. Served HTTP for fictional Quality visit 14 records its first failure, restarts the local process on the same SQLite file, matches full workspace and plan, and confirms advancement remains blocked. A direct linked pass records a dispute; resolution alone leaves the hold; a fresh pass linked to resolution permits Disposition. Rejected advances do not mutate the workspace, audit, or plan; inspection actions do not change repair placements.
- Exact [feature CI](https://github.com/manavc9/Kronix/actions/runs/49338971708/job/151828555010) passed the served suite, build and Linux smoke. Browser clicking across process restart not tested. Integrated CI pending; main unchanged.

- Integrated KRX-038 head `ec30c59` passed [CI 49339415042](https://github.com/manavc9/Kronix/actions/runs/49339415042).

## KRX-039 · 2026-12-14 UTC · Explain what clears the demo inspection hold
- Integrated presentation and browser tests from `5414fc045d9e7835bee595c5d7579458080ac593`. Shop and CSR see the next action when an initial pass, explicit resolution or a fresh linked pass is needed. A current pass indicates who can advance and does not claim physical QA or departure. Past visits show evidence without current-action guidance. No workflow, permissions, or persistence logic changed.
- Reviewed exact source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49363579891/job/151917030237). Chrome exercised dispute, reload, denial, resolution, fresh pass and return; initial failure wording was not separately checked by browser. Integrated CI pending; main untouched.

- Integrated KRX-039 head `1fa92b1` passed [CI 49363947096](https://github.com/manavc9/Kronix/actions/runs/49363947096).

## KRX-040 · 2026-12-14 UTC · Reconciled synthetic preview acceptance map
- Integrated the [current evidence section](https://github.com/manavc9/Kronix/blob/5ddd629df15f804a4d6f467e612ad56534fdaf91/v2/WORKFLOW-ACCEPTANCE.md#krx-040--current-private-linux-preview-evidence). It links the last-crew race, inspection gate, first-failure restart and operator guidance to their exact passing integrated runs. Earlier descriptions are historical; Chrome reload and HTTP server restart are distinguished.
- Reviewed the docs-only change and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49388440504/job/152005762944). Production authority, physical QA and departure, rework bay scheduling, Windows and prior pilot gates remain open. No release or app changes. Integrated CI pending; main unchanged.

- Integrated KRX-040 head `ef14734` failed the manager commitment-row browser assertion in [CI 49388832540](https://github.com/manavc9/Kronix/actions/runs/49388832540/job/152007134339). The docs-only change did not alter app behavior; see the test investigation below rather than treating the original run as green.

## KRX-041 · 2026-12-14 local · Stabilize the manager browser assertion
- [Timing probe](https://github.com/manavc9/Kronix/actions/runs/49412869488) demonstrated that the test's redundant refresh could replace an observed table with a loading state before the separate row read. The original failure lacked observed revision and row diagnostics, so the precise original ordering is unconfirmed.
- Integrated test-only source `ad645a01ccbe22eff11435e27fcc40fde721a6e9`. The test now captures the Harwick revision header and rows together and asserts the exact row once the expected revision renders. Existing explicit refresh/denial tests remain; no app behavior changed. Reviewed source and [exact feature CI](https://github.com/manavc9/Kronix/actions/runs/49412885638/job/152092669815); Cargo suite, build and Linux smoke passed. Integrated CI pending; main untouched.

- Integrated KRX-041 head `a902b54` passed [CI 49413262488](https://github.com/manavc9/Kronix/actions/runs/49413262488).

## KRX-042 · 2026-12-15 UTC · Facility-local repair capacity
- Integrated served test source `df6f96de6cb0a688a4e7c1684ee7b19384685216`. Thornfield refused a current-version start when its crews were full, even though Harwick had room. The denial left both plans and all records unchanged. Harwick then started a confirmed-ready visit in a bay with the same number as an occupied Thornfield bay. Exactly one audit entry and Harwick fixed placement were added; Thornfield's placements stayed the same at the new shared revision.
- Reviewed test-only changes and [exact feature CI](https://github.com/manavc9/Kronix/actions/runs/49433353033/job/152163846079), which passed Cargo tests, build and Linux smoke. This tests capacity accounting, not data isolation or authenticated authorization; browser not exercised for this case. Integrated CI pending; main unchanged.

- Integrated KRX-042 head `f1d9590` passed [CI 49433856754](https://github.com/manavc9/Kronix/actions/runs/49433856754).

## KRX-043 · 2026-12-15 UTC · Legacy car versus visit field map
- Integrated the [source-linked map](https://github.com/manavc9/Kronix/blob/db7be41fc5ff1189f08910851446d7e0cfaf2b6e/v2/INTAKE-CONTRACT.md#legacy-identity-field-map--krx-043). Legacy car and work-order keys are distinct, and spot/activity records provide evidence without creating another visit. The legacy model does not establish unique mark/number or alias history. KRX-028 remains three fictional candidates and four reviews, not an import.
- Reviewed the docs-only change and [exact feature CI](https://github.com/manavc9/Kronix/actions/runs/49449637886/job/152219603711). Production matching, authorized sources and destination rights remain open. No real records read or imported, no schema or runtime changes. Integrated CI pending; main unchanged.

- Integrated KRX-043 head `a6fb8ad` passed [CI 49449899267](https://github.com/manavc9/Kronix/actions/runs/49449899267).

## KRX-044 · 2026-12-15 UTC · Stopped backup preserves an unresolved inspection hold
- Integrated test-only source `7711f0576b66658bfda5c0c3123541702daf91b5`. A separate copy of a stopped backup reopened at revision 2 with failed evidence F15, full audit and matching plan. The restored visit's current-version closure request was denied without mutation. The backup stayed byte-identical and the independent original retained revision 5, with resolution and linked fresh pass preserved.
- Reviewed source and [exact feature CI](https://github.com/manavc9/Kronix/actions/runs/49466197957/job/152275131293). Same-host Linux clean-stop recovery with fictional data only; no live backup, Windows recovery, runtime change or deployment. Integrated CI pending; main unchanged.

- Integrated KRX-044 head `e652b79` passed [CI 49466478492](https://github.com/manavc9/Kronix/actions/runs/49466478492).

## KRX-045 · 2026-12-15 UTC · CSR queue inspection next steps
- Integrated presentation and tests from `c1738a03079ceb3819835e9cc3eecb8d3d97ff6f`. Post-repair rows distinguish awaiting initial pass, failed or disputed hold, awaiting linked reinspection, and the next step with current clearance. Only cleared Disposition offers the demo closure cue. No app command, role, persistence or grouping changed.
- Reviewed source and [feature CI](https://github.com/manavc9/Kronix/actions/runs/49522940220/job/152466950884). A separate CSR Chrome tab polled the same stored revision and showed Shop's dispute, resolution and linked-pass updates without writing to the workspace. First-failure wording was not separately checked in Chrome. No actual QA/departure or deploy. Integrated CI pending; main untouched.

- Integrated KRX-045 head `13b2bd1` passed [CI 49523341811](https://github.com/manavc9/Kronix/actions/runs/49523341811).

## KRX-046 · 2026-12-15 UTC · Paired duration-shock scheduler replay
- Integrated [offline evaluator](https://github.com/manavc9/Kronix/blob/07d02d78dc49e1b18c55157b94d36ce0eee41770/v2/tests/duration_replay.py). On 128 identical fictional draws, C-first met 256/384 modeled commitments and B-first met 235/384; both kept one fixed active repair and counted 91 horizon overflows as misses. The trailing repair's day-59 P50/P80 is conditional on the 37/128 draws in which it finished within the horizon, not an unconditional prediction.
- Reviewed source and [exact feature CI output](https://github.com/manavc9/Kronix/actions/runs/49542953023/job/152536691469). Four hand cases matched, the independent validator checked each replay, and two CLI runs were byte-identical. Single bay and crew, fixed orders, synthetic duration probabilities and a two-day ship-ready allowance; not an operating policy, served feature, calibrated forecast or actual shipment evidence. Integrated CI pending; main unchanged.

- Integrated KRX-046 head `b10d26d` passed [CI 49543396292](https://github.com/manavc9/Kronix/actions/runs/49543396292).

## KRX-047 · 2026-12-15 UTC · Duration and promise sensitivity
- Integrated Offline replay (commit `05a35317dec287248255dd029c73468b5d516a1e`, `v2/tests/duration_replay.py`). Exact [feature CI](https://github.com/manavc9/Kronix/actions/runs/49567087432/job/152622147374) reproduced 235 versus 256 modeled commitments met out of 384 (B-first vs C-first). Shared short/long duration draws gave 268 versus 256 at this seed; the balanced four-case shared check tied. Tightening C from day 61 to day 56 gave 198 versus 128, with C unachievable even at its shortest. All overflow stays in the dated denominator; per-visit counts and conditional finish days are printed.
- Reviewed the completed branch and exact CI independently after the Codex turn reached its limit. Only offline replay and test wrapper changed, not production scheduling; assumptions are fictional, not probability calibration or evidence of shipments. Integrated CI pending; main unchanged.

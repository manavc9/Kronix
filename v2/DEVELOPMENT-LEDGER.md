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

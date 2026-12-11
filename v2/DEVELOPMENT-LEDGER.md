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

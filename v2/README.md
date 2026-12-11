# Kronix 2.0 — local engineering preview

Rust/Axum backend, browser UI, SQLite snapshot persistence. Original Flask app remains untouched. Synthetic data: 54 visits, three facilities. Requires Rust 1.85+ and Cargo. From repository root:

```sh
cd v2
cargo test
cargo run
```
Open http://127.0.0.1:8080 in two tabs, switch workstations, change a gate and observe revision polling. Set KRONIX_DB to a separate local path for a fresh workspace. Never expose this demo to a network: role selection is not authentication.

## Walkthrough
1. Customer service: select DEMO 120006, confirm materials.
2. Scheduler: compare baseline and prioritize that ready car; inspect changed dates and exceptions.
3. Shop: start a ready car in bay 3 (subject to crew capacity); report revised remaining work; rerun plan.
4. Inspect shared audit and restart to check persistence.

## Explicit limits
This is a working-source candidate, not a verified release. No credentials, company data, or vendor connections. No legacy database migration. No intake creation, detailed work orders, billing, cleaning capacity, shift calendars, trade skills, yard tracks, inspection/paint capacity, actual outbound handling or schedule apply. Day indices use a fixed demo anchor; remaining duration is manually updated, not automatically decremented. Ship-ready is a two-day assumption, not an SLA. Greedy dispatch is not optimal; no probabilistic model yet. Polling rather than push. SQLite snapshot is single-process only. Audit is not tamper-resistant. Role commands enforce workflow rules but trust the selected demo role. Do not use for real operating decisions.

## Acceptance gates before pilot
Run CI; verify two-tab synchronization, stale-command rejection, restart persistence and scheduling invariants; compare against legacy workflow inventory; implement real identity, facility authorization, PostgreSQL migrations, transactional outbox, backup/recovery, idempotency, external integration contracts, and replay tests. See ARCHITECTURE.md.

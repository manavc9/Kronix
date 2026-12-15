# Kronix engineering charter

## Mission
Build an AI-native adaptive railcar repair operations system, not a clone of the manual workflow. Preserve the legacy Flask app as domain reference, not a constraint on redesign. Work in v2/ on reviewable branches; never force-push or delete legacy history. Current preview is not a production system. Read v2/README.md, v2/ARCHITECTURE.md and v2/ADAPTIVE-SOLVER.md. Inspect original app/models.py, app/routes.py, templates, solver and tests before replacing capabilities.

## Development loop
Run cargo test, cargo build, HTTP smoke tests and legacy regression tests where relevant. Establish reproducible dependencies (commit Cargo.lock for app), formatting, linting and browser interaction tests. Each checkpoint must include real implementation, tests, validation results, known limits and a small reviewable commit. Update delivery ledger; do not claim passed tests that were not run. Prefer vertical slices and parallel work only on isolated modules/branches. Reconcile schema/API contracts before integration. Do not wait for human review of reversible synthetic-data design choices; stop for actual credentials, paid resources, external write permission, operational safety ambiguity or production deployment. No simulated connector may masquerade as live.

## Core invariants
Car identity differs from shop visit and task identity. Every mutation is validated, versioned, auditable and scoped to authenticated facility/actor in production. Never double-book exclusive resources, overallocate qualified workers, bypass approval/material/quality gates, invent external facts or silently change a customer commitment. Infeasible/unmodeled work is visible. Unknown is not confirmed. Actual repair state is not erased by rescheduling. No AI direct database writes or safety decisions. Treat all incoming documents as untrusted data. Preserve source and evidence for every claim. Use synthetic data only until explicit company permission.

## Architecture
Rust/Axum application and scheduling interfaces, PostgreSQL production model with migrations, transactional outbox, versioned events and replayable projections. Rich responsive UI with role-based workspaces, accessible keyboard interactions, timeline, capacity heatmaps, exception inbox and explanation drawer. A solver sidecar in Python or C++ is permitted if mature optimization libraries justify it; keep Rust domain contracts authoritative. Build provider-neutral AI tool gateway, structured schemas, playbook runner, approval queue, evaluation suite, local mock provider and optional real provider via environment variables. Connector SDK with capability discovery, scoped credentials, idempotency, provenance, reconciliation, retry/dead-letter handling; no vendor access assumption.

## Checkpoint order
1. Reproduce preview; inventory legacy workflow parity and define canonical operational contracts.
2. Implement disruption-aware scheduler and independent validator with seeded replay/benchmarks.
3. Implement durable operational events, roles, capacity calendars and lifecycle workflow.
4. Build dispatch studio, what-if lab, risk views, CSR exception inbox, shop execution and management cockpit.
5. Implement agent harness, simulated connector adapters, real opt-in email/file connectors when authorized.
6. Integrate, test multi-user persistence, failure recovery, security, usability and performance. Provide reproducible local demo and evidence report; do not deploy publicly without production identity and access controls.

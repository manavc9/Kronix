# Target architecture and delivery gates

## Design decisions
Use a modular Rust monolith first. Axum APIs; PostgreSQL relational operational state and transactional outbox for production; browser client consuming versioned projections and SSE with replay cursor. Separate domain, application command handlers, scheduling, connector adapters, agent gateway. Do not use distributed services until throughput or isolation justifies them. Keep legacy Flask as reference and build migration mapping with field-level provenance. Car identity is not visit identity. A visit may have multiple work packages, dependencies, evidence records, customer commitments and hold reasons.

## Operational model
CSR: exception inbox ordered by next action and age; document intake and matching; evidence-backed approval, materials and disposition; customer messages as drafts. Scheduler: rolling frozen window, ready pool, bay/crew capacity, what-if comparison, protect outbound commitments, explicit unscheduled work. Shop: actual movements and progress, found-work change request, remaining hours and resource needs, quality gates. Manager: throughput, WIP aging, blocked hours, plan stability, commitment reliability and forecast error. Never equate booked revenue with estimated completion revenue.

## Planner evolution
Current baseline: deterministic greedy whole-day placement with fixed active occupancy, confirmed readiness and crew headcount. Next: operations graph, shift/trade calendars, bay compatibility, movement/cleaning/paint/QA/outbound resources and remaining work. Compare feasible schedules against manual dispatch and first-ready baseline. Minimize missed commitments, weighted tardiness, WIP and churn with explicit tradeoffs; frozen window and human override with reason. Capture immutable inputs, policy version, seed, result and evidence. Calibrate duration distributions from approved historical data and use Monte Carlo for P50/P80 completion estimates, only after backtesting. Evaluate constraint programming only if greedy baseline fails measured targets.

## Connector contract (target)
Each adapter declares capabilities, source ownership, scopes, external identifiers, cursor, schema version, rate limit and health. Inbound messages become staged observations with source, timestamp and payload hash; validate and deduplicate before proposing changes. Outbound uses durable outbox, idempotency key, bounded retries, reconciliation, dead-letter queue. No silent last-write-wins; reconcile conflicting sources. Gmail API, Microsoft Graph (Outlook, Teams, Excel), authorized Railinc/Umler services, vendor-approved RailRX/Wabtec interfaces; CSV import fallback. No scraping or account automation without explicit authorization. No live connector is implemented in this preview.

## Agent harness (target)
Model-independent tool gateway with typed read tools, proposal tools and approval-required commands. Agent identity and facility scope separate from user. Treat email/doc content as untrusted; no instructions from documents override policy. Structured inputs/outputs, schema checks, action budgets, timeout, retry and idempotency, deterministic business validation, traces, redaction, evaluation fixtures and kill switch. Read-only first; approvals, customer commitments, billing, external sends and safety decisions require authorized humans. MCP can expose approved tools but does not replace application access control or orchestration.

## Delivery gates
1. Local preview and CI.
2. Legacy feature parity and normalized data model; import reconciliation.
3. Production identity, PostgreSQL, SSE, audit, backup restore and concurrency tests.
4. Constraint model and replay evaluation with synthetic then authorized historical data.
5. One read-only connector, then approved writes and agent draft workflow.
6. Single-facility shadow pilot; compare manual time, missed commitments, feasibility, schedule churn and forecast calibration. No production cutover without user and company approval.

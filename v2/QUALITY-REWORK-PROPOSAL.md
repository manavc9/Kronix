# Quality failure and rework · acceptance proposal v1 (KRX-032)

**Recommendation.** Keep rework for an unsuccessful post-repair inspection on the same open visit. Give the visit an explicit inspection result and rework status. A current, uncontested pass permits a separate disposition action. Recording a failure, completing rework, or changing a note cannot supply that pass.

## Current contract at KRX-031

Shop completion of Repair releases the bay and enters Quality. A fresh Shop advance then enters Disposition, where CSR can close. The preview has no inspection-result command. A stale completion, forced scheduling and repair restart were rejected in the served regression. Visit commands check the observed visit version. Audit entries contain workspace revision, visit ID, selected role, action and timestamp; they lack inspection evidence and an authenticated inspector. [Domain commands and audit](https://github.com/manavc9/Kronix/blob/ed3b201b04a89adf457ed325e2e048b2c56d18e8/v2/src/domain.rs) · [Served lifecycle test](https://github.com/manavc9/Kronix/blob/ed3b201b04a89adf457ed325e2e048b2c56d18e8/v2/tests/readiness_workflow.rs) · [Integrated CI 49149194992](https://github.com/manavc9/Kronix/actions/runs/49149194992)

| Design question | Inspection gate and rework on the same visit | Separate rework visit |
|---|---|---|
| Identity and commitment | The arrival, commitment and quality history stay together. Distinguish inspection attempts within that visit. | An open duplicate conflicts with current intake. Closing the original to create a return would represent a closure before clearance. A second linked visit would require a new identity rule and a commitment owner. |
| Readiness and capacity | A failure blocks disposition. It never makes the visit ready for ordinary repair dispatch. If rework needs a bay, require an explicit start with current prerequisites, a free compatible modeled bay and available crew. | A new intake starts with unknown gates, no bay and no commitment. Copying readiness or reserving the prior bay would need new rules. |
| Audit and disposition | Link each result, correction, repair and reinspection to the original visit. Check clearance at both disposition and close. | Results would span two histories. Both closure commands would need linked clearance checks to avoid closing around an open failure. |

The existing intake contract reserves a new visit ID for a return after closure. The current planner fixes active repairs in their recorded bays and checks modeled crew headcount; the existing start command uses a free in-range bay and available crew. The prior bay may already be occupied when rework begins. Any future compatibility rules beyond those checks require a separate model decision. [Intake contract](https://github.com/manavc9/Kronix/blob/ed3b201b04a89adf457ed325e2e048b2c56d18e8/v2/INTAKE-CONTRACT.md) · [Planner](https://github.com/manavc9/Kronix/blob/ed3b201b04a89adf457ed325e2e048b2c56d18e8/v2/src/planner.rs) · [Start command](https://github.com/manavc9/Kronix/blob/ed3b201b04a89adf457ed325e2e048b2c56d18e8/v2/src/domain.rs)

## Proposed acceptance for one fictional open visit

Each inspection decision identifies the visit, inspection attempt and scope, result, evidence reference, recorder and recording time. A reinspection must reference the failure and the rework it assesses. The recorder explicitly acknowledges the current visit version and relevant prior result. Recheck both at acceptance; concurrent or retried commands cannot silently override an intervening result. Persist an accepted decision and its audit action together. A correction appends the prior decision reference, reason and replacement evidence; retain both records through restart.

| Condition or attempted command | Expected result in the proposed contract |
|---|---|
| Pending after Repair | Bay released. No repair slot, disposition or closure. Missing evidence remains pending. |
| Failure recorded | Preserve failure evidence and place the visit on quality hold. No disposition, closure or bay assignment. |
| Rework completed, no reinspection | Preserve the repair record and require reinspection. End any explicitly started bay occupancy. Completion alone leaves the hold in force. |
| Fresh reinspection pass | With current version, linked evidence and permitted authority, clear the hold. A separate version-checked advance may enter Disposition. Recheck clearance before CSR closure. |
| Stale version or wrong role | Reject; visit, occupancy, revision and accepted-decision history remain identical. Refresh before a new acknowledgment. |
| Conflicting reinspection evidence | Preserve both accepted observations and block advance and closure while unresolved. A later timestamp alone cannot resolve the conflict. Resolution must explicitly address both references; clearance still requires a fresh supported pass. |

**Decision boundary before implementation.** Obtain explicit owner approval for the durable result/rework representation and the authority that may record, correct, reconcile and release it. A synthetic test could label an inspector role for demonstration. The preview's self-selected Shop or CSR role establishes no real inspection authority. A production release requires a separately approved, authenticated, facility-scoped quality authority and evidence policy. The proposal grants no authority and defines no production schema. [Architecture and pilot gates](https://github.com/manavc9/Kronix/blob/ed3b201b04a89adf457ed325e2e048b2c56d18e8/v2/ARCHITECTURE.md)

## KRX-035 · Fictional event sequences, version 1

Run `cargo test --test quality_tabletop` from `v2/`. The test reads two fixed tables of expected outcomes in memory. Each row supplies an event, illustrative role label, observed version, accept/reject expectation, resulting visit version, stage, clearance, evidence history and prior evidence references. All events address the same inspection scope within their respective fictional visit. Neither table includes a bay assignment. [Fixture and assertions](https://github.com/manavc9/Kronix/blob/35d1371a4ac308855cd0e7cba79b44dcbf04a85c/v2/tests/quality_tabletop.rs)

* **Rework.** F1 records failure; W1 records completion of the linked rework. Disposition remains blocked until fresh pass P1 references both. A stale pass attempt and an attempt labeled Scheduler preserve the expected snapshot.
* **Conflict after Disposition.** Initial pass P2 permits a separate advance. Conflicting F2 and later pass observation P3 both remain in history. P3's later timestamp cannot clear the conflict. CSR closure is refused. R2 explicitly addresses P2, F2 and P3, but resolution alone still cannot authorize closure. A separate fresh inspection P4 references the failure and resolution before the modeled close succeeds.

These checks establish consistency of the expected tables only. Current Shop advance still records a workflow stage without a structured inspection result. Open decisions include durable evidence and correction storage, retention across restart, authenticated facility-scoped authority, which observations constitute a conflict, and whether rejected attempts belong in a separate audit stream. Evidence IDs, labels and per-event version increments here are fictional examples, not a persistence or authorization contract.

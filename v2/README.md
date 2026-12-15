# Kronix 2.0 — local engineering preview

Rust/Axum backend, browser UI, SQLite snapshot persistence. Original Flask app remains untouched. Synthetic data: 54 visits, three facilities. Requires Rust 1.85+ and Cargo. From repository root:

```sh
cd v2
cargo test
cargo run
```
Open http://127.0.0.1:8080 in two tabs, switch workstations, change a gate and observe revision polling. Set KRONIX_DB to a separate local path for a fresh workspace. Never expose this demo to a network: role selection is not authentication.

For first and returning synthetic visits, open **Customer service → Record a demo arrival**. See the [local intake contract](INTAKE-CONTRACT.md) for inputs, defaults and retry behavior.

## Run the built preview outside the checkout on Linux

After `cargo build` in `v2/`, copy `target/debug/kronix-v2` to a private directory on the same Linux machine. The executable embeds the UI and links bundled SQLite. It can run from an empty working directory without Cargo, the source tree or separate web assets. For example, with the executable copied to `~/kronix-preview/kronix-v2`:

```sh
mkdir -p "$HOME/kronix-preview/state"
KRONIX_DB="$HOME/kronix-preview/state/demo.db" "$HOME/kronix-preview/kronix-v2"
```

The state directory must already exist and be writable. A fresh database starts with fictional visits. Open `http://127.0.0.1:8080/` locally while the process is running. Stop it with Ctrl-C and run the same command to reopen the saved workspace. Without `KRONIX_DB`, the preview uses `kronix-demo.db` in its working directory. Port 8080 must be available. The standalone smoke test exercises the Linux CI build on its build host.

### Back up and restore a stopped Linux demo

1. Finish the current command, press Ctrl-C in the preview terminal and wait for the process to exit. Use the exact database path from that run.
2. Copy the closed database to a fresh private directory. For the layout above, run:

   ```sh
   backup_dir=$(mktemp -d "$HOME/kronix-preview/backup.XXXXXX")
   cp "$HOME/kronix-preview/state/demo.db" "$backup_dir/saved.db"
   ```

3. To inspect the saved point, stop any running preview. Make a separate writable copy and start the executable against it. Keep the backup directory path for later use.

   ```sh
   restore_dir=$(mktemp -d "$HOME/kronix-preview/restored.XXXXXX")
   cp "$backup_dir/saved.db" "$restore_dir/demo.db" &&
     KRONIX_DB="$restore_dir/demo.db" "$HOME/kronix-preview/kronix-v2"
   ```

The restored workspace includes the visits and audit at the saved revision. The scheduler computes its plan from that workspace. To resume the original, stop the restored preview and relaunch with the original database path. This procedure covers one stopped Linux demo process. Live database copies, multi-process recovery, high availability, Windows, and production recovery guarantees are outside its verified scope.

## Follow one fictional arrival through closure

From `v2/`, start the demo with `KRONIX_DB=kronix-journey.db cargo run`. Use a new database filename on the first run and the same filename when restarting.

1. In Harwick, use Customer service to record arrival of **DEMO 900001** with a three-day repair estimate. Note its visit ID. In Scheduling, inspect provisional demand and compare the plan. The visit has an estimate and no repair slot.
2. For that same visit, use **Advance workflow** through Inspection and Estimate to Awaiting Approval. Save confirmed approval, then advance to Cleaning. In Shop, use **Complete current stage** to reach Ready. Check Scheduling again while materials remain unconfirmed.
3. In Customer service, save confirmed materials. Compare the Harwick plan in Scheduling. The visit leaves provisional demand and can receive a modeled repair placement.
4. In Shop, select the visit and start repair in available bay 3 on the fresh fixture. Compare the plan to see fixed occupancy. **Complete current stage** releases the bay and records Quality. Enter a new fictional evidence ID such as `DEMO-PASS-1` and select **Record pass**. Complete the stage again for Disposition, then use Customer service to advance to Closed.
5. Optionally record the same fictional label in Thornfield. Inspect the distinct new ID and the closed Harwick visit in previous-visit history. Restart the server with the same database and compare the workspace history and Harwick plan.

The role selector represents local demo roles. Closure records a workflow stage. Physical departure requires separate evidence.

## Post-repair walkthrough

In Thornfield, select DEMO 120001 on the shop floor. **Complete current stage** moves the visit from Repair to Quality and releases its repair bay. In Scheduling, run **Compare scenario** to see the visit in the quality-stage exceptions. Record a pass with a fresh fictional evidence ID, then complete the stage once more on the shop floor to move the visit to Disposition. In Customer service, **Advance workflow** closes it. The closed visit leaves the active repair plan, and its record and audit remain in the workspace.

During Quality or Disposition, Shop can record a pass, failure, dispute or resolution on the same visit. Each entry links to the displayed previous evidence ID. A failure or dispute blocks advancement and closure. To clear a hold, record a resolution and then a fresh linked pass. A contradictory observation stays in history. Inspect the history in visit details, including the previous closed visit on a return. Older snapshots without evidence begin with pending clearance on open Quality or Disposition visits.

These commands record fictional demo workflow stages and inspection observations. Quality sign-off, physical departure, and delivery require evidence beyond this preview.

## Hypothetical materials hold

In **Scheduling**, select **DEMO 120008** in Thornfield and choose **Preview materials hold**. The visit detail shows baseline and hypothetical placements, including the reason for deferral. The control appears for confirmed-ready visits. Selecting another visit or refreshing to a newer workspace revision clears the old comparison.

To inspect the same preview response directly, run the following command while the local app is running.

```sh
curl -fsS 'http://127.0.0.1:8080/api/scenarios/materials-hold?facility=Thornfield&visit_id=8' | python3 -m json.tool
```

The response contains the baseline and hypothetical plans at the same workspace revision. In the hypothetical plan, the visit’s materials gate is pending for the entire planning horizon. The changes list shows each affected visit’s bay and half-open day interval before and after the hold. A null placement means the visit has no scheduled repair slot in that plan. The ordinary plan, gate and audit remain as they were. The preview has no modeled materials release date.

## Explicit limits
This is a working-source candidate, not a verified release. No credentials, company data, or vendor connections. No legacy database migration. No production intake, detailed work orders, billing, cleaning capacity, shift calendars, trade skills, yard tracks, inspection/paint capacity, actual outbound handling or schedule apply. Day indices use a fixed demo anchor; remaining duration is manually updated, not automatically decremented. Ship-ready is a two-day assumption, not an SLA. Greedy dispatch is not optimal; no probabilistic model yet. Polling rather than push. SQLite snapshot is single-process only. Audit is not tamper-resistant. Role commands enforce workflow rules but trust the selected demo role. Do not use for real operating decisions.

## Acceptance gates before pilot
Run CI; verify two-tab synchronization, stale-command rejection, restart persistence and scheduling invariants; compare against legacy workflow inventory; implement real identity, facility authorization, PostgreSQL migrations, transactional outbox, backup/recovery, idempotency, external integration contracts, and replay tests. See ARCHITECTURE.md.

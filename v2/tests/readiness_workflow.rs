use serde_json::{json, Value};
use std::{
    fs,
    io::{BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::mpsc,
    thread,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

struct TestDir(PathBuf);

impl TestDir {
    fn new() -> Self {
        let nonce = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let path = std::env::temp_dir().join(format!("kronix-workflow-{}-{nonce}", std::process::id()));
        fs::create_dir(&path).unwrap();
        Self(path)
    }
}

impl Drop for TestDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

struct Server(Child);

impl Server {
    fn start(db: &Path) -> Self {
        let mut server = Self(Command::new(env!("CARGO_BIN_EXE_kronix-v2"))
            .env("KRONIX_DB", db)
            .stdout(Stdio::piped())
            .spawn().unwrap());
        // The preview prints this address only after binding its listener. Never
        // send commands to an unrelated preview already using the default port.
        let stdout = server.0.stdout.take().unwrap();
        let (sender, receiver) = mpsc::channel();
        thread::spawn(move || {
            let line = BufReader::new(stdout).lines().next();
            let _ = sender.send(line);
        });
        let line = receiver.recv_timeout(Duration::from_secs(10)).expect("server startup timed out");
        assert_eq!(line.expect("server exited before binding 127.0.0.1:8080").unwrap(),
                   "Kronix demo: http://127.0.0.1:8080");
        server
    }
}

impl Drop for Server {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn request(path: &str, payload: Option<&Value>, status: &str) -> String {
    let mut curl = Command::new("curl");
    curl.args(["--disable", "--silent", "--show-error", "--noproxy", "*",
               "--max-time", "5", "--write-out", "\n%{http_code}"]);
    if let Some(payload) = payload {
        curl.args(["--header", "Content-Type: application/json", "--data", &payload.to_string()]);
    }
    let output = curl.arg(format!("http://127.0.0.1:8080{path}")).output().expect("curl required");
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let response = String::from_utf8(output.stdout).unwrap();
    let (body, code) = response.rsplit_once('\n').unwrap();
    assert_eq!(code, status, "{path}: {body}");
    body.to_owned()
}

fn get(path: &str) -> Value {
    serde_json::from_str(&request(path, None, "200")).unwrap()
}

fn visit(workspace: &Value) -> &Value {
    workspace["visits"].as_array().unwrap().iter()
        .find(|v| v["car"] == "DEMO 120006").unwrap()
}

fn contains_visit(entries: &Value, id: &Value) -> bool {
    entries.as_array().unwrap().iter().any(|row| &row["visit_id"] == id)
}

#[test]
fn csr_materials_release_reaches_scheduler_and_survives_restart() {
    let dir = TestDir::new();
    let db = dir.0.join("workspace.db");
    let server = Server::start(&db);
    let workspace = "/api/workspace";
    let command = "/api/command";
    let plan = "/api/plan?facility=Thornfield";
    let initial = get(workspace);
    let car = visit(&initial);
    let id = &car["id"];
    let version = car["version"].as_u64().unwrap();
    assert_eq!(car["materials"], "pending");
    let blocked = get(plan);
    let rehearsal = Command::new("python3").args(["-B", "tests/check_reconciliation.py"])
        .current_dir(env!("CARGO_MANIFEST_DIR")).status().unwrap();
    assert!(rehearsal.success(), "fictional reconciliation rehearsal failed");
    assert_eq!(get(workspace), initial);
    assert_eq!(get(plan), blocked);
    let replay_input = dir.0.join("buffered-dispatch.json");
    let next_repair_hold = get("/api/scenarios/materials-hold?facility=Thornfield&visit_id=5");
    let replay_case = (&initial, &blocked["baseline"], &next_repair_hold);
    fs::write(&replay_input, serde_json::to_vec(&replay_case).unwrap()).unwrap();
    let replay = Command::new("python3")
        .args(["-B", "tests/buffered_dispatch_replay.py"])
        .arg(&replay_input)
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .status().expect("python3 required for buffered dispatch replay");
    assert!(replay.success(), "buffered dispatch replay failed");
    let multi_bay = Command::new("python3").args(["-B", "tests/fragmented_replay.py"])
        .arg(&replay_input).arg("--multi-bay").current_dir(env!("CARGO_MANIFEST_DIR"))
        .status().expect("python3 required for multi-bay replay");
    assert!(multi_bay.success(), "multi-bay recovery replay failed");
    assert_eq!(get(plan), blocked);
    assert_eq!(get(workspace), initial);
    assert!(contains_visit(&blocked["baseline"]["exceptions"], id));
    assert!(!contains_visit(&blocked["baseline"]["rows"], id));

    let mut update = json!({"visit_id": id, "expected_version": version, "role": "csr",
                            "action": "materials", "value": "confirmed"});
    let accepted: Value = serde_json::from_str(&request(command, Some(&update), "200")).unwrap();
    assert_eq!(visit(&accepted)["materials"], "confirmed");
    assert_eq!(visit(&accepted)["version"], version + 1);
    assert_eq!(accepted["revision"], initial["revision"].as_u64().unwrap() + 1);
    let audit = accepted["audit"].as_array().unwrap();
    assert_eq!(audit.len(), initial["audit"].as_array().unwrap().len() + 1);
    let event = audit.last().unwrap();
    assert_eq!(&event["visit_id"], id);
    assert_eq!(event["role"], "csr");
    assert_eq!(event["action"], "materials");
    assert_eq!(event["revision"], accepted["revision"]);

    update["value"] = json!("pending");
    assert!(request(command, Some(&update), "400").contains("Stale visit"));
    assert_eq!(get(workspace), accepted);
    let released = get(plan);
    assert_eq!(released["baseline"]["revision"], accepted["revision"]);
    assert!(contains_visit(&released["baseline"]["rows"], id));
    assert!(!contains_visit(&released["baseline"]["exceptions"], id));

    // Exercise the same what-if request as the scheduler workstation.
    let scenario = get(&format!("{plan}&force={id}"));
    assert_eq!(scenario["forced_applied"], true);
    let fixture = dir.0.join("scheduler-response.json");
    fs::write(&fixture, serde_json::to_vec(&(&accepted, &scenario)).unwrap()).unwrap();
    let validation = Command::new("python3")
        .args(["-B", "tests/test_plan_validator.py"])
        .arg(&fixture)
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .status()
        .expect("python3 required for the independent plan validator");
    assert!(validation.success(), "scheduler projection validation failed");

    let endpoint = "/api/scenarios/materials-hold?facility=Thornfield";
    let hold_url = format!("{endpoint}&visit_id={id}");
    let hold = get(&hold_url);
    assert_eq!(hold["baseline"], released["baseline"]);
    assert_eq!(hold["held_visit_id"], *id);
    assert_eq!(hold["facility"], "Thornfield");
    assert_eq!(get(&hold_url), hold);
    assert!(request(&format!("{endpoint}&visit_id=1"), None, "400").contains("confirmed-ready"));
    assert!(request(&format!("{endpoint}&visit_id=19"), None, "400").contains("this facility"));
    assert_eq!(get(workspace), accepted);
    assert_eq!(get(plan), released);

    let fixture = dir.0.join("materials-hold.json");
    fs::write(&fixture, serde_json::to_vec(&(&accepted, &hold)).unwrap()).unwrap();
    let validation = Command::new("python3")
        .args(["-B", "tests/check_materials_hold.py"])
        .arg(&fixture)
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .status()
        .expect("python3 required for materials hold validation");
    assert!(validation.success(), "materials hold validation failed");

    drop(server);
    let restarted = Server::start(&db);
    assert_eq!(get(workspace), accepted);
    assert_eq!(get(plan), released);

    // The browser exercise commits a second, independent synthetic visit after restart.
    let browser = Command::new("python3")
        .args(["-B", "tests/check_hold_ui.py"])
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .status()
        .expect("python3 required for scheduler UI checks");
    assert!(browser.success(), "scheduler UI check failed");
    check_seeded_intake();
    let before_restart = get(workspace);
    let harwick_plan = get("/api/plan?facility=Harwick");
    let ready_plan = get("/api/plan?facility=Thornfield&force=16");
    drop(restarted);
    let _restored = Server::start(&db);
    assert_eq!(get(workspace), before_restart);
    assert_eq!(get("/api/plan?facility=Harwick"), harwick_plan);
    assert_eq!(get("/api/plan?facility=Thornfield&force=16"), ready_plan);
    check_post_repair_lifecycle();
    // The seed persisted before any inspection has a Disposition visit with no evidence field.
    let inspected = get(workspace);
    let legacy = inspected["visits"].as_array().unwrap().iter()
        .find(|v| v["id"] == 15).unwrap();
    assert_eq!(legacy["stage"], "disposition");
    assert!(legacy.get("inspections").is_none());
    let close = json!({"visit_id": 15, "expected_version": legacy["version"], "role": "csr", "action": "advance"});
    assert!(request("/api/command", Some(&close), "400").contains("inspection pass required"));
    assert_eq!(get(workspace), inspected);
    drop(_restored);
    let reopened = Server::start(&db);
    assert_eq!(get(workspace), inspected);
    check_first_failure_restart(reopened, &db);
    replay_estimate_boundary(initial.clone(), &dir.0);
    check_last_crew_restart(&initial, &dir.0);
    replay_scale_ladder(&initial, &dir.0);
    replay_fragmented_horizon(initial, &dir.0);
}

fn check_first_failure_restart(server: Server, db: &Path) {
    let workspace = "/api/workspace";
    let plan = "/api/plan?facility=Thornfield";
    let mut state = get(workspace);
    let index = state["visits"].as_array().unwrap().iter()
        .position(|v| v["id"] == 14).unwrap();
    let visit = &state["visits"][index];
    assert_eq!(visit["stage"], "quality");
    assert!(visit["bay"].is_null() && visit.get("inspections").is_none());
    let initial_plan = get(plan);
    let mut running = Some(server);

    for (action, evidence, prior, clearance) in [
        ("inspect_fail", "F14", None, "failed"),
        ("inspect_pass", "P14", Some("F14"), "disputed"),
        ("inspect_resolve", "R14", Some("P14"), "reinspect"),
        ("inspect_pass", "P14-new", Some("R14"), "clear"),
    ] {
        let version = state["visits"][index]["version"].as_u64().unwrap();
        let cmd = json!({"visit_id": 14, "expected_version": version, "role": "shop",
            "action": action, "value": json!({"evidence": evidence, "prior": prior}).to_string()});
        let after: Value = serde_json::from_str(&request("/api/command", Some(&cmd), "200")).unwrap();
        let revision = state["revision"].as_u64().unwrap() + 1;
        state["revision"] = json!(revision);
        let visit = &mut state["visits"][index];
        visit["version"] = json!(version + 1);
        if visit.get("inspections").is_none() { visit["inspections"] = json!([]); }
        visit["inspections"].as_array_mut().unwrap().push(json!({"evidence": evidence,
            "prior": prior, "clearance": clearance, "result": action, "visit_version": version + 1}));
        let event = after["audit"].as_array().unwrap().last().unwrap();
        assert_eq!((event["visit_id"].as_u64(), event["revision"].as_u64()), (Some(14), Some(revision)));
        assert_eq!(event["role"], "shop");
        assert_eq!(event["action"], action);
        state["audit"].as_array_mut().unwrap().push(event.clone());
        assert_eq!(after, state);

        let projection = get(plan);
        assert_eq!(projection["baseline"]["rows"], initial_plan["baseline"]["rows"]);
        let advance = json!({"visit_id": 14, "expected_version": version + 1,
                             "role": "shop", "action": "advance"});
        let held = || {
            assert!(request("/api/command", Some(&advance), "400").contains("inspection pass required"));
            assert_eq!(get(workspace), state);
            assert_eq!(get(plan), projection);
        };
        if clearance != "clear" { held(); }
        if action == "inspect_fail" {
            drop(running.take().unwrap());
            running = Some(Server::start(db));
            assert_eq!(get(workspace), state);
            assert_eq!(get(plan), projection);
            held();
        }
        if clearance == "clear" {
            let advanced: Value = serde_json::from_str(&request("/api/command", Some(&advance), "200")).unwrap();
            assert_eq!(advanced["visits"][index]["stage"], "disposition");
            assert_eq!(advanced["visits"][index]["inspections"], state["visits"][index]["inspections"]);
            assert_eq!(get(plan)["baseline"]["rows"], initial_plan["baseline"]["rows"]);
        }
    }
    println!("First inspection failed: Quality stayed held across restart, direct pass and resolution; linked fresh pass permitted Disposition.");
}

fn check_post_repair_lifecycle() {
    let workspace = "/api/workspace";
    let plan = "/api/plan?facility=Thornfield";
    let mut state = get(workspace);
    let index = state["visits"].as_array().unwrap().iter()
        .position(|v| v["car"] == "DEMO 120001").unwrap();
    let initial = &state["visits"][index];
    let id = initial["id"].clone();
    let bay = initial["bay"].clone();
    assert_eq!(initial["stage"], "repair");
    assert!(bay.is_u64());
    let actuals = |projection: &Value| -> Vec<Value> {
        projection["baseline"]["rows"].as_array().unwrap().iter()
            .filter(|r| r["fixed"] == true).cloned().collect()
    };
    let fixed = actuals(&get(plan));
    assert!(fixed.iter().any(|r| r["visit_id"] == id && r["bay"] == bay));
    let other_actuals: Vec<_> = fixed.into_iter().filter(|r| r["visit_id"] != id).collect();

    for (role, stage, wrong_role, reason) in [
        ("shop", "quality", "csr", Some("Post-repair quality stage; repair bay released")),
        ("shop", "disposition", "csr", Some("Post-repair disposition; outbound movement unverified")),
        ("csr", "closed", "shop", None),
    ] {
        if stage == "disposition" || stage == "closed" {
            let observations: &[(&str, &str, &str)] = if stage == "disposition" {
                &[("inspect_pass", "initial", "clear")]
            } else {
                &[("inspect_fail", "failure", "disputed"), ("inspect_pass", "contradiction", "disputed"),
                  ("inspect_resolve", "resolution", "reinspect"), ("inspect_pass", "recheck", "clear")]
            };
            for &(action, evidence, clearance) in observations {
                let visit = &state["visits"][index];
                let version = visit["version"].as_u64().unwrap();
                let previous = visit["inspections"].as_array().and_then(|a| a.last());
                if previous.is_none_or(|e| e["clearance"] != "clear") {
                    let denied = json!({"visit_id": id, "expected_version": version, "role": role, "action": "advance"});
                    assert!(request("/api/command", Some(&denied), "400").contains("inspection pass required"));
                }
                let prior = previous.map(|e| e["evidence"].clone());
                let payload = json!({"evidence": evidence, "prior": prior});
                let mut cmd = json!({"visit_id": id, "expected_version": version, "role": "csr",
                                     "action": action, "value": payload.to_string()});
                assert!(request("/api/command", Some(&cmd), "400").contains("Action not allowed"));
                cmd["role"] = json!("shop");
                if let Some(parent) = &prior {
                    cmd["value"] = json!(json!({"evidence": evidence, "prior": null}).to_string());
                    assert!(request("/api/command", Some(&cmd), "400").contains("link the latest"));
                    cmd["value"] = json!(json!({"evidence": parent, "prior": parent}).to_string());
                    assert!(request("/api/command", Some(&cmd), "400").contains("already recorded"));
                    cmd["value"] = json!(payload.to_string());
                }
                assert_eq!(get(workspace), state);
                let next: Value = serde_json::from_str(&request("/api/command", Some(&cmd), "200")).unwrap();
                let revision = state["revision"].as_u64().unwrap() + 1;
                state["revision"] = json!(revision);
                let visit = &mut state["visits"][index];
                visit["version"] = json!(version + 1);
                if visit["inspections"].is_null() { visit["inspections"] = json!([]); }
                visit["inspections"].as_array_mut().unwrap().push(json!({"evidence": evidence,
                    "prior": prior, "clearance": clearance, "result": action, "visit_version": version + 1}));
                let event = next["audit"].as_array().unwrap().last().unwrap();
                assert_eq!(event["action"], action);
                assert_eq!(event["role"], "shop");
                assert_eq!(event["visit_id"], id);
                assert_eq!(event["revision"], revision);
                state["audit"].as_array_mut().unwrap().push(event.clone());
                assert_eq!(next, state);
                assert!(request("/api/command", Some(&cmd), "400").contains("Stale visit"));
                assert_eq!(get(workspace), state);
                assert_eq!(actuals(&get(plan)), other_actuals);
            }
        }
        let version = state["visits"][index]["version"].as_u64().unwrap();
        let mut command = json!({"visit_id": id, "expected_version": version,
                                 "role": wrong_role, "action": "advance"});
        assert!(request("/api/command", Some(&command), "400").contains("transition not permitted"));
        assert_eq!(get(workspace), state);

        command["role"] = json!(role);
        let next: Value = serde_json::from_str(&request("/api/command", Some(&command), "200")).unwrap();
        let revision = state["revision"].as_u64().unwrap() + 1;
        let event = next["audit"].as_array().unwrap().last().unwrap();
        assert_eq!(event["revision"], revision);
        assert_eq!(event["visit_id"], id);
        assert_eq!(event["role"], role);
        assert_eq!(event["action"], "advance");
        assert!(event["at"].as_str().is_some_and(|at| !at.is_empty()));

        // Reconstruct the only permitted changes, preserving every other visit and old audit entry.
        state["revision"] = json!(revision);
        state["visits"][index]["stage"] = json!(stage);
        state["visits"][index]["bay"] = Value::Null;
        state["visits"][index]["version"] = json!(version + 1);
        state["audit"].as_array_mut().unwrap().push(event.clone());
        assert_eq!(next, state);
        assert_eq!(get(workspace), state);

        let projection = get(plan);
        assert_eq!(projection["baseline"]["revision"], revision);
        assert_eq!(actuals(&projection), other_actuals);
        assert!(!contains_visit(&projection["baseline"]["rows"], &id));
        let exceptions: Vec<_> = projection["baseline"]["exceptions"].as_array().unwrap().iter()
            .filter(|e| e["visit_id"] == id).map(|e| e["reason"].as_str().unwrap()).collect();
        assert_eq!(exceptions, reason.into_iter().collect::<Vec<_>>());
        if stage == "quality" {
            // A repeated Repair completion must not consume the separate Quality advance.
            assert!(request("/api/command", Some(&command), "400").contains("Stale visit"));
            let force = format!("{plan}&force={id}");
            assert!(request(&force, None, "400").contains("not confirmed ready"));
            for (action, value) in [("start", "1"), ("found_work", "3"), ("fail_quality", "")] {
                let attempt = json!({"visit_id": id, "expected_version": version + 1,
                                     "role": "shop", "action": action, "value": value});
                assert!(request("/api/command", Some(&attempt), "400").contains("Action not allowed"));
            }
            assert_eq!(get(workspace), state);
            assert_eq!(get(plan), projection);
            println!("Quality hold: stale completion, forced placement, repair start, found work and unsupported failure action rejected; snapshot, audit and plan preserved.");
        }
    }

    let repeat = json!({"visit_id": id, "expected_version": state["visits"][index]["version"],
                        "role": "csr", "action": "advance"});
    assert!(request("/api/command", Some(&repeat), "400").contains("transition not permitted"));
    assert_eq!(get(workspace), state);
}

fn check_seeded_intake() {
    let workspace = "/api/workspace";
    let priority = "/api/plan?facility=Thornfield&force=16";
    let mut state = get(workspace);
    let index = state["visits"].as_array().unwrap().iter()
        .position(|v| v["car"] == "DEMO 120016").unwrap();
    assert_eq!(state["visits"][index]["id"], 16);
    assert_eq!(state["visits"][index]["stage"], "intake");
    assert_eq!(state["visits"][index]["approval"], "pending");
    assert_eq!(state["visits"][index]["materials"], "unknown");

    // Each row names the only visit field an accepted command may change.
    for (role, action, value, change) in [
        ("csr", "advance", "", Some(("stage", "inspection"))),
        ("csr", "advance", "", Some(("stage", "estimate"))),
        ("csr", "advance", "", Some(("stage", "awaiting_approval"))),
        ("csr", "advance", "", None),
        ("csr", "approval", "confirmed", Some(("approval", "confirmed"))),
        ("csr", "advance", "", Some(("stage", "cleaning"))),
        ("shop", "advance", "", Some(("stage", "ready"))),
        ("shop", "start", "3", None),
        ("csr", "materials", "confirmed", Some(("materials", "confirmed"))),
    ] {
        assert!(request(priority, None, "400").contains("not confirmed ready"));
        let version = state["visits"][index]["version"].as_u64().unwrap();
        let command = json!({"visit_id":16, "expected_version":version, "role":role,
                             "action":action, "value":value});
        if let Some((field, updated)) = change {
            let next: Value = serde_json::from_str(&request("/api/command", Some(&command), "200")).unwrap();
            let revision = state["revision"].as_u64().unwrap() + 1;
            let event = next["audit"].as_array().unwrap().last().unwrap();
            assert_eq!(event["visit_id"], 16);
            assert_eq!(event["revision"], revision);
            assert_eq!(event["role"], role);
            assert_eq!(event["action"], action);
            state["visits"][index][field] = json!(updated);
            state["visits"][index]["version"] = json!(version + 1);
            state["revision"] = json!(revision);
            state["audit"].as_array_mut().unwrap().push(event.clone());
            assert_eq!(next, state);
            assert!(request("/api/command", Some(&command), "400").contains("Stale visit"));
        } else {
            request("/api/command", Some(&command), "400");
        }
        assert_eq!(get(workspace), state);
    }
    let plan = get(priority);
    assert_eq!(plan["proposed"]["revision"], state["revision"]);
    assert!(contains_visit(&plan["proposed"]["rows"], &json!(16)));
    assert!(!contains_visit(&plan["proposed"]["exceptions"], &json!(16)));
    assert_eq!(get(workspace), state);
}

fn replay_fragmented_horizon(mut seed: Value, dir: &Path) {
    seed["facilities"].as_array_mut().unwrap().truncate(1);
    seed["facilities"][0]["bays"] = json!(1);
    seed["facilities"][0]["crews"] = json!(1);
    let visits = seed["visits"].as_array_mut().unwrap();
    visits.retain(|v| matches!(v["id"].as_u64(), Some(1 | 3 | 4 | 5)));
    for v in visits {
        let (days, due) = match v["id"].as_u64().unwrap() {
            1 => (2, 5), 3 => (10, 15), 4 => (35, 44), 5 => (20, 60), _ => unreachable!(),
        };
        v["repair_days"] = json!(days);
        v["committed_day"] = json!(due);
    }
    // Load only this fictional fixture into a separate temporary preview database.
    let db = dir.join("fragmented.db");
    let _server = start_fixture(&db, &seed);
    let snapshot = get("/api/workspace");
    assert_eq!(snapshot, seed);
    let plan_route = "/api/plan?facility=Thornfield";
    let baseline = get(plan_route);
    let shocks: Vec<_> = [3, 4].iter().map(|id| {
        get(&format!("/api/scenarios/materials-hold?facility=Thornfield&visit_id={id}"))
    }).collect();
    let input = dir.join("fragmented-replay.json");
    fs::write(&input, serde_json::to_vec(&(&snapshot, &baseline["baseline"], shocks)).unwrap()).unwrap();
    let status = Command::new("python3").args(["-B", "tests/fragmented_replay.py"])
        .arg(input).current_dir(env!("CARGO_MANIFEST_DIR")).status().unwrap();
    assert!(status.success(), "fragmented-horizon replay failed");
    assert_eq!(get("/api/workspace"), snapshot);
    assert_eq!(get(plan_route), baseline);
}

fn start_fixture(db: &Path, seed: &Value) -> Server {
    let connection = rusqlite::Connection::open(db).unwrap();
    connection.execute_batch("CREATE TABLE workspace (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)").unwrap();
    connection.execute("INSERT INTO workspace VALUES (1, ?1)", [seed.to_string()]).unwrap();
    drop(connection);

    Server::start(db)
}

fn replay_estimate_boundary(mut seed: Value, dir: &Path) {
    seed["facilities"].as_array_mut().unwrap().truncate(1);
    seed["facilities"][0]["bays"] = json!(1);
    seed["facilities"][0]["crews"] = json!(1);
    let visits = seed["visits"].as_array_mut().unwrap();
    visits.retain(|v| matches!(v["id"].as_u64(), Some(1 | 3 | 6)));
    visits[1]["repair_days"] = json!(3);
    visits[1]["committed_day"] = json!(7);
    for estimate in [1, 4] {
        seed["visits"][2]["repair_days"] = json!(estimate);
        let db = dir.join(format!("estimate-{estimate}.db"));
        let _server = start_fixture(&db, &seed);
        assert_eq!(get("/api/workspace"), seed);
        let status = Command::new("python3").args(["-B", "tests/estimate_boundary.py"])
            .arg(estimate.to_string()).current_dir(env!("CARGO_MANIFEST_DIR")).status().unwrap();
        assert!(status.success(), "estimate boundary failed for {estimate} days");
    }
}

fn replay_scale_ladder(seed: &Value, dir: &Path) {
    for size in [50_u32, 200, 500] {
        let mut fixture = seed.clone();
        fixture["facilities"].as_array_mut().unwrap().truncate(1);
        fixture["facilities"][0]["bays"] = json!(size / 10 + 2);
        fixture["facilities"][0]["crews"] = json!(size / 10);
        let mut visits = Vec::new();
        for index in 0..size {
            // Demo templates 1, 3 and 6 are active, confirmed and materials-pending.
            let template = match index % 10 {
                0 => 0,
                1..=5 => 2,
                _ => 5,
            };
            let mut visit = seed["visits"][template].clone();
            visit["id"] = json!(index + 1);
            visit["car"] = json!(format!("DEMO {}", 800001 + index));
            visit["committed_day"] = json!(7);
            visit["repair_days"] = json!(12 + index % 4);
            if template == 0 {
                visit["bay"] = json!(index / 10 + 1);
            }
            visits.push(visit);
        }
        fixture["visits"] = json!(visits);
        let db = dir.join(format!("scale-{size}.db"));
        let _server = start_fixture(&db, &fixture);
        let status = Command::new("python3").args(["-B", "tests/scale_replay.py"])
            .arg(size.to_string()).current_dir(env!("CARGO_MANIFEST_DIR")).status().unwrap();
        assert!(status.success(), "scale replay failed for {size} visits");
    }
}

fn check_last_crew_restart(seed: &Value, dir: &Path) {
    let db = dir.join("last-crew.db");
    let server = start_fixture(&db, seed);
    let status = Command::new("python3").args(["-B", "tests/last_crew_race.py"])
        .current_dir(env!("CARGO_MANIFEST_DIR")).status().unwrap();
    assert!(status.success(), "served last-crew race failed");
    let workspace = "/api/workspace";
    let plan = "/api/plan?facility=Thornfield";
    let saved = get(workspace);
    let projection = get(plan);
    let retry = || {
        let refreshed = get(workspace);
        assert_eq!(refreshed, saved);
        for v in refreshed["visits"].as_array().unwrap().iter()
            .filter(|v| matches!(v["id"].as_u64(), Some(3 | 4))) {
            let version = v["version"].as_u64().unwrap();
            // Replay the winner's previous version; retry the loser at its current version.
            let (observed, error) = if v["stage"] == "repair" {
                (version - 1, "Stale visit")
            } else {
                assert_eq!(v["stage"], "ready");
                (version, "Bay or crew unavailable")
            };
            let command = json!({"visit_id": v["id"], "expected_version": observed,
                                 "role": "shop", "action": "start", "value": v["id"].to_string()});
            assert!(request("/api/command", Some(&command), "400").contains(error));
        }
        assert_eq!(get(workspace), saved);
        assert_eq!(get(plan), projection);
    };
    retry();
    drop(server);
    let _restored = Server::start(&db);
    let harwick = "/api/plan?facility=Harwick";
    let harwick_before = get(harwick);
    retry();
    assert_eq!(get(harwick), harwick_before);
    check_harwick_start(&saved, &projection, &harwick_before);
}

fn check_harwick_start(saved: &Value, thornfield: &Value, harwick: &Value) {
    let visits = saved["visits"].as_array().unwrap();
    let index = visits.iter().position(|v| v["id"] == 21).unwrap();
    let visit = &visits[index];
    assert_eq!(visit["facility"], "Harwick");
    assert_eq!(visit["stage"], "ready");
    assert_eq!(visit["approval"], "confirmed");
    assert_eq!(visit["materials"], "confirmed");
    let winner = visits.iter().find(|v| matches!(v["id"].as_u64(), Some(3 | 4))
        && v["stage"] == "repair").unwrap();
    let bay = winner["bay"].as_u64().unwrap();
    let version = visit["version"].as_u64().unwrap();
    let fixed = |plan: &Value| -> Vec<Value> {
        plan["baseline"]["rows"].as_array().unwrap().iter()
            .filter(|r| r["fixed"] == true).cloned().collect()
    };
    assert_eq!(fixed(thornfield).len(), 3);
    let previous = fixed(harwick);
    assert_eq!(previous.len(), 2);
    assert!(previous.iter().all(|r| r["bay"] != bay));

    // Thornfield uses this bay number, but Harwick has its own bay and remaining crew.
    let cmd = json!({"visit_id": 21, "expected_version": version, "role": "shop",
                     "action": "start", "value": bay.to_string()});
    let after: Value = serde_json::from_str(&request("/api/command", Some(&cmd), "200")).unwrap();
    let mut expected = saved.clone();
    let revision = saved["revision"].as_u64().unwrap() + 1;
    expected["revision"] = json!(revision);
    expected["visits"][index]["version"] = json!(version + 1);
    expected["visits"][index]["stage"] = json!("repair");
    expected["visits"][index]["bay"] = json!(bay);
    let event = after["audit"].as_array().unwrap().last().unwrap();
    assert!(event["at"].as_str().is_some_and(|at| !at.is_empty()));
    expected["audit"].as_array_mut().unwrap().push(json!({"revision": revision, "visit_id": 21,
        "role": "shop", "action": "start", "at": event["at"]}));
    assert_eq!(after, expected);
    assert_eq!(get("/api/workspace"), expected);

    let mut unchanged = thornfield.clone();
    for projection in ["baseline", "proposed"] {
        assert_eq!(unchanged[projection]["revision"], saved["revision"]);
        unchanged[projection]["revision"] = json!(revision);
    }
    assert_eq!(get("/api/plan?facility=Thornfield"), unchanged);
    let current = get("/api/plan?facility=Harwick");
    assert_eq!(current["baseline"]["revision"], revision);
    let actual = fixed(&current);
    assert_eq!(actual.len(), previous.len() + 1);
    assert!(previous.iter().all(|row| actual.contains(row)));
    assert!(actual.iter().any(|r| r["visit_id"] == 21 && r["bay"] == bay
        && r["start"] == 0 && r["end"] == visit["repair_days"]));
}

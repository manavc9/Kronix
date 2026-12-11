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
    let _restarted = Server::start(&db);
    assert_eq!(get(workspace), accepted);
    assert_eq!(get(plan), released);

    // The browser exercise commits a second, independent synthetic visit after restart.
    let browser = Command::new("python3")
        .args(["-B", "tests/check_hold_ui.py"])
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .status()
        .expect("python3 required for scheduler UI checks");
    assert!(browser.success(), "scheduler UI check failed");
}

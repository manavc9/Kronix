"""Launch only the copied Linux executable and exercise it over loopback."""
import json
import os
from contextlib import contextmanager
from pathlib import Path
from select import select
from shutil import copy2
from subprocess import PIPE, Popen, check_output
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


client = build_opener(ProxyHandler({}))


def get_json(route, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = Request("http://127.0.0.1:8080" + route, data, {"Content-Type": "application/json"})
    with client.open(request, timeout=5) as response:
        return json.load(response)


def inspection(state, action, evidence, prior, clearance):
    visit = next(v for v in state["visits"] if v["id"] == 15)
    assert visit["stage"] == "disposition"
    version = visit["version"]
    after = get_json("/api/command", dict(role="shop", visit_id=15, expected_version=version,
                     action=action, value=json.dumps(dict(evidence=evidence, prior=prior))))
    updated = next(v for v in after["visits"] if v["id"] == 15)
    assert updated["inspections"] == visit.get("inspections", []) + [
        dict(evidence=evidence, prior=prior, result=action, clearance=clearance, visit_version=version + 1)]
    assert updated["version"] == version + 1 and after["revision"] == state["revision"] + 1
    assert after["audit"][:-1] == state["audit"]
    event = after["audit"][-1]
    assert event == dict(revision=after["revision"], visit_id=15, role="shop", action=action, at=event["at"])
    return after


@contextmanager
def launch(binary, cwd, db):
    with Popen([binary], cwd=cwd, env={**os.environ, "KRONIX_DB": str(db)}, stdout=PIPE) as proc:
        try:
            assert select([proc.stdout], [], [], 10)[0], "preview startup timed out"
            assert proc.stdout.readline().strip() == b"Kronix demo: http://127.0.0.1:8080"
            listeners = check_output(["ss", "-Hlntp"], text=True).splitlines()
            local_addresses = [row.split()[3] for row in listeners if f"pid={proc.pid}," in row]
            assert local_addresses == ["127.0.0.1:8080"], local_addresses
            yield
        finally:
            proc.terminate()
            proc.wait(timeout=5)


def check():
    expected_html = Path("web/index.html").read_bytes()
    plan = "/api/plan?facility=Thornfield"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        binary = copy2(Path("target/debug/kronix-v2"), root)
        cwd = root / "empty"
        cwd.mkdir()
        state = root / "state"
        state.mkdir()
        db = state / "workspace.db"
        with launch(binary, cwd, db):
            with client.open("http://127.0.0.1:8080/", timeout=5) as response:
                assert response.headers.get_content_type() == "text/html"
                assert response.read() == expected_html
            snapshot = get_json("/api/workspace")
            assert len(snapshot["visits"]) == 54 and db.is_file()
            assert get_json(plan + "&force=8")["forced_applied"]
            assert get_json("/api/workspace") == snapshot
            # Give this database a distinguishable state through a supported demo command.
            visit = next(v for v in snapshot["visits"] if v["car"] == "DEMO 120006")
            saved = get_json("/api/command", dict(role="csr", visit_id=visit["id"],
                             expected_version=visit["version"], action="materials", value="confirmed"))
            assert saved["revision"] == snapshot["revision"] + 1
            saved = inspection(saved, "inspect_fail", "F15", None, "failed")
            saved_plan = get_json(plan)
        assert not list(cwd.iterdir())
        backup = root / "backup.db"
        copy2(db, backup)
        backup_bytes = backup.read_bytes()
        with launch(binary, cwd, db):
            assert get_json("/api/workspace") == saved
            assert get_json(plan) == saved_plan
            released = next(v for v in saved["visits"] if v["id"] == visit["id"])
            advanced = get_json("/api/command", dict(role="csr", visit_id=visit["id"],
                                expected_version=released["version"], action="materials", value="pending"))
            assert advanced["revision"] == saved["revision"] + 1
            assert advanced["audit"][:-1] == saved["audit"]
            assert advanced["audit"][-1]["visit_id"] == visit["id"]
            advanced = inspection(advanced, "inspect_resolve", "R15", "F15", "reinspect")
            advanced = inspection(advanced, "inspect_pass", "P15", "R15", "clear")
            advanced_plan = get_json(plan)
            saved_ids = {row["visit_id"] for row in saved_plan["baseline"]["rows"]}
            advanced_ids = {row["visit_id"] for row in advanced_plan["baseline"]["rows"]}
            assert visit["id"] in saved_ids and visit["id"] not in advanced_ids

        restored = root / "restored.db"
        copy2(backup, restored)
        with launch(binary, cwd, restored):
            assert get_json("/api/workspace") == saved  # Includes the full audit and failed evidence.
            assert get_json(plan) == saved_plan
            historical = next(v for v in saved["visits"] if v["id"] == 15)
            try:
                get_json("/api/command", dict(role="csr", visit_id=15,
                         expected_version=historical["version"], action="advance"))
            except HTTPError as error:
                assert error.code == 400 and "Current inspection pass required" in error.read().decode()
            else:
                raise AssertionError("restored failed inspection allowed closure")
            assert get_json("/api/workspace") == saved
            assert get_json(plan) == saved_plan
        with launch(binary, cwd, db):
            assert get_json("/api/workspace") == advanced
            assert get_json(plan) == advanced_plan
        assert not list(cwd.iterdir())
        assert backup.read_bytes() == backup_bytes
        print("Restored F15 still blocked CSR closure; original retained F15 -> R15 -> P15.")
        print(f"Stopped backup passed: restored revision {saved['revision']}, "
              f"independent original revision {advanced['revision']}; full workspaces and plans matched.")
        print("Standalone preview passed: IPv4 loopback listener, embedded HTML, scheduler GET, "
              f"persistent workspace revision {saved['revision']} and plan after restart.")


if __name__ == "__main__":
    check()

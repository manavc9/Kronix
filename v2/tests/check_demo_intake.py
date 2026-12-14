"""Exercise synthetic arrival using the served CSR form and the same loopback API."""
import copy
import json
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


def post(path, payload):
    request = Request("http://127.0.0.1:8080" + path, json.dumps(payload).encode(),
                      {"Content-Type": "application/json"}, method="POST")
    with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
        return json.load(response)


def check_intake(click, js, read_api, wait_for):
    car = "DEMO 900001"
    workspace = lambda: read_api("/api/workspace")

    def denied(payload, reason):
        before = workspace()
        try:
            post("/api/intake", payload)
        except HTTPError as error:
            assert error.code == 400 and reason in error.read().decode()
        else:
            raise AssertionError("intake unexpectedly accepted")
        assert workspace() == before

    def check_append(before, after, label, facility, days):
        expected = copy.deepcopy(before)
        new_id = max(v["id"] for v in before["visits"]) + 1
        expected["revision"] += 1
        expected["visits"].append(dict(
            id=new_id, car=label, facility=facility, customer="Demo customer", stage="intake",
            approval="unknown", materials="unknown", repair_days=days, priority=0, age_days=0,
            committed_day=None, bay=None, note="", version=0))
        event = after["audit"][-1]
        assert event == dict(revision=expected["revision"], visit_id=new_id, role="csr",
                             action="intake", at=event["at"]) and event["at"]
        expected["audit"].append(event)
        assert after == expected
        return new_id

    def arrival(facility, days):
        before = workspace()
        click("#work details summary")
        js(f"document.querySelector('#demo-arrival [name=car]').value={json.dumps(car)};"
           f"document.querySelector('#demo-arrival [name=repair_days]').value={days}")
        click("#demo-arrival button")
        wait_for(lambda: js("return document.querySelector('#detail h2').innerText") == car,
                 "arrival detail on " + facility + " board")
        after = workspace()
        new_id = check_append(before, after, car, facility, days)
        assert js(f"""return document.querySelector('#work button[data-id="{new_id}"]').innerText""") == car
        plan = read_api("/api/plan?facility=" + facility)["baseline"]
        assert not any(r["visit_id"] == new_id for r in plan["rows"])
        reason = next(e["reason"] for e in plan["exceptions"] if e["visit_id"] == new_id)
        assert "Materials unconfirmed" in reason and "Customer approval unconfirmed" in reason
        return new_id

    before = workspace()
    assert not any(v["car"] == car for v in before["visits"])
    assert not js("return !!document.querySelector('#demo-arrival')")
    request = dict(expected_revision=before["revision"], role="csr", facility="Harwick", car=car, repair_days=3)
    denied(dict(request, role="shop"), "Customer service")
    denied(dict(request, facility="Missing"), "Unknown facility")
    denied(dict(request, car="demo 900001"), "six ASCII digits")
    denied(dict(request, repair_days=0), "1–60")
    click('[data-role="csr"]')
    first = arrival("Harwick", 3)
    assert not js("return !!document.querySelector('#previous-visits')")
    denied(request, "Stale workspace")
    denied(dict(request, facility="Thornfield", expected_revision=workspace()["revision"]), "open visit")

    plan_route = "/api/plan?facility=Harwick"
    def projection():
        return read_api(plan_route)["baseline"]

    def command(role, action, changes, field_value=None, rejection=None):
        click(f'[data-role="{role}"]')
        before = workspace()
        original = next(v for v in before["visits"] if v["id"] == first)
        assert js("return document.querySelector('#visit-version').textContent").startswith(
            f"Visit {first} · Version {original['version']} ·")
        if field_value is not None:
            control = "inspection-evidence" if action.startswith("inspect_") else action
            js(f"document.getElementById({json.dumps(control)}).value={json.dumps(field_value)}")
        click(f'[data-action="{action}"]')
        if rejection:
            wait_for(lambda: rejection in js("return document.querySelector('#error').textContent"), rejection)
            assert workspace() == before
            return
        wait_for(lambda: workspace()["revision"] == before["revision"] + 1, "accepted " + action)
        after = workspace()
        expected = copy.deepcopy(before)
        visit = next(v for v in expected["visits"] if v["id"] == first)
        visit.update(changes)
        visit["version"] += 1
        expected["revision"] += 1
        event = after["audit"][-1]
        assert event == dict(revision=expected["revision"], visit_id=first, role=role, action=action, at=event["at"]) and event["at"]
        expected["audit"].append(event)
        assert after == expected
        wait_for(lambda: js("return document.querySelector('#visit-version').textContent").startswith(
            f"Visit {first} · Version {visit['version']} ·"), "updated visit detail")
        if visit["stage"] in {"intake", "inspection", "estimate", "awaiting_approval", "cleaning"} or (
                visit["stage"] == "ready" and visit["materials"] != "confirmed"):
            assert all(r["visit_id"] != first for r in projection()["rows"])

    def scheduler_view():
        click('[data-role="scheduler"]')
        click("#provisional-demand summary")
        provisional = js("""return [...document.querySelectorAll('#provisional-demand tbody tr')]
                            .map(r=>Array.from(r.cells,c=>c.textContent))""")
        click("#run")
        wait_for(lambda: js("return !!document.querySelector('#scenario .timeline')"), "scheduler timeline")
        return [r for r in provisional if r[0] == car]

    initial_fixed = [r for r in projection()["rows"] if r["fixed"]]
    assert scheduler_view()[0][:3] == [car, "intake", "3"]
    command("scheduler", "commit", {"committed_day": 20}, "20")
    command("csr", "note", {"note": "Original synthetic visit"}, "Original synthetic visit")
    for stage in ("inspection", "estimate", "awaiting_approval"):
        command("csr", "advance", {"stage": stage})
    command("csr", "advance", {}, rejection="CSR transition not permitted")
    command("csr", "approval", {"approval": "confirmed"}, "confirmed")
    command("csr", "advance", {"stage": "cleaning"})
    command("shop", "advance", {"stage": "ready"})
    assert scheduler_view()[0][3] == "Materials unknown"
    command("shop", "start", {}, "3", rejection="Action not allowed")
    command("csr", "materials", {"materials": "confirmed"}, "confirmed")
    assert scheduler_view() == []
    assert js(f"""return !!document.querySelector('#force option[value="{first}"]')""")
    future = next(r for r in projection()["rows"] if r["visit_id"] == first)
    assert not future["fixed"] and future["end"] - future["start"] == 3
    assert car in js("return document.querySelector('#scenario .timeline').innerText")
    command("shop", "start", {}, "1", rejection="Bay or crew unavailable")
    command("shop", "start", {"stage": "repair", "bay": 3}, "3")
    fixed = [r for r in projection()["rows"] if r["fixed"]]
    active = next(r for r in fixed if r["visit_id"] == first)
    assert (active["bay"], active["start"], active["end"]) == (3, 0, 3)
    assert [r for r in fixed if r["visit_id"] != first] == initial_fixed
    def check_post_repair_commitment(stage):
        before = workspace()
        plan = projection()
        reason = next(e["reason"] for e in plan["exceptions"] if e["visit_id"] == first)
        assert plan["revision"] == before["revision"]
        if stage == "disposition":
            # Reproduce the old two-read interleaving with real responses held at explicit barriers.
            click('[data-role="control"]')
            wait_for(lambda: js("return !!document.querySelector('#commitment-result table')"), "automatic render")
            js("""const original = window.fetch.bind(window);
                const gate = key => new Promise(resolve => window[key] = resolve);
                window.fetch = async (url, opts) => {
                    if (url === '/api/workspace') await gate('releaseWorkspace');
                    if (String(url).startsWith('/api/plan?')) await gate('releasePlan');
                    return original(url, opts);
                };
                window.restoreManagerFetch = () => window.fetch = original;""")
            click("#refresh-commitments")
            wait_for(lambda: js("return typeof window.releaseWorkspace === 'function'"), "workspace barrier")
            assert js("return !!document.querySelector('#commitment-result table')")
            js("window.releaseWorkspace()")
            wait_for(lambda: js("return typeof window.releasePlan === 'function'"), "plan barrier")
            assert js("return document.querySelector('#commitment-result').textContent") == "Loading baseline…"
            assert js("return document.querySelectorAll('#commitment-result tbody tr').length") == 0
            js("window.restoreManagerFetch(); window.releasePlan()")
            wait_for(lambda: js("return !!document.querySelector('#commitment-result table')"), "second render")
            print("Reproduced old Manager wait/read gap: table present, then Loading baseline and zero rows.")
        click('[data-role="control"]')  # Role selection starts the commitment GET.
        header = f"Harwick · workspace revision {before['revision']} · day 0 {before['anchor']}"
        def rendered_rows():
            snapshot = js("""const result = document.querySelector('#commitment-result');
                const table = result?.querySelector('table');
                if (!table) return null;
                return [result.firstElementChild.textContent,
                        Array.from(table.tBodies[0].rows, row => Array.from(row.cells, c => c.textContent))];""")
            if snapshot and snapshot[0] == header:
                return (snapshot[1],)  # An empty rendered table must also reach the assertion.
        rows, = wait_for(rendered_rows, f"{header} ({stage})")
        label = f"{car} · visit {first}"
        expected = [label, stage, "20", "Unknown", "Post-repair", reason]
        assert [row for row in rows if row[0] == label] == [expected], (header, expected, rows)
        assert workspace() == before

    command("shop", "advance", {"stage": "quality", "bay": None})
    check_post_repair_commitment("quality")
    assert [r for r in projection()["rows"] if r["fixed"]] == initial_fixed
    command("shop", "advance", {}, rejection="Current inspection pass required")
    def guidance():
        return js("return document.querySelector('.inspection-guidance').textContent")

    assert "initial pass" in guidance()
    history = []
    def observe(action, evidence, clearance):
        version = next(v for v in workspace()["visits"] if v["id"] == first)["version"] + 1
        history.append(dict(evidence=evidence, prior=history[-1]["evidence"] if history else None,
                            result=action, clearance=clearance, visit_version=version))
        command("shop", action, {"inspections": list(history)}, evidence)
        assert evidence in js("return document.querySelector('.inspection-history').innerText")

    observe("inspect_pass", "DEMO-PASS-1", "clear")
    assert "Shop can advance to Disposition" in guidance()
    command("shop", "advance", {"stage": "disposition"})
    check_post_repair_commitment("disposition")
    observe("inspect_dispute", "DEMO-DISPUTE", "disputed")
    dispute_help = guidance()
    assert "explicit resolution of the dispute" in dispute_help and "pass observation alone" in dispute_help
    disputed = workspace()
    page = js("return performance.timeOrigin")
    js("window.location.reload()")
    wait_for(lambda: js("return performance.timeOrigin") != page and
             js("return document.querySelectorAll('#facility option').length") == 3, "reload after dispute")
    click("#facility option:nth-child(2)")
    click(f'#work button[data-id="{first}"]')
    assert "Clearance: disputed" in js("return document.querySelector('.inspection-history').textContent")
    assert guidance() == dispute_help
    assert workspace() == disputed
    command("csr", "advance", {}, rejection="Current inspection pass required")
    assert guidance() == dispute_help  # CSR sees why closure was refused.
    observe("inspect_resolve", "DEMO-RESOLVE", "reinspect")
    command("csr", "advance", {}, rejection="Current inspection pass required")
    assert "fresh pass linked to that resolution" in guidance()
    observe("inspect_pass", "DEMO-PASS-2", "clear")
    assert "CSR can close" in guidance() and "Physical QA and departure remain unverified" in guidance()
    command("csr", "advance", {"stage": "closed"})
    final_plan = projection()
    assert all(row["visit_id"] != first for row in final_plan["rows"] + final_plan["exceptions"])
    print(f"Chrome arrival-to-closure: Harwick visit {first} advanced through each gate, "
          "became a three-day future repair, occupied bay 3, released it and closed.")
    closed = workspace()
    assert next(v for v in closed["visits"] if v["id"] == first)["stage"] == "closed"
    wait_for(lambda: js("return document.querySelector('#status').textContent") ==
             f"Connected · revision {closed['revision']}", "closed visit revision")
    assert not js(f"""return !!document.querySelector('#csr-queue button[data-id="{first}"]')""")
    click("#facility option:first-child")
    returned = arrival("Thornfield", 5)
    assert returned > first
    assert workspace()["visits"][:-1] == closed["visits"]

    # Expand the local snapshot's closed record; opening history issues no command.
    history_snapshot = workspace()
    js("""window.historyWrites = [];
          const original = window.fetch.bind(window);
          window.fetch = (url, opts) => {
              if ((opts?.method || 'GET') !== 'GET') window.historyWrites.push(String(url));
              return original(url, opts);
          };""")
    click("#previous-visits summary")
    assert js("return document.querySelector('#previous-visits details').open")
    assert js("return document.querySelector('#previous-visits summary').innerText") == f"Visit {first} · Harwick · closed"
    assert "Recorded outbound commitment: Day 20" in js("return document.querySelector('#previous-visits').innerText")
    assert not js("return !!document.querySelector('#previous-visits button, #previous-visits input, "
                  "#previous-visits select, #previous-visits textarea, #previous-visits [data-action]')")
    assert not next(v for v in workspace()["visits"] if v["id"] == returned).get("inspections")
    previous = js("return document.querySelector('#previous-visits .inspection-history').innerText")
    assert all(entry["evidence"] in previous for entry in history)
    assert not js("return !!document.querySelector(\x27#previous-visits .inspection-guidance\x27)")
    def recorded(visit_id):
        return [f"Revision {a['revision']} · {a['role']} · {a['action']} · {a['at']}"
                for a in reversed(history_snapshot["audit"]) if a["visit_id"] == visit_id]
    assert js("return [...document.querySelectorAll('#previous-visits li')].map(e=>e.innerText)") == recorded(first)
    current_actions = js("""return [...document.querySelectorAll('section[aria-labelledby="activity-title"] li')]
                              .map(e=>e.innerText)""")
    assert len(current_actions) == 1 and current_actions == recorded(returned)
    assert js("return document.querySelector('#visit-version').innerText") == f"Visit {returned} · Version 0 · 5 modeled repair days"
    assert js("return document.querySelector('#visit-stage').innerText") == "intake"
    assert js("return [document.querySelector('#approval').value, document.querySelector('#materials').value]") == ["unknown", "unknown"]
    assert js("return window.historyWrites") == []
    assert workspace() == history_snapshot
    print(f"Chrome history passed: current visit {returned} version 0; read-only closed visit "
          f"{first}, Harwick, commitment day 20 and {len(recorded(first))} matching audit actions.")

    # Two valid requests from one revision cannot each create an arrival.
    label = "DEMO 900002"
    snapshot = workspace()
    def race(facility):
        try:
            post("/api/intake", dict(request, expected_revision=snapshot["revision"], car=label, facility=facility))
            return facility
        except HTTPError as error:
            assert error.code == 400 and "Stale workspace" in error.read().decode()
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = [f for f in pool.map(race, ("Thornfield", "Harwick")) if f]
    assert len(winners) == 1
    check_append(snapshot, workspace(), label, winners[0], 3)
    print(f"Chrome CSR intake passed: {car}, first ID {first} in Harwick, return ID {returned} "
          "in Thornfield; stale, role and duplicate denials and one concurrent winner verified.")

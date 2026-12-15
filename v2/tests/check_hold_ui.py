"""Drive the served scheduling workstation with an installed ChromeDriver."""
import copy
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener


from check_demo_intake import check_intake
from validate_plan import validate_plan
from check_materials_hold import placements


def wait_for(check, description):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.08)
    raise AssertionError("Timed out waiting for " + description)


def exercise(driver_url, profile):
    http = build_opener(ProxyHandler({}))

    def call(method, path, data=None, timeout=15):
        body = None if data is None else json.dumps(data).encode()
        req = Request(driver_url + path, body, {"Content-Type": "application/json"}, method=method)
        with http.open(req, timeout=timeout) as response:
            return json.load(response)["value"]

    def available():
        try:
            return call("GET", "/status")["ready"]
        except URLError:
            return False

    wait_for(available, "ChromeDriver")
    options = {"args": ["--headless=new", "--disable-background-networking", "--no-first-run",
                        "--user-data-dir=" + profile]}
    session = call("POST", "/session", {"capabilities": {"alwaysMatch": {
        "browserName": "chrome", "goog:chromeOptions": options}}}, timeout=60)
    path = "/session/" + session["sessionId"]

    def js(script):
        return call("POST", path + "/execute/sync", {"script": script, "args": []})

    def click(selector):
        element = call("POST", path + "/element", {"using": "css selector", "value": selector})
        call("POST", path + "/element/" + element["element-6066-11e4-a52e-4f735466cecf"] + "/click", {})

    def status():
        return js("return document.querySelector('#hold-result')?.textContent || ''")

    try:
        call("POST", path + "/url", {"url": "http://127.0.0.1:8080/"})
        wait_for(lambda: js("return !!document.querySelector('[data-id=\"8\"]')"), "visit register")
        def read_api(route):
            with http.open("http://127.0.0.1:8080" + route, timeout=5) as response:
                return json.load(response)

        workspace_before = read_api("/api/workspace")
        ordinary = read_api("/api/plan?facility=Thornfield")
        crew_route = "/api/scenarios/one-fewer-crew?facility=Thornfield"
        click("#preview-crew")
        wait_for(lambda: js("return !!document.querySelector('#crew-result tbody')"), "crew preview")
        comparison = read_api(crew_route)
        baseline, reduced = comparison["baseline"], comparison["hypothetical"]
        assert baseline == ordinary["baseline"]
        validate_plan(workspace_before, "Thornfield", baseline)
        alternate = copy.deepcopy(workspace_before)
        facility = next(f for f in alternate["facilities"] if f["name"] == "Thornfield")
        assert comparison["baseline_crews"] == facility["crews"] == 3
        facility["crews"] -= 1
        assert comparison["hypothetical_crews"] == facility["crews"]
        validate_plan(alternate, "Thornfield", reduced)
        assert baseline["revision"] == reduced["revision"] == workspace_before["revision"]
        assert [r for r in baseline["rows"] if r["fixed"]] == [r for r in reduced["rows"] if r["fixed"]]

        def placement_text(slot):
            if slot is None:
                return "Unscheduled"
            return f"Bay {slot['bay']}, day {slot['start']} to {slot['end']} (end exclusive)"

        # Select a confirmed-ready visit through the served next-bay control.
        click('#force option[value="8"]')
        click("#run")
        wait_for(lambda: js("return !!document.querySelector('#next-bay tbody')"), "next-bay comparison")
        priority = read_api("/api/plan?facility=Thornfield&force=8")
        assert priority["baseline"] == ordinary["baseline"]
        proposed = priority["proposed"]
        validate_plan(workspace_before, "Thornfield", proposed)
        assert [r for r in proposed["rows"] if r["fixed"]] == [r for r in baseline["rows"] if r["fixed"]]
        def first_future(p):
            return min((r for r in p["rows"] if not r["fixed"]), key=lambda r: (r["start"], r["bay"]))["visit_id"]
        assert first_future(baseline) != 8 and first_future(proposed) == 8 and priority["forced_applied"]
        assert js("return document.querySelector('#priority-outcome').innerText") == "DEMO 120008 · Moves to first"
        prior, preview = placements(baseline), placements(proposed)
        affected = [v for v in workspace_before["visits"] if v["id"] == 8 or
                    prior.get(v["id"]) != preview.get(v["id"])]
        affected.sort(key=lambda v: v["id"] != 8)
        expected_rows = [[v["car"], placement_text(prior.get(v["id"])), placement_text(preview.get(v["id"]))]
                         for v in affected]
        assert len(expected_rows) > 1
        assert js("""return Array.from(document.querySelectorAll('#next-bay tbody tr'),
                     tr => Array.from(tr.cells, cell => cell.innerText))""") == expected_rows
        print("Chrome next-bay priority; selected first, then all other changed future repairs:", expected_rows)

        expected_brief = [
            f"Next-bay priority preview · Thornfield · workspace revision {priority['baseline']['revision']}",
            "Selected: DEMO 120008 · Moves to first",
            f"Modeled repair placements. Day 0: {workspace_before['anchor']}. Active repairs stay fixed.",
            "First future repair is ordered by start day, then bay number.",
            "Car | Baseline | Priority preview",
            *[" | ".join(row) for row in expected_rows],
        ]
        assert js("return document.querySelector('#priority-brief').value").splitlines() == expected_brief
        click("#priority-brief")
        assert js("""const field=document.activeElement; field.select();
                     return field.readOnly && field.selectionEnd-field.selectionStart===field.value.length""")
        assert read_api("/api/workspace") == workspace_before
        assert read_api("/api/plan?facility=Thornfield") == ordinary
        click('#force option[value=""]')
        assert not js("return !!document.querySelector('#priority-brief')")
        click("#run")
        wait_for(lambda: js("return !!document.querySelector('#scenario .metrics')"), "baseline comparison")
        assert not js("return !!document.querySelector('#priority-brief')")

        # Simulate an old response, then an unhonored priority. Neither supplies a brief.
        click('#force option[value="8"]')
        js("""window.priorityFetch=window.fetch;
              window.fetch=async (url,opts)=>{
                const response=await window.priorityFetch(url,opts);
                if(!String(url).startsWith('/api/plan?'))return response;
                const data=await response.json();
                if(window.unhonoredPriority)data.forced_applied=false;
                else data.proposed.revision++;
                return new Response(JSON.stringify(data));
              };""")
        click("#run")
        wait_for(lambda: js("return document.querySelector('#scenario').innerText.includes('Workspace changed')"),
                 "stale comparison rejected")
        assert not js("return !!document.querySelector('#priority-brief')")
        js("window.unhonoredPriority=true")
        click("#run")
        wait_for(lambda: js("return document.querySelector('#priority-outcome')?.innerText.includes('could not be honored')"),
                 "unhonored priority feedback")
        assert not js("return !!document.querySelector('#priority-brief')")
        js("window.fetch=window.priorityFetch")
        print("Chrome decision brief matched the snapshot, priority outcome and every verified placement row.")

        # An invalid selection sent by an outdated client must reach the real API rejection path.
        js("""const select=document.querySelector('#force');
              select.add(new Option('Synthetic invalid selection','1'));""")
        click('#force option[value="1"]')
        assert not js("return !!document.querySelector('#next-bay')")
        click("#run")
        wait_for(lambda: js("return document.querySelector('#scenario').innerText.includes('not confirmed ready')"),
                 "ineligible priority rejected")
        assert not js("return !!document.querySelector('#priority-brief')")
        assert not js("return !!document.querySelector('#next-bay')")
        assert read_api("/api/workspace") == workspace_before
        assert read_api("/api/plan?facility=Thornfield") == ordinary

        before, after = placements(baseline), placements(reduced)
        names = {v["id"]: v["car"] for v in workspace_before["visits"]}
        reasons = {e["visit_id"]: e["reason"] for e in reduced["exceptions"]}
        expected, rendered = [], []
        for i in sorted(before.keys() | after.keys()):
            if before.get(i) != after.get(i):
                expected.append({"visit_id": i, "before": before.get(i), "after": after.get(i)})
                label = placement_text(after.get(i))
                if i not in after:
                    label += " — " + reasons[i]
                rendered.append([names[i], placement_text(before.get(i)), label])
        assert len(expected) >= 2 and comparison["changes"] == expected
        assert js("""return Array.from(document.querySelectorAll('#crew-result tbody tr'),
                     tr => Array.from(tr.cells, cell => cell.innerText))""") == rendered
        assert read_api(crew_route) == comparison
        assert read_api("/api/workspace") == workspace_before
        assert read_api("/api/plan?facility=Thornfield") == ordinary
        print("Chrome crew reduction 3 -> 2; verified changed rows:", json.dumps(expected))

        js("""window.beforeCrewFault = window.fetch;
              window.fetch = async (url, opts) => {
                if (!String(url).includes('/one-fewer-crew')) return window.beforeCrewFault(url, opts);
                if (window.crewError) return new Response('Synthetic failure', {status:503});
                const data = await (await window.beforeCrewFault(url, opts)).json();
                data.hypothetical.revision++;
                return new Response(JSON.stringify(data));
              };""")
        click("#preview-crew")
        wait_for(lambda: js("return document.querySelector('#crew-result').innerText.includes('Workspace changed')"),
                 "stale crew preview")
        js("window.crewError = true")
        click("#preview-crew")
        wait_for(lambda: js("return document.querySelector('#crew-result').innerText.includes('Crew preview unavailable')"),
                 "failed crew preview")
        assert not js("return !!document.querySelector('#crew-result table')")
        js("window.fetch = window.beforeCrewFault")

        click('[data-id="1"]')
        assert not js("return !!document.querySelector('#preview-hold')")
        click('[data-id="8"]')
        assert "planning horizon" in js("return document.querySelector('#hold-help').textContent")
        js("""window.holdRequests = [];
              const original = window.fetch.bind(window);
              window.fetch = (url, opts) => {
                window.holdRequests.push([String(url), opts?.method || 'GET']);
                return original(url, opts);
              };""")
        click("#preview-hold")
        wait_for(lambda: "Materials unconfirmed" in status(), "live hold result")
        result = status()
        assert all(text in result for text in ("Baseline", "With hold", "Bay", "Unscheduled", "DEMO 120008"))
        requests = js("return window.holdRequests")
        assert ["/api/scenarios/materials-hold?facility=Thornfield&visit_id=8", "GET"] in requests
        assert all(method == "GET" for _, method in requests)

        # Score the two real payloads independently of their precomputed changes.
        dated = {v["id"]: v["committed_day"] for v in workspace_before["visits"]
                 if v["facility"] == "Thornfield" and v["committed_day"] is not None}
        seen = set()
        for held in (8, 5):
            if held != 8:
                click(f'[data-id="{held}"]')
                click("#preview-hold")
                wait_for(lambda: "Materials unconfirmed" in status(), "dated visit hold")
            response = read_api(f"/api/scenarios/materials-hold?facility=Thornfield&visit_id={held}")
            altered = copy.deepcopy(workspace_before)
            next(v for v in altered["visits"] if v["id"] == held)["materials"] = "pending"
            scores, plans, fixed = [], [], []
            for snapshot, projection in ((workspace_before, response["baseline"]),
                                         (altered, response["hypothetical"])):
                validate_plan(snapshot, "Thornfield", projection)
                scores.append(sum(r["visit_id"] in dated and r["end"] + 2 <= dated[r["visit_id"]]
                                  for r in projection["rows"]))
                plans.append({r["visit_id"]: r for r in projection["rows"] if not r["fixed"]})
                fixed.append([r for r in projection["rows"] if r["fixed"]])
            assert fixed[0] == fixed[1]
            prior, later = plans
            counts = {"Start changed": 0, "Bay only": 0, "Newly placed": 0, "Newly unplaced": 0}
            classified = []
            for i in sorted(prior.keys() | later.keys()):
                if i not in prior:
                    kind = "Newly placed"
                elif i not in later:
                    kind = "Newly unplaced"
                elif prior[i]["start"] != later[i]["start"]:
                    kind = "Start changed"
                elif prior[i]["bay"] != later[i]["bay"]:
                    kind = "Bay only"
                else:
                    continue
                counts[kind] += 1
                seen.add(kind)
                classified.append([(prior.get(i) or later[i])["car"], kind])
            assert js("""return [...document.querySelectorAll('#hold-result tbody tr')]
                       .map(r=>[r.cells[0].textContent,r.cells[1].textContent])""") == classified
            assert js("return document.querySelector('.hold-counts').textContent") == " · ".join(
                f"{kind}: {count}" for kind, count in counts.items())
            assert js("return document.querySelector('.hold-deadlines').textContent") == (
                f"Modeled on time among all dated commitments: baseline {scores[0]} of {len(dated)} "
                f"→ with hold {scores[1]} of {len(dated)}.")
            assert len(dated) == 5
            print(f"Chrome hold {held}: {counts}; modeled on time {scores[0]}/{len(dated)} -> {scores[1]}/{len(dated)}")
        assert {"Start changed", "Bay only", "Newly unplaced"} <= seen
        assert workspace_before == read_api("/api/workspace")
        assert ordinary == read_api("/api/plan?facility=Thornfield")

        # Only the fault cases intercept responses. The comparison above used Axum.
        js("""const original = window.fetch.bind(window);
              window.fetch = async (url, opts) => {
                if (!String(url).includes('/materials-hold')) return original(url, opts);
                if (window.holdFault === 'error') return new Response('Scenario unavailable', {status: 503});
                const data = await (await original(url, opts)).json();
                data.hypothetical.revision++;
                return new Response(JSON.stringify(data));
              };""")
        click("#preview-hold")
        wait_for(lambda: "Workspace changed" in status(), "stale response rejection")
        assert "Baseline" not in status()
        js("window.holdFault = 'error'")
        click("#preview-hold")
        wait_for(lambda: "Preview unavailable" in status(), "server error feedback")
        assert "Baseline" not in status()
        click('[data-role="csr"]')
        assert not js("return !!document.querySelector('#preview-hold')")
        print("Chrome hold preview passed: real GET and placements, eligibility, role, stale revision, HTTP error")
        # Use Harwick's untouched ready-stage visit with a pending materials gate.
        # Both tabs share the loopback server but maintain independent UI state.
        csr_tab = call("GET", path + "/window")
        scheduler_tab = call("POST", path + "/window/new", {"type": "tab"})["handle"]
        assert csr_tab != scheduler_tab

        def switch(handle):
            call("POST", path + "/window", {"handle": handle})

        def select_visit():
            click('#facility option:nth-child(2)')
            click('[data-id="24"]')
            assert "DEMO 120024" in js("return document.querySelector('#detail h2').textContent")

        def workspace():
            with http.open("http://127.0.0.1:8080/api/workspace", timeout=5) as response:
                return json.load(response)

        def target(snapshot):
            return next(v for v in snapshot["visits"] if v["id"] == 24)

        switch(scheduler_tab)
        call("POST", path + "/url", {"url": "http://127.0.0.1:8080/"})
        wait_for(lambda: js("return document.querySelector('#facility').options.length === 3"),
                 "scheduler facility list")
        select_visit()
        def provisional(snapshot):
            stage_set = {"intake", "inspection", "estimate", "awaiting_approval", "cleaning", "ready"}
            candidates = [v for v in snapshot["visits"] if v["facility"] == "Harwick" and v["stage"] in stage_set
                          and (v["stage"] != "ready" or v["approval"] != "confirmed" or v["materials"] != "confirmed")]
            click("#provisional-demand summary")
            assert js("return document.querySelector('#provisional-demand').open")
            assert f"Harwick · workspace revision {snapshot['revision']}." in js(
                "return document.querySelector('#provisional-demand p').innerText")
            assert not js("return !!document.querySelector('#provisional-demand button, #provisional-demand [data-action]')")
            rows = js("""return Array.from(document.querySelectorAll('#provisional-demand tbody tr'),
                         tr => Array.from(tr.cells, c=>c.textContent))""")
            assert [r[:3] for r in rows] == [[v["car"], v["stage"].replace("_", " "), str(v["repair_days"])]
                                             for v in candidates]
            return {row[0]: row[3] for row in rows}

        before = workspace()
        js("""window.provisionalWrites=[];
              const original=window.fetch.bind(window);
              window.fetch=(url,opts)=>{
                  if((opts?.method || 'GET')!=='GET')window.provisionalWrites.push(String(url));
                  return original(url,opts);
              };""")
        assert provisional(before)["DEMO 120024"] == "Materials pending"
        plan_before_confirmation = read_api("/api/plan?facility=Harwick")["baseline"]
        assert 24 not in placements(plan_before_confirmation)
        assert workspace() == before
        assert target(before)["facility"] == "Harwick" and target(before)["materials"] == "pending"
        assert not js("return !!document.querySelector('#preview-hold')")
        assert not js("return !!document.querySelector('#force option[value=\"24\"]')")
        def evidence(selector):
            return js(f"return document.querySelector({json.dumps(selector)}).innerText")

        activity = '#detail section[aria-labelledby="activity-title"]'
        assert evidence("#visit-stage") == "ready"
        assert evidence("#repair-readiness") == "Materials pending"
        assert "No recorded actions for this visit." in evidence(activity)
        assert not js("return !!document.querySelector('#detail ol li')")
        original_page = js("return performance.timeOrigin")

        def run_decision(snapshot):
            click("#run")
            wait_for(lambda: js("return !!document.querySelector('#priority-brief')"), "honored decision brief")
            response = read_api("/api/plan?facility=Harwick&force=26")
            assert response["forced_applied"]
            for projection in (response["baseline"], response["proposed"]):
                validate_plan(snapshot, "Harwick", projection)
                assert projection["revision"] == snapshot["revision"]
            brief = js("return document.querySelector('#priority-brief').value")
            assert brief.splitlines()[0] == f"Next-bay priority preview · Harwick · workspace revision {snapshot['revision']}"
            baseline_rows, proposed_rows = placements(response["baseline"]), placements(response["proposed"])
            visits = [v for v in snapshot["visits"] if v["id"] == 26 or
                      baseline_rows.get(v["id"]) != proposed_rows.get(v["id"])]
            visits.sort(key=lambda v: v["id"] != 26)
            expected = [" | ".join([v["car"], placement_text(baseline_rows.get(v["id"])),
                                    placement_text(proposed_rows.get(v["id"]))]) for v in visits]
            assert brief.splitlines()[5:] == expected
            assert workspace() == snapshot
            return brief, proposed_rows

        click('#force option[value="26"]')
        original_brief, old_rows = run_decision(before)
        assert 24 not in old_rows
        # Delay delivery of one genuine scheduler command, preserving the payload
        # produced by the UI. The server will evaluate it after the CSR commit.
        js("""const send = window.fetch.bind(window);
              window.fetch = (url, opts) => {
                if (url !== '/api/command') return send(url, opts);
                window.fetch = send; // Delay only the one selected stale command.
                return new Promise((resolve, reject) => {
                  window.deliverCommand = () => send(url, opts).then(resolve, reject);
                });
              };
              document.querySelector('#note').value = 'Stale synthetic note';""")
        click('[data-action="note"]')
        wait_for(lambda: js("return typeof window.deliverCommand === 'function'"), "pending command")

        assert js("return document.querySelector('#priority-brief').value") == original_brief
        switch(csr_tab)
        select_visit()

        def queue_row(visit_id):
            return js(f"""const row=document.querySelector('#csr-queue button[data-id="{visit_id}"]').closest('tr');
                          return [row.closest('tbody').querySelector('th').textContent,
                                  ...Array.from(row.cells, c=>c.innerText)];""")

        board_visits = {v["id"]: v for v in before["visits"] if v["facility"] == "Harwick" and v["stage"] != "closed"}
        assert js("return document.querySelector('#csr-queue caption').innerText") == f"Harwick · workspace revision {before['revision']}"
        queue_groups = js("""return Array.from(document.querySelectorAll('#csr-queue tbody'),
                           g=>Array.from(g.querySelectorAll('button'), b=>Number(b.dataset.id)))""")
        assert sorted(i for group in queue_groups for i in group) == sorted(board_visits)
        for group in queue_groups:
            assert group == sorted(group, key=lambda i: (-board_visits[i]["age_days"], i))
        for visit_id, group, cue in (
            (24, "Gate follow-up", "Review materials (pending)"),
            (28, "Gate follow-up", "Review approval (pending) and materials (pending)"),
            (30, "Shop workflow", "Await shop completion of cleaning"),
            (32, "Post-repair", "Await initial Shop inspection pass"),
        ):
            v = board_visits[visit_id]
            actual = queue_row(visit_id)
            assert actual == [group, v["car"], v["stage"].replace("_", " "), cue, f"{v['age_days']}d"], actual
        assert js("return document.querySelector('#materials').value") == "pending"
        click('#materials option:last-child')
        assert js("return document.querySelector('#materials').value") == "confirmed"
        click('[data-action="materials"]')
        wait_for(lambda: workspace()["revision"] == before["revision"] + 1, "CSR commit")
        committed = workspace()
        assert target(committed)["materials"] == "confirmed"
        assert target(committed)["version"] == target(before)["version"] + 1
        assert committed["audit"][:-1] == before["audit"]
        assert all(committed["audit"][-1][k] == v for k, v in
                   {"role": "csr", "action": "materials", "visit_id": 24}.items())

        wait_for(lambda: queue_row(24)[0] == "Shop workflow", "CSR queue after materials confirmation")
        assert queue_row(24)[3] == "Ready for scheduling"
        assert js("return document.querySelector('#csr-queue caption').innerText") == f"Harwick · workspace revision {committed['revision']}"
        print("Chrome CSR queue passed: materials follow-up became ready for scheduling; cleaning and quality remained distinct.")
        switch(scheduler_tab)
        expected_status = "Connected · revision " + str(committed["revision"])
        wait_for(lambda: js("return document.querySelector('#status').textContent") == expected_status,
                 "scheduler revision poll")
        assert js("return performance.timeOrigin") == original_page
        assert not js("return !!document.querySelector('#priority-brief')")
        assert not js("return !!document.querySelector('#next-bay')")
        expected = copy.deepcopy(before)
        expected["revision"] += 1
        target(expected)["materials"] = "confirmed"
        target(expected)["version"] += 1
        expected["audit"].append(committed["audit"][-1])
        assert committed == expected
        assert "DEMO 120024" not in provisional(committed)
        plan_after_confirmation = read_api("/api/plan?facility=Harwick")["baseline"]
        def protected_rows(plan):
            return [r for r in plan["rows"] if r["fixed"] or r["visit_id"] == 23]
        assert [r for r in plan_before_confirmation["rows"] if r["visit_id"] == 23 and not r["fixed"]]
        dated_ready = next(v for v in before["visits"] if v["id"] == 23)
        assert dated_ready["committed_day"] is not None
        assert protected_rows(plan_before_confirmation) == protected_rows(plan_after_confirmation)
        released = placements(plan_after_confirmation)[24]
        assert released["end"] - released["start"] == target(before)["repair_days"]
        assert js("return window.provisionalWrites") == []
        assert workspace() == committed
        print(f"Chrome provisional demand: Harwick visit 24, {target(before)['repair_days']} estimated days, "
              f"left provisional after materials confirmation and received {released}; fixed and dated ready rows matched.")
        new_brief, new_rows = run_decision(committed)
        assert original_brief != new_brief and 24 in new_rows
        assert js("return performance.timeOrigin") == original_page
        print(f"Chrome Harwick priority 26: brief at revision {before['revision']} cleared without reload; "
              f"rerun at revision {committed['revision']} includes newly ready visit 24 at {new_rows[24]}.")
        assert evidence("#visit-stage") == "ready"
        assert evidence("#repair-readiness") == "Confirmed ready for repair"
        recorded = committed["audit"][-1]
        expected_action = (f"Revision {recorded['revision']} · {recorded['role']} · "
                           f"{recorded['action']} · {recorded['at']}")
        rows = js("return Array.from(document.querySelectorAll('#detail ol li'), e => e.innerText)")
        assert rows == [expected_action], rows
        print("Chrome visit detail passed: pending materials and empty audit became confirmed-ready "
              "with one materials action matching the persisted role, revision and timestamp.")
        assert js("return !!document.querySelector('#force option[value=\"24\"]')")
        click("#preview-hold")
        wait_for(lambda: "Materials unconfirmed" in status(), "newly eligible scheduler preview")
        assert "DEMO 120024" in status()
        js("window.deliverCommand();")
        wait_for(lambda: "Stale visit" in js("return document.querySelector('#error').textContent"),
                 "visible stale-write rejection")
        assert workspace() == committed
        print(f"Chrome two-tab workflow passed: CSR confirmed DEMO 120024; scheduler polled "
              f"revision {before['revision']} -> {committed['revision']} without reload, showed "
              "the ready option and hold preview, and reported a rejected stale write; workspace matched.")
        # Shop revises one active repair while the scheduler has a decision open.
        route = "/api/plan?facility=Harwick&force=26"
        old_plan = read_api(route)
        old_slot = placements(old_plan["baseline"])[26]
        click("#active-work summary")
        assert "DEMO 120019 · Bay 1 · 2 modeled repair days remaining" in evidence("#active-work")
        switch(csr_tab)
        click('[data-role="shop"]')
        click('[data-id="19"]')
        assert js("return document.querySelector('#found_work').value") == "2"
        js("document.querySelector('#found_work').value='9'")
        click('[data-action="found_work"]')
        wait_for(lambda: workspace()["revision"] == committed["revision"] + 1, "remaining work update")
        updated = workspace()
        event = updated["audit"][-1]
        assert (event["role"], event["action"], event["visit_id"], event["revision"]) == (
            "shop", "found_work", 19, updated["revision"])
        expected = copy.deepcopy(committed)
        expected["revision"] += 1
        repair = next(v for v in expected["visits"] if v["id"] == 19)
        repair.update(repair_days=9, version=repair["version"] + 1)
        expected["audit"].append(event)
        assert updated == expected

        switch(scheduler_tab)
        wait_for(lambda: evidence("#status") == f"Connected · revision {updated['revision']}", "shop revision poll")
        assert js("return performance.timeOrigin") == original_page
        assert not js("return !!document.querySelector('#priority-brief')")
        run_decision(updated)
        click("#active-work summary")
        assert "DEMO 120019 · Bay 1 · 9 modeled repair days remaining" in evidence("#active-work")
        changed_plan = read_api(route)
        new_slot = placements(changed_plan["baseline"])[26]
        assert new_slot["start"] > old_slot["start"]
        assert old_slot["bay"] != new_slot["bay"]
        for projection in ("baseline", "proposed"):
            fixed = next(r for r in changed_plan[projection]["rows"] if r["visit_id"] == 19)
            assert fixed["fixed"] and (fixed["bay"], fixed["start"], fixed["end"]) == (1, 0, 9)
        assert workspace() == updated
        print(f"Shop remaining days 2 -> 9 in bay 1; scheduler baseline for DEMO 120026: {old_slot} -> {new_slot}.")
        switch(csr_tab)
        click('[data-role="csr"]')
        js("""window.queueWrites = [];
              const send = window.fetch.bind(window);
              window.fetch = (url, opts) => {
                if ((opts?.method || 'GET') !== 'GET') window.queueWrites.push(String(url));
                return send(url, opts);
              };""")
        switch(scheduler_tab)

        def check_queue_cue(visit_id, expected_cue):
            snapshot = workspace()
            switch(csr_tab)
            caption = f"Harwick · workspace revision {snapshot['revision']}"
            wait_for(lambda: evidence("#csr-queue caption") == caption, "CSR queue poll " + caption)
            row = queue_row(visit_id)
            assert row[0] == "Post-repair" and row[3] == expected_cue, (caption, row)
            assert js("return window.queueWrites") == []
            assert workspace() == snapshot
            switch(scheduler_tab)

        check_intake(click, js, read_api, wait_for, check_queue_cue)

        # Harwick includes extended active work, a closed dated visit and unplaced work.
        manager_snapshot = workspace()
        js("""window.managerFetch = window.fetch; window.managerRequests = [];
              window.fetch = async (url, opts) => {
                window.managerRequests.push([String(url), opts?.method || 'GET']);
                if (!String(url).startsWith('/api/plan?') || !window.managerFault)
                    return window.managerFetch(url, opts);
                if (window.managerFault === 'failure') return new Response('Synthetic failure', {status:503});
                const data = await (await window.managerFetch(url, opts)).json();
                data.baseline.revision++;
                return new Response(JSON.stringify(data));
              };""")
        click('[data-role="control"]')
        click('#facility option:nth-child(2)')
        click("#refresh-commitments")
        wait_for(lambda: js("return document.querySelector('#commitment-result')?.innerText.includes('Harwick · workspace')"),
                 "Harwick commitment view")
        served = read_api("/api/plan?facility=Harwick")["baseline"]
        assert served["revision"] == manager_snapshot["revision"]
        slots = {r["visit_id"]: r for r in served["rows"]}
        reasons = {e["visit_id"]: e["reason"] for e in served["exceptions"]}
        dated = sorted((v for v in manager_snapshot["visits"]
                        if v["facility"] == "Harwick" and v["committed_day"] is not None),
                       key=lambda v: (v["committed_day"], v["id"]))
        expected_rows = []
        totals = {"Modeled on time": 0, "Modeled late": 0, "No repair placement": 0, "Post-repair": 0}
        historical = 0
        for v in dated:
            slot = slots.get(v["id"])
            if slot:
                estimate = slot["end"] + 2
                outcome = "Modeled late" if estimate > v["committed_day"] else "Modeled on time"
                evidence_text = f"Bay {slot['bay']}"
            else:
                estimate, outcome = "Unknown", "No repair placement"
                evidence_text = reasons.get(v["id"], "No placement or reason recorded")
            if v["stage"] == "closed":
                assert not slot
                historical += 1
                outcome, evidence_text = "Historical · closed", "Departure unverified"
            else:
                if v["stage"] in {"quality", "disposition"}:
                    assert not slot
                    outcome = "Post-repair"
                totals[outcome] += 1
            expected_rows.append([f"{v['car']} · visit {v['id']}", v["stage"].replace("_", " "),
                                  str(v["committed_day"]), str(estimate), outcome, evidence_text])
        assert historical and totals["Modeled late"] and totals["Modeled on time"] and totals["No repair placement"]
        assert historical + sum(totals.values()) == len(dated)
        assert js("""return Array.from(document.querySelectorAll('#commitment-result tbody tr'),
                         row=>Array.from(row.cells, cell=>cell.textContent))""") == expected_rows
        expected_counts = (f"{len(dated)} dated commitments · Current (open visits): {sum(totals.values())}"
                           f" · Historical (closed visits): {historical}")
        current_status = "Current commitments by status · " + " · ".join(f"{k}: {n}" for k,n in totals.items())
        assert js("return document.querySelector(\x27#commitment-counts\x27).nextElementSibling.textContent") == current_status
        assert js("return document.querySelector('#commitment-counts').textContent") == expected_counts
        for fault, message in (("stale", "Workspace changed"), ("failure", "Commitment view unavailable")):
            js(f"window.managerFault='{fault}'")
            click("#refresh-commitments")
            wait_for(lambda: js("return document.querySelector('#commitment-result').innerText").startswith(message),
                     message)
            assert not js("return !!document.querySelector('#commitment-counts, #commitment-result table')")
        js("window.managerFault=null")
        click("#refresh-commitments")
        wait_for(lambda: js("return document.querySelector('#commitment-counts')?.textContent") == expected_counts,
                 "restored commitment view")
        assert all(method == "GET" for _, method in js("return window.managerRequests"))
        assert workspace() == manager_snapshot
        print("Chrome Control tower Harwick:", expected_counts, "; closed, stale, failure and no-write checks passed.")
    finally:
        call("DELETE", path)


if __name__ == "__main__":
    driver = shutil.which("chromedriver")
    if driver:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with tempfile.TemporaryDirectory() as profile:
            process = subprocess.Popen([driver, "--port=" + str(port)], stdout=subprocess.DEVNULL)
            try:
                exercise("http://127.0.0.1:" + str(port), profile)
            finally:
                process.terminate()
                process.wait(timeout=10)
    elif os.environ.get("GITHUB_ACTIONS"):
        raise RuntimeError("ChromeDriver unavailable on the browser-test runner")
    else:
        print("Browser check skipped: ChromeDriver unavailable")

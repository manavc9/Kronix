"""KRX-022: run against the isolated loopback fixture started by readiness_workflow."""
import copy
import json
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from validate_plan import validate_plan


def api(path, body=None, rejection=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request("http://127.0.0.1:8080" + path, data, {"Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({})).open(req, timeout=5) as response:
            assert rejection is None, "unexpected success"
            return json.load(response)
    except HTTPError as err:
        assert err.code == 400 and rejection and rejection in err.read().decode()
        return None


def check(estimate):
    workspace = "/api/workspace"
    plan = "/api/plan?facility=Thornfield"
    before = api(workspace)
    assert before["revision"] == 0 and before["audit"] == []
    a, b, c = before["visits"]
    assert [v["id"] for v in (a, b, c)] == [1, 3, 6]
    assert (a["stage"], a["bay"], a["repair_days"]) == ("repair", 1, 2)
    assert (b["stage"], b["approval"], b["materials"], b["committed_day"]) == ("ready", "confirmed", "confirmed", 7)
    assert (c["stage"], c["approval"], c["materials"], c["repair_days"]) == ("ready", "confirmed", "pending", estimate)

    def ordinary(state):
        projection = api(plan)["baseline"]
        validate_plan(state, "Thornfield", projection)
        rows = {r["visit_id"]: r for r in projection["rows"]}
        assert (rows[1]["bay"], rows[1]["start"], rows[1]["end"], rows[1]["fixed"]) == (1, 0, 2, True)
        assert (rows[3]["start"], rows[3]["end"], rows[3]["ship_ready"], rows[3]["late"]) == (2, 5, 7, False)
        return projection, rows

    initial, rows = ordinary(before)
    assert set(rows) == {1, 3}
    assert [(e["visit_id"], e["reason"]) for e in initial["exceptions"]] == [(6, "Materials unconfirmed")]
    api(plan + "&force=6", rejection="not confirmed ready")
    command = dict(visit_id=6, expected_version=0, role="shop")
    for action, value in (("start", "1"), ("found_work", "4")):
        api("/api/command", dict(command, action=action, value=value), "Action not allowed")
    assert api(workspace) == before and api(plan)["baseline"] == initial
    print(f"Estimate {estimate}d, revision 0: A fixed [0,2), B [2,5) due 7, C pending and excluded.")
    if estimate != 1:
        return

    confirm = dict(command, role="csr", action="materials", value="confirmed")
    after = api("/api/command", confirm)
    expected = copy.deepcopy(before)
    expected["revision"] = 1
    expected["visits"][2].update(materials="confirmed", version=1)
    event = after["audit"][-1]
    assert event == dict(revision=1, visit_id=6, role="csr", action="materials", at=event["at"]) and event["at"]
    expected["audit"].append(event)
    assert after == expected
    eligible, rows = ordinary(after)
    assert (rows[6]["start"], rows[6]["end"], rows[6]["fixed"]) == (5, 6, False)
    assert eligible["exceptions"] == []
    api("/api/command", confirm, "Stale visit")
    assert api(workspace) == expected and api(plan)["baseline"] == eligible
    print("One-day fixture revision 1: CSR confirmation alone admits C at [5,6); duplicate command rejected.")


if __name__ == "__main__":
    check(int(sys.argv[1]))

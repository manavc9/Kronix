"""Two distinct ready visits and two free bays compete for Thornfield's last crew."""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from estimate_boundary import api
from validate_plan import validate_plan


def check():
    state = api("/api/workspace")
    visits = {v["id"]: v for v in state["visits"] if v["facility"] == "Thornfield"}
    facility = next(f for f in state["facilities"] if f["name"] == "Thornfield")
    occupied = {v["bay"] for v in visits.values() if v["stage"] == "repair"}
    assert occupied == {1, 2} and (facility["bays"], facility["crews"]) == (4, 3)
    bays = {3: 3, 4: 4}
    barrier = Barrier(2, timeout=10)

    def start(visit_id):
        v = visits[visit_id]
        assert v["stage"] == "ready" and v["approval"] == v["materials"] == "confirmed"
        command = dict(role="shop", action="start", visit_id=visit_id,
                       expected_version=v["version"], value=str(bays[visit_id]))
        request = Request("http://127.0.0.1:8080/api/command", json.dumps(command).encode(),
                          {"Content-Type": "application/json"})
        client = build_opener(ProxyHandler({}))
        barrier.wait()
        try:
            with client.open(request, timeout=5) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, error.read().decode()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(zip(bays, pool.map(start, bays)))
    assert sorted(code for code, _ in results.values()) == [200, 400], results
    winner = next(i for i in bays if results[i][0] == 200)
    loser = next(i for i in bays if i != winner)
    assert "Bay or crew unavailable" in results[loser][1]
    after = api("/api/workspace")
    assert after == results[winner][1]
    event = after["audit"][-1]
    state["revision"] += 1
    assert event == dict(revision=state["revision"], visit_id=winner,
                         role="shop", action="start", at=event["at"]) and event["at"]
    state["audit"].append(event)
    visits[winner].update(stage="repair", bay=bays[winner], version=visits[winner]["version"] + 1)
    assert state == after

    plan = api("/api/plan?facility=Thornfield")["baseline"]
    validate_plan(after, "Thornfield", plan)
    fixed = {r["visit_id"]: r["bay"] for r in plan["rows"] if r["fixed"]}
    assert fixed == {1: 1, 2: 2, winner: bays[winner]}
    print(f"Shop last-crew race: visit {winner} started; visit {loser} refused for capacity; "
          "one new fixed placement and one audit entry.")


if __name__ == "__main__":
    check()

"""Chạy: demo/.venv/bin/python -m pytest demo/backend -q  (cần dữ liệu lượt chạy cuối, không gọi mô hình)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import app as backend  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

SAND = backend.EXAMPLES[0]["lineage_id"]


@pytest.fixture(scope="module")
def client():
    async def skip():
        pass
    backend.warm_up = skip  # không nạp 2,5 GB vectơ
    with TestClient(backend.app) as c:
        yield c


def test_every_example_replays_the_logged_verification(client):
    for e in client.get("/api/examples").json():
        for day in e["dates"]:
            for system in backend.SAVED_SYSTEMS:
                r = client.get("/api/saved", params={"lineage_id": e["lineage_id"], "as_of": day, "system": system})
                assert r.status_code == 200, (e["title"], day, system, r.text)


def test_answer_follows_the_date(client):
    def ask(day, system="vilexgraph"):
        return client.get("/api/saved", params={"lineage_id": SAND, "as_of": day, "system": system}).json()
    before, after = ask("2025-02-28"), ask("2025-03-01")
    assert "7 giờ" in before["answer"] and "19 giờ" in after["answer"]
    cited = [next(e for e in r["evidence"] if e["cited"]) for r in (before, after)]
    assert [e["location"] for e in cited] == ["Khoản 1 Điều 9"] * 2
    assert [e["ordinal"] for e in cited] == [1, 2] and all(e["in_force"] for e in cited)
    assert "19 giờ" in ask("2025-02-28", "hybrid")["answer"]


def test_provision_timeline_shows_ancestor_repeal(client):
    sand = client.get(f"/api/provisions/{SAND}").json()
    assert [v["effective"] for v in sand["versions"]] == [[["2020-04-10", "2025-03-01"]], [["2025-03-01", None]]]
    clause = client.get(f"/api/provisions/{backend.EXAMPLES[3]['lineage_id']}").json()["versions"][0]
    assert clause["local"][1] is None and clause["effective"][0][1] == "2016-07-01"
    assert clause["ended_by"] == "ancestor"


def test_saved_result_carries_the_gold_answer(client):
    e = backend.EXAMPLES[2]
    states = {}
    for system in backend.SAVED_SYSTEMS:
        r = client.get("/api/saved", params={"lineage_id": e["lineage_id"], "as_of": e["dates"][1], "system": system}).json()
        assert r["gold"] == {"answerable": False, "answer": None}
        states[system] = r["state"]
    assert states == {"vilexgraph": "expired", "hybrid": "in_force"}


def test_bad_input_and_not_ready(client):
    assert client.post("/api/ask", json={"question": "Quy định gì?", "as_of": "2021-02-30"}).status_code == 422
    assert client.post("/api/ask", json={"question": "Quy định gì?", "as_of": "2021-02-28"}).status_code == 503
    assert client.get("/api/provisions/provision:khong-co").status_code == 404

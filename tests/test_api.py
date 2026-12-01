from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from app.main import PAGES, app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("HADAMARD_DB", str(tmp_path / "test.sqlite3"))
    with TestClient(app) as session:
        yield session


def finished(client, ident):
    deadline = monotonic() + 10
    while monotonic() < deadline:
        record = client.get(f"/api/experiments/{ident}/status").json()
        if record["status"] not in {"queued", "running"}:
            return record
        sleep(0.02)
    raise AssertionError("Experiment did not terminate")


def test_pages_and_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/assets/plotly.js").status_code == 200
    for page in PAGES:
        assert client.get("/lab/" + page).status_code == 200


def test_matrix_code_and_invalid_inputs(client):
    assert client.post("/api/matrices/generate", json={"order": 512}).status_code == 422
    assert client.post("/api/matrices/validate", json=[[1, 1], [1, -1]]).json()["orthogonal"]
    assert client.post("/api/matrices/import", json={"csv": "1,1\n1,-1"}).json()["orthogonal"]
    assert client.post("/api/matrices/export", json={}).text.startswith("1,1,1,1")
    assert client.post("/api/codes/analyze", json={}).json()["parameters"]["d"] == 4
    for fmt in ["txt", "csv"]:
        assert "00000000" in client.post("/api/codes/export", json={"format": fmt}).text
    assert client.post("/api/encode", json={"message": "Я"}).json()["original_length"] == 16
    assert client.post("/api/decode", json={"received": "0000000?"}).json()["index"] == 0
    assert client.post("/api/decode", json={"received": "abc"}).status_code == 422
    assert client.post("/api/decode", json={"received": "1e308 " * 8, "format": "soft"}).status_code == 422
    assert client.post("/api/channels/simulate", json={"channel": {"p": 0}}).json()["match"]


def test_persistence_exports_and_repeat(client):
    request = {"trials": 32, "points": 2, "blocks_per_message": 2}
    response = client.post("/api/experiments", json=request)
    assert response.status_code == 202
    ident = response.json()["id"]
    result = finished(client, ident)
    assert result["status"] == "completed" and result["progress"] == 1
    assert len(result["results"]) == 2
    assert client.get("/api/experiments?family=rm&status=completed").json()[0]["id"] == ident
    assert client.get("/api/dashboard").json()["completed"] == 1
    assert client.get(f"/api/export/{ident}?format=json").json()["id"] == ident
    assert "ber_after" in client.get(f"/api/export/{ident}?format=csv").text
    assert client.get(f"/api/export/{ident}?format=pdf").content.startswith(b"%PDF")
    again = client.post(f"/api/experiments/{ident}/repeat").json()["id"]
    assert finished(client, again)["settings"] == result["settings"]
    with TestClient(app) as reopened:
        assert reopened.get(f"/api/experiments/{ident}").json() == result
        assert reopened.delete(f"/api/experiments/{ident}").status_code == 204
        assert reopened.get(f"/api/experiments/{ident}").status_code == 404


def test_compare_and_stop(client):
    response = client.post(
        "/api/compare",
        json={
            "runs": [
                {"code": {"family": "rm"}, "trials": 4000, "points": 4},
                {"code": {"family": "hamming"}, "trials": 8, "points": 2},
            ]
        },
    )
    assert response.status_code == 202
    first, second = [record["id"] for record in response.json()]
    assert client.post(f"/api/experiments/{first}/cancel").status_code == 200
    assert finished(client, first)["status"] == "cancelled"
    assert finished(client, second)["status"] == "completed"

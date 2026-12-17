import pytest
from fastapi.testclient import TestClient
from app import db, main
from app.flow import EvalState
from app.schemas import Competitor, CompetitionReport, Verdict

IDEA = dict(title="PlantPal", target_customer="Urban millennials",
            description="An app that identifies houseplant diseases from photos and suggests treatments for apartment dwellers.")

def fake_flow(idea, run_id):
    return EvalState(run_id=run_id, idea=idea, status="awaiting_approval",
        competition=CompetitionReport(competitors=[Competitor(name="Acme", url="https://acme.example", positioning="x")],
                                      gaps=["g"], moat="m"),
        verdict=Verdict(scores={"market": 6, "competition": 5, "technical": 7, "business": 6},
                        recommendation="pivot", rationale="r", assumptions_to_validate=["a"]))

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setattr(main, "run_flow", fake_flow)
    with TestClient(main.app) as c:
        yield c

def _competitor_rows():
    with db.conn() as c:
        return c.execute("SELECT COUNT(*) FROM competitors").fetchone()[0]

def test_invalid_input_returns_422(client):
    assert client.post("/evaluations", json={**IDEA, "description": "short"}).status_code == 422

def test_full_lifecycle_and_gate(client):
    rid = client.post("/evaluations", json=IDEA).json()["run_id"]
    d = client.get(f"/evaluations/{rid}").json()
    assert d["status"] == "awaiting_approval"
    assert _competitor_rows() == 0                                   # nothing written before approval
    assert client.get(f"/evaluations/{rid}/export").status_code == 409  # no export before approval
    r = client.post(f"/evaluations/{rid}/decision", json={"action": "approve", "reviewer": "Asha"})
    assert r.json()["status"] == "approved"
    assert _competitor_rows() == 1                                   # write happens only now
    assert "PlantPal" in client.get(f"/evaluations/{rid}/export").text
    assert client.get(f"/evaluations/{rid}").json()["audit"][0]["who"] == "Asha"

def test_double_approval_rejected(client):
    rid = client.post("/evaluations", json=IDEA).json()["run_id"]
    body = {"action": "approve", "reviewer": "Asha"}
    assert client.post(f"/evaluations/{rid}/decision", json=body).status_code == 200
    assert client.post(f"/evaluations/{rid}/decision", json=body).status_code == 409
    assert _competitor_rows() == 1                                   # not written twice

def test_reject_writes_nothing(client):
    rid = client.post("/evaluations", json=IDEA).json()["run_id"]
    client.post(f"/evaluations/{rid}/decision", json={"action": "reject", "reviewer": "Asha"})
    assert _competitor_rows() == 0
    assert client.get(f"/evaluations/{rid}/export").status_code == 409

def test_unknown_run_404(client):
    assert client.get("/evaluations/nope").status_code == 404

def test_busy_server_returns_429(client, monkeypatch):
    monkeypatch.setattr(main, "_slots", __import__("threading").BoundedSemaphore(0))
    assert client.post("/evaluations", json=IDEA).status_code == 429
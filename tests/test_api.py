"""API and service tests. Replay only: no LLM, no processed data, no network."""
import pytest
from fastapi.testclient import TestClient

from src import service
from src.api.app import app

client = TestClient(app)


def test_health_and_samples():
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["replays"] >= 3
    s = client.get("/samples").json()
    assert s["note"] and {x["label"] for x in s["samples"]} >= {"Machine down", "Network disconnection", "Disk full"}


@pytest.mark.parametrize("provider", ["local", "hosted"])
def test_replay_is_labelled_replayed_and_complete(provider):
    sid = service.list_samples()[0]["session_id"]
    r = client.post("/triage", json={"session_id": sid, "provider": provider}).json()
    assert r["mode"] == "replayed" and r["split"] == "test"
    assert [st["node"] for st in r["steps"]] == ["parse", "retrieve", "hypothesize", "verify", "report"]
    assert r["incident"]["clusters"] and r["incident"]["passages"]
    # every accepted hypothesis cites lines that are shown in the incident
    shown = {ln["line_id"] for c in r["incident"]["clusters"] for ln in c["lines"]}
    for a in r["report"]["accepted"]:
        assert all(e["line_id"] in shown for e in a["hypothesis"]["evidence"])
    assert any("loghub" in n.lower() for n in r["notices"])


def test_replay_file_cannot_claim_live(tmp_path, monkeypatch):
    d = tmp_path / "replays" / "local"
    d.mkdir(parents=True)
    (d / "x_1.json").write_text('{"mode": "live", "session_id": "x_1"}')
    monkeypatch.setattr(service, "DEMO", tmp_path)
    assert service.load_replay("x_1", "local")["mode"] == "replayed"


def test_bad_inputs():
    assert client.post("/triage", json={"session_id": "../../.env", "provider": "local"}).status_code == 404
    assert client.post("/triage", json={"session_id": "nope", "provider": "local"}).status_code == 404
    assert client.post("/triage", json={"session_id": "x", "provider": "gpt"}).status_code == 422


def test_live_is_off_by_default(monkeypatch):
    monkeypatch.delenv("TRIAGE_ALLOW_LIVE", raising=False)
    r = client.post("/triage", json={"session_id": "x", "provider": "local", "mode": "live"})
    assert r.status_code == 503


def test_results_sections_parse():
    secs = client.get("/results").json()["sections"]
    keys = {s["key"] for s in secs}
    assert "verifier_test_final" in keys and "rootcause_test_local_v2_final" in keys
    assert all(s["command"].startswith("python ") and "\n" not in s["title"] for s in secs)
    # a protocol note written above the command line stays with its section
    assert "Protocol note" in next(s for s in secs if s["key"] == "retrieval_test")["markdown"]

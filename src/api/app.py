"""FastAPI backend: /health, /samples, /triage, /results.

Run: .venv/Scripts/python.exe -m uvicorn src.api.app:app --port 8000
Every /triage response has "mode": "replayed" or "live". Replays need nothing but demo_cache/; live runs need
TRIAGE_ALLOW_LIVE=1, the processed data and an LLM (see src/service.py).
"""
from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from src import service

app = FastAPI(title="Incident-Triage Copilot", version="0.6.0",
              description="Ranked, evidence-cited root-cause hypotheses for Hadoop job logs (Loghub). "
                          "Responses state whether a run is replayed or live.")


class TriageRequest(BaseModel):
    session_id: str
    provider: Literal["local", "hosted"] = "hosted"
    mode: Literal["replay", "live"] = "replay"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "replays": len(service.list_samples()), "live": service.live_status()}


@app.get("/samples")
def samples() -> dict:
    return {"note": service.samples_note(), "samples": service.list_samples()}


@app.post("/triage")
def triage(req: TriageRequest) -> dict:
    try:
        if req.mode == "replay":
            return service.load_replay(req.session_id, req.provider)
        return service.run_live(req.session_id, req.provider)
    except service.NotFound as e:
        raise HTTPException(404, f"not found: {e}") from None
    except service.LiveUnavailable as e:
        raise HTTPException(503, f"live mode unavailable: {e}") from None


@app.get("/results")
def results() -> dict:
    return {"source": "docs/results.md", "sections": service.results_sections()}

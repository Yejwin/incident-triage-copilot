"""Service layer shared by the FastAPI backend and the Streamlit UI.

Two run modes, and the result always says which one produced it:
  replayed  a stored run from demo_cache/replays/. These are the final test-set runs, rebuilt from the on-disk LLM
            cache by scripts/build_replays.py. No model, data or network is needed, so the public demo works offline.
  live      the LangGraph pipeline runs now (needs the processed data, the retrieval index and an LLM). LLM calls
            whose exact inputs ran before are still served from the on-disk cache; the result counts them.
Live mode is off unless TRIAGE_ALLOW_LIVE=1, so a public deployment never spends the owner's API quota.

Heavy imports (torch, faiss, langgraph) happen only in live mode, so the replay-only demo stays small.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo_cache"
RESULTS_MD = ROOT / "docs" / "results.md"
PROVIDERS = ("local", "hosted")

LOGHUB_NOTICE = ("Log lines: Loghub Hadoop dataset (https://github.com/logpai/loghub), free for research or academic "
                 "work. Cite: J. Zhu, S. He, P. He, J. Liu, M. R. Lyu. Loghub: A Large Collection of System Log "
                 "Datasets for AI-driven Log Analytics. ISSRE 2023. Full notice: demo_cache/LOGHUB_LICENSE.txt.")
APACHE_NOTICE = ("Passages: Apache Hadoop documentation, Apache License 2.0 "
                 "(https://github.com/apache/hadoop, commit 84f6d39); source path shown on each passage.")


class NotFound(KeyError):
    pass


class LiveUnavailable(RuntimeError):
    pass


# ---- serialisation (shared by replays and live runs) -------------------------------------------------------------
def serialize(state: dict, single: dict | None, meta: dict) -> dict:
    """A pipeline state -> plain JSON the UI and API render. `meta` carries mode, provider, model, label, ..."""
    return {**meta,
            "session_id": state["session_id"],
            "incident": state["incident"].model_dump(),
            "hypotheses": state["hypotheses"].model_dump(),
            "report": state["report"],
            "steps": state["steps"],
            "single_agent": None if single is None else {"report": single["report"], "steps": single["steps"]},
            "notices": [LOGHUB_NOTICE, APACHE_NOTICE]}


# ---- replay ------------------------------------------------------------------------------------------------------
def list_samples() -> list[dict]:
    p = DEMO / "samples.json"
    return json.loads(p.read_text(encoding="utf-8"))["samples"] if p.exists() else []


def samples_note() -> str:
    p = DEMO / "samples.json"
    return json.loads(p.read_text(encoding="utf-8")).get("note", "") if p.exists() else ""


def load_replay(session_id: str, provider: str) -> dict:
    if provider not in PROVIDERS or not re.fullmatch(r"[A-Za-z0-9_]+", session_id):
        raise NotFound(f"{provider}/{session_id}")
    p = DEMO / "replays" / provider / f"{session_id}.json"
    if not p.exists():
        raise NotFound(f"no replay for {provider}/{session_id}")
    run = json.loads(p.read_text(encoding="utf-8"))
    run["mode"] = "replayed"   # set here, whatever the file says: a stored run is never shown as live
    return run


# ---- live --------------------------------------------------------------------------------------------------------
def live_allowed() -> bool:
    return os.environ.get("TRIAGE_ALLOW_LIVE") == "1"


def _ollama_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def live_status() -> dict:
    """What a live run would need, without importing the heavy stack."""
    data_ok = (ROOT / "data" / "processed" / "hadoop" / "lines.parquet").exists() and \
              (ROOT / "data" / "processed" / "corpus" / "index" / "dense.faiss").exists()
    out = {"allowed": live_allowed(), "data": data_ok, "providers": {}}
    if not out["allowed"]:
        return out
    from src.llm.client import _load_env_key, load_llm_config
    cfg = load_llm_config()["providers"]
    out["providers"] = {"local": _ollama_up(cfg["local"].get("ollama_url", "http://127.0.0.1:11434")),
                        "hosted": bool(_load_env_key("GEMINI_API_KEY"))}
    return out


@lru_cache(maxsize=1)
def _stack():
    from src.parsing.dataset import HadoopData
    from src.retrieval.search import Retriever
    D = HadoopData()
    R = Retriever.load(ROOT / "data" / "processed" / "corpus")
    return D, R, {pid: p["text"] for pid, p in R.by_id.items()}


def run_live(session_id: str, provider: str, prompt_version: str = "v2") -> dict:
    st = live_status()
    if not st["allowed"]:
        raise LiveUnavailable("live mode is off (set TRIAGE_ALLOW_LIVE=1)")
    if not st["data"]:
        raise LiveUnavailable("processed data or retrieval index missing (run the data scripts)")
    if not st["providers"].get(provider):
        raise LiveUnavailable(f"provider '{provider}' not available (Ollama not running or no API key)")
    from src.agents.hypothesis import HypothesisAgent
    from src.agents.pipeline import build_graph, run_multi_agent
    from src.llm.client import LLMClient
    from src.verifier.layer2 import EntailmentJudge
    from scripts.eval_rootcause import AGENT_PARAMS, JUDGE_PARAMS
    D, R, corpus = _stack()
    if session_id not in D.by_id:
        raise NotFound(session_id)
    agent = HypothesisAgent(LLMClient.from_config(provider), n=3, params=AGENT_PARAMS[provider],
                            prompt_version=prompt_version)
    judge = EntailmentJudge(LLMClient.from_config(provider), JUDGE_PARAMS[provider])
    state = run_multi_agent(build_graph(D, R, agent, judge, corpus), session_id)
    s = D.by_id[session_id]
    calls = sum(x["llm_calls"] for x in state["steps"])
    cached = sum(x["cached_calls"] for x in state["steps"])
    return serialize(state, None, {
        "mode": "live", "provider": provider, "agent_model": f"{agent.client.provider}/{agent.client.model}",
        "judge_model": f"{judge.client.provider}/{judge.client.model}", "prompt_version": prompt_version,
        "label": s.get("label"), "split": s.get("split"),
        "live_note": f"{cached} of {calls} LLM calls were served from the on-disk cache (same inputs ran before)."})


# ---- results -----------------------------------------------------------------------------------------------------
_SEC = re.compile(r"<!-- BEGIN (\S+) -->\n## ([^\n]*)\n\n(.*?)Command: `([^`]*)`  \nGenerated: (\S+)\n\n(.*?)\n"
                  r"<!-- END \1 -->", re.S)


def results_sections() -> list[dict]:
    """The generated sections of docs/results.md, in file order: key, title, command, generated date, markdown
    (with any protocol note that precedes the command kept at the top)."""
    if not RESULTS_MD.exists():
        return []
    return [{"key": k, "title": t, "command": c, "generated": g, "markdown": (pre.strip() + "\n\n" + b).strip()}
            for k, t, pre, c, g, b in _SEC.findall(RESULTS_MD.read_text(encoding="utf-8"))]

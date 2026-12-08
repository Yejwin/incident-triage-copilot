"""Multi-agent pipeline as a LangGraph state graph, and the single-agent baseline.

  parse -> retrieve -> hypothesize -> verify -> report

Each node records its wall time and LLM token usage in the state, for the cost/latency evaluation.
The single-agent baseline gets the same inputs (clusters + passages) and the same prompt, in one LLM call, with no
verifier: comparing the two measures what the verifier adds.
"""
from __future__ import annotations

import time
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from src.agents.hypothesis import HypothesisAgent, parse_session, retrieve_passages
from src.agents.schemas import HypothesisSet, Incident
from src.verifier.layer2 import EntailmentJudge
from src.verifier.verify import Verdict, verify


class TriageState(TypedDict, total=False):
    session_id: str
    incident: Incident
    hypotheses: HypothesisSet
    verdicts: list[Verdict]
    report: dict
    steps: list[dict]       # [{node, seconds, llm_calls, input_tokens, output_tokens, cached_calls}]


def _usage(results) -> dict:
    return {"llm_calls": len(results), "cached_calls": sum(r.cached for r in results),
            "input_tokens": sum(r.input_tokens or 0 for r in results),
            "output_tokens": sum(r.output_tokens or 0 for r in results),
            "llm_latency_s": round(sum(r.latency_s for r in results), 3)}


class _Recorder:
    """Wraps an LLM client to collect the results of the calls a node makes."""
    def __init__(self, client):
        self.client, self.results = client, []

    def __getattr__(self, name):
        return getattr(self.client, name)

    def complete(self, *a, **kw):
        r = self.client.complete(*a, **kw)
        self.results.append(r)
        return r

    def complete_json(self, *a, **kw):
        r = self.client.complete_json(*a, **kw)
        self.results.append(r)
        return r


def report_dict(state: TriageState) -> dict:
    hs, vs = state["hypotheses"], state.get("verdicts") or []
    out = {"session_id": state["session_id"], "insufficient_evidence": hs.insufficient_evidence,
           "accepted": [], "rejected": []}
    for i, h in enumerate(hs.hypotheses):
        v = vs[i] if i < len(vs) else None
        shown = v.hypothesis if v is not None and v.hypothesis is not None else h
        item = {"hypothesis": shown.model_dump(),
                "verifier": None if v is None else {
                    "fix_removed": v.fix_removed,
                    "layer1_failed": v.layer1.failed,
                    "layer2": None if v.layer2 is None else v.layer2.model_dump(),
                    "reasons": v.reasons, "warnings": v.warnings}}
        (out["accepted"] if v is None or v.accepted else out["rejected"]).append(item)
    for rank, item in enumerate(out["accepted"], 1):
        item["final_rank"] = rank
    return out


def build_graph(data, retriever, agent: HypothesisAgent, judge: EntailmentJudge | None, corpus: dict[str, str]):
    def timed(name, fn):
        def node(state: TriageState) -> dict:
            t0 = time.perf_counter()
            update, results = fn(state)
            step = {"node": name, "seconds": round(time.perf_counter() - t0, 3), **_usage(results)}
            return {**update, "steps": (state.get("steps") or []) + [step]}
        return node

    def parse(s):
        return {"incident": parse_session(s["session_id"], data)}, []

    def retrieve(s):
        return {"incident": retrieve_passages(s["incident"], retriever)}, []

    def hypothesize(s):
        rec = _Recorder(agent.client)
        hs, _ = HypothesisAgent(rec, agent.n, agent.params, agent.prompt_version).run(s["incident"])
        return {"hypotheses": hs}, rec.results

    def verify_node(s):
        lines = {ln["line_id"]: ln["raw"] for ln in data.lines(s["session_id"])}
        rec = _Recorder(judge.client) if judge else None
        j = EntailmentJudge(rec, judge.params) if judge else None
        vs = [verify(h, s["incident"], lines, corpus, j) for h in s["hypotheses"].hypotheses]
        return {"verdicts": vs}, rec.results if rec else []

    def report(s):
        return {"report": report_dict(s)}, []

    g = StateGraph(TriageState)
    for name, fn in [("parse", parse), ("retrieve", retrieve), ("hypothesize", hypothesize),
                     ("verify", verify_node), ("report", report)]:
        g.add_node(name, timed(name, fn))
    g.set_entry_point("parse")
    g.add_edge("parse", "retrieve")
    g.add_edge("retrieve", "hypothesize")
    g.add_edge("hypothesize", "verify")
    g.add_edge("verify", "report")
    g.add_edge("report", END)
    return g.compile()


def run_multi_agent(graph, session_id: str) -> TriageState:
    return graph.invoke({"session_id": session_id, "steps": []})


def run_single_agent(session_id: str, data, retriever, agent: HypothesisAgent) -> dict[str, Any]:
    """Baseline: same inputs, one LLM call, no verifier. Every hypothesis is 'accepted'."""
    t0 = time.perf_counter()
    inc = retrieve_passages(parse_session(session_id, data), retriever)
    t1 = time.perf_counter()
    hs, r = agent.run(inc)
    state = {"session_id": session_id, "incident": inc, "hypotheses": hs, "verdicts": []}
    return {**state, "report": report_dict(state),
            "steps": [{"node": "parse+retrieve", "seconds": round(t1 - t0, 3), **_usage([])},
                      {"node": "single_llm", "seconds": round(time.perf_counter() - t1, 3), **_usage([r])}]}

"""End-to-end LangGraph pipeline on a toy session, with fake LLM responses (no network)."""
import json
from pathlib import Path

from src.agents.hypothesis import HypothesisAgent
from src.agents.pipeline import build_graph, run_multi_agent, run_single_agent
from src.llm.client import LLMClient
from src.parsing.signals import NormalProfile
from src.retrieval.search import Hit
from src.verifier.layer2 import EntailmentJudge

LINES = [
    {"line_id": "j#L1", "template_id": "T1", "level": "INFO", "message": "Started", "raw": "INFO Started job",
     "is_continuation": False},
    {"line_id": "j#L2", "template_id": "T2", "level": "ERROR", "message": "x",
     "raw": "ERROR ipc.Client: java.net.NoRouteToHostException: No route to host", "is_continuation": False},
]


class Data:
    profile = NormalProfile(n_normal=10)
    templates = {"T1": {"template": "Started job"}, "T2": {"template": "NoRouteToHostException: No route to host"}}

    def lines(self, sid):
        return LINES


class Ret:
    by_id = {"doc:net#0": {"passage_id": "doc:net#0", "title": "Net", "section": "", "source_path": "x",
                           "text": "A NoRouteToHostException means the host is unreachable. Check the network cable."}}

    def search(self, q, mode, k):
        return [Hit("doc:net#0", 1.0, 0)]


def hyp(line_id, quote):
    return {"insufficient_evidence": False, "hypotheses": [
        {"rank": 1, "cause_category": "network_disconnection", "claim": "No route to the other host.",
         "evidence": [{"line_id": line_id, "quote": quote}], "passage_ids": ["doc:net#0"],
         "fix": "Check the network cable.", "fix_passage_id": "doc:net#0", "fix_quote": "Check the network cable",
         "confidence": "high"}]}


def make(tmp_path: Path, out: dict, verdict: str = "supported"):
    agent = HypothesisAgent(LLMClient("fake", "a", cache_dir=tmp_path), n=3,
                            params={"fake_response": json.dumps(out)})
    judge = EntailmentJudge(LLMClient("fake", "j", cache_dir=tmp_path),
                            {"fake_response": json.dumps({"reason": "r", "verdict": verdict, "fix_applies": "yes"})})
    corpus = {k: v["text"] for k, v in Ret.by_id.items()}
    return agent, build_graph(Data(), Ret(), agent, judge, corpus)


def test_graph_accepts_grounded_hypothesis_and_records_steps(tmp_path: Path):
    _, g = make(tmp_path, hyp("j#L2", "NoRouteToHostException: No route to host"))
    s = run_multi_agent(g, "j")
    assert len(s["report"]["accepted"]) == 1 and not s["report"]["rejected"]
    assert [st["node"] for st in s["steps"]] == ["parse", "retrieve", "hypothesize", "verify", "report"]
    assert s["steps"][2]["llm_calls"] == 1 and s["steps"][3]["llm_calls"] == 1


def test_graph_rejects_fabricated_line_but_baseline_keeps_it(tmp_path: Path):
    agent, g = make(tmp_path, hyp("j#L999", "NoRouteToHostException: No route to host"))
    s = run_multi_agent(g, "j")
    assert not s["report"]["accepted"] and "line_exists" in s["report"]["rejected"][0]["verifier"]["layer1_failed"]
    assert s["steps"][3]["llm_calls"] == 0  # layer 2 skipped
    b = run_single_agent("j", Data(), Ret(), agent)
    assert len(b["report"]["accepted"]) == 1

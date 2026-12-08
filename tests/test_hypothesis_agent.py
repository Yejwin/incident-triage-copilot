import json
from pathlib import Path

from src.agents.hypothesis import SCHEMA, HypothesisAgent, render_prompt
from src.agents.schemas import ClusterView, Incident, LogLine, PassageView
from src.llm.client import LLMClient

INC = Incident(
    session_id="job_1", n_lines=100, query="NoRouteToHostException",
    clusters=[ClusterView(rank=1, template_id="T1", template="Retrying connect to server <HOST>", count=40, score=5.0,
                          lines=[LogLine(line_id="hadoop/job_1/c1#L10",
                                         text="WARN ipc.Client: java.net.NoRouteToHostException: No route to host")])],
    passages=[PassageView(passage_id="doc:net#0", title="Network", section="Troubleshooting",
                          text="Check the network cable and firewall rules.", source_path="x/net.md")])

OUT = {"insufficient_evidence": False, "hypotheses": [
    {"rank": 2, "cause_category": "machine_down", "claim": "b", "evidence": [], "passage_ids": [], "fix": "",
     "fix_passage_id": "", "fix_quote": "", "confidence": "low"},
    {"rank": 1, "cause_category": "network_disconnection", "claim": "a",
     "evidence": [{"line_id": "hadoop/job_1/c1#L10", "quote": "NoRouteToHostException: No route to host"}],
     "passage_ids": ["doc:net#0"], "fix": "Check the cable", "fix_passage_id": "doc:net#0",
     "fix_quote": "Check the network cable", "confidence": "high"}]}


def test_prompt_contains_ids_and_schema_has_no_refs():
    p = render_prompt(INC)
    assert "line_id=hadoop/job_1/c1#L10" in p and "passage_id=doc:net#0" in p
    assert "$ref" not in json.dumps(SCHEMA)


def test_agent_parses_and_sorts_by_rank(tmp_path: Path):
    agent = HypothesisAgent(LLMClient("fake", "m", cache_dir=tmp_path), n=1,
                            params={"fake_response": json.dumps(OUT)})
    hs, r = agent.run(INC)
    assert [h.cause_category for h in hs.hypotheses] == ["network_disconnection"]
    assert hs.hypotheses[0].evidence[0].line_id == "hadoop/job_1/c1#L10"

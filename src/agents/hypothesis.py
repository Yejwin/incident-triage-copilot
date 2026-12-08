"""Incident context builder and the Hypothesis agent.

build_incident(): Log Parser output (top anomalous clusters with line_ids) + Retriever output (top passages).
HypothesisAgent.run(): one structured LLM call -> HypothesisSet. Rules in the prompt: cite only given line_ids and
passage_ids, quote verbatim, take the fix only from a passage, and say "insufficient evidence" instead of guessing.
The agent does not check its own output; that is the Verifier's job (Phase 4).
"""
from __future__ import annotations

import json

from src.agents.schemas import ClusterView, HypothesisSet, Incident, LogLine, PassageView, inline_schema
from src.llm.client import LLMClient, LLMResult
from src.parsing.signals import build_query, score_clusters

LINE_CHARS = 300      # raw line shown to the LLM, truncated (the verifier checks quotes against the full line)
PASSAGE_CHARS = 700   # passage text shown to the LLM, truncated


def parse_session(session_id: str, data, k_clusters: int = 10, lines_per_cluster: int = 3) -> Incident:
    """Log Parser agent (no LLM): top anomalous clusters with line_ids, and the retrieval query."""
    lines = data.lines(session_id)
    by_id = {ln["line_id"]: ln for ln in lines}
    clusters = score_clusters(lines, data.profile, data.templates)
    views = [ClusterView(rank=i + 1, template_id=c.template_id, template=c.template, count=c.count, score=c.score,
                         lines=[LogLine(line_id=lid, text=by_id[lid]["raw"][:LINE_CHARS])
                                for lid in c.line_ids[:lines_per_cluster]])
             for i, c in enumerate(clusters[:k_clusters])]
    return Incident(session_id=session_id, n_lines=len(lines), clusters=views, passages=[],
                    query=build_query(clusters))


def retrieve_passages(inc: Incident, retriever, k_passages: int = 5, mode: str = "hybrid_rerank") -> Incident:
    """Retriever agent: passages for the incident's query."""
    passages = []
    for h in retriever.search(inc.query, mode=mode, k=k_passages):
        p = retriever.by_id[h.passage_id]
        passages.append(PassageView(passage_id=p["passage_id"], title=p["title"], section=p["section"],
                                    text=p["text"][:PASSAGE_CHARS], source_path=p["source_path"]))
    return inc.model_copy(update={"passages": passages})


def build_incident(session_id: str, data, retriever, k_clusters: int = 10, lines_per_cluster: int = 3,
                   k_passages: int = 5, mode: str = "hybrid_rerank") -> Incident:
    return retrieve_passages(parse_session(session_id, data, k_clusters, lines_per_cluster), retriever,
                             k_passages, mode)


SYSTEM = ("You are a site reliability engineer triaging a failed Hadoop MapReduce job. You reason only from the "
          "evidence you are given and never invent log lines, ids or fixes.")

PROMPT_V1 = """A Hadoop MapReduce job failed. Below are the most unusual log line clusters from this job (ranked by how
rare they are in normal jobs and how severe they look), and documentation passages retrieved for them.

Propose up to {n} root-cause hypotheses, most likely first.

Cause categories:
- machine_down: a node in the cluster stopped (crashed, powered off, killed), so its processes disappeared.
- network_disconnection: nodes are up but cannot reach each other over the network.
- disk_full: a disk ran out of space.
- other: anything else (name it in the claim).

Rules:
1. Every evidence item must use a line_id copied exactly from the clusters below, and a quote copied verbatim
   (10-120 characters) from that line's text.
2. passage_ids and fix_passage_id must be copied exactly from the passages below.
3. The fix must come from a retrieved passage, with fix_quote copied verbatim from it. If no passage gives a fix,
   leave fix, fix_passage_id and fix_quote empty. Do not use outside knowledge for the fix.
4. If the lines do not point to a specific cause, set insufficient_evidence to true and return no hypotheses.
   Do not guess.

=== LOG CLUSTERS (job {session_id}, {n_lines} lines in total) ===
{clusters}

=== RETRIEVED PASSAGES ===
{passages}
"""

# v2 (2026-12-07, chosen on DEV only): with v1, Gemini abstained on 13/16 dev jobs. v2 abstains only when no cluster
# shows an error or warning at all, and asks for confidence "low" instead; the verifier checks every hypothesis.
_V1_RULE4 = ("4. If the lines do not point to a specific cause, set insufficient_evidence to true and return no "
             "hypotheses.\n   Do not guess.\n")
_V2_RULE4 = ("4. Set insufficient_evidence to true (and return no hypotheses) only if none of the clusters shows an "
             "error or\n   warning that could explain the failure. If there is some evidence, give your best "
             "hypotheses and mark weak\n   ones with confidence \"low\". Every hypothesis is checked against the "
             "cited lines afterwards.\n")
assert _V1_RULE4 in PROMPT_V1
PROMPTS = {"v1": PROMPT_V1, "v2": PROMPT_V1.replace(_V1_RULE4, _V2_RULE4)}


def render_clusters(inc: Incident) -> str:
    out = []
    for c in inc.clusters:
        out.append(f"[cluster {c.rank}] template: {c.template}  (occurs {c.count}x, unusualness {c.score:.2f})")
        out += [f"  line_id={ln.line_id}\n    {ln.text}" for ln in c.lines]
    return "\n".join(out)


def render_passages(inc: Incident) -> str:
    return "\n\n".join(f"passage_id={p.passage_id}\n  title: {p.title} > {p.section}\n  {p.text}"
                       for p in inc.passages) or "(none)"


def render_prompt(inc: Incident, n: int = 3, version: str = "v1") -> str:
    return PROMPTS[version].format(n=n, session_id=inc.session_id, n_lines=inc.n_lines, clusters=render_clusters(inc),
                         passages=render_passages(inc))


SCHEMA = inline_schema(HypothesisSet)


class HypothesisAgent:
    def __init__(self, client: LLMClient, n: int = 3, params: dict | None = None, prompt_version: str = "v1"):
        self.client, self.n = client, n
        self.params = params or {}
        self.prompt_version = prompt_version

    def run(self, inc: Incident) -> tuple[HypothesisSet, LLMResult]:
        r = self.client.complete_json(render_prompt(inc, self.n, self.prompt_version), system=SYSTEM, schema=SCHEMA, **self.params)
        hs = HypothesisSet.model_validate(r.data)
        hs.hypotheses = sorted(hs.hypotheses, key=lambda h: h.rank)[: self.n]
        return hs, r


def dumps(hs: HypothesisSet) -> str:
    return json.dumps(hs.model_dump(), indent=1, ensure_ascii=False)

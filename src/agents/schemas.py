"""Typed inputs and outputs of the agents (Pydantic). The JSON schema sent to the LLM is derived from these."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# Fixed cause taxonomy given to the LLM (and to the single-agent baseline). The three named causes are the Loghub
# Hadoop label set; "other" lets the model name something else. This is disclosed in the README: the model picks
# among known categories, it does not discover them.
CauseCategory = Literal["machine_down", "network_disconnection", "disk_full", "other"]
LABEL_TO_CATEGORY = {"Machine down": "machine_down", "Network disconnection": "network_disconnection",
                     "Disk full": "disk_full"}


class LogLine(BaseModel):
    line_id: str
    text: str


class ClusterView(BaseModel):
    rank: int
    template_id: str
    template: str
    count: int
    score: float
    lines: list[LogLine]


class PassageView(BaseModel):
    passage_id: str
    title: str
    section: str
    text: str
    source_path: str


class Incident(BaseModel):
    """Everything the Hypothesis agent sees for one session."""
    session_id: str
    n_lines: int
    clusters: list[ClusterView]
    passages: list[PassageView]
    query: str


class Evidence(BaseModel):
    line_id: str = Field(description="A line_id copied exactly from the log clusters.")
    quote: str = Field(description="A short span copied verbatim from that line (10-120 characters).")


class Hypothesis(BaseModel):
    rank: int = Field(description="1 = most likely.")
    cause_category: CauseCategory
    claim: str = Field(description="One or two sentences: what failed and why, grounded in the cited lines.")
    evidence: list[Evidence] = Field(description="1-5 log lines that support the claim.")
    passage_ids: list[str] = Field(description="passage_ids (from the retrieved passages) that support the claim "
                                               "or the fix; empty if none applies.")
    fix: str = Field(description="Suggested fix taken only from a retrieved passage; empty if no passage gives one.")
    fix_passage_id: str = Field(description="passage_id the fix comes from; empty if fix is empty.")
    fix_quote: str = Field(description="Span copied verbatim from that passage that supports the fix; empty if "
                                       "fix is empty.")
    confidence: Literal["low", "medium", "high"]


class HypothesisSet(BaseModel):
    insufficient_evidence: bool = Field(description="True if the logs do not support any specific root cause.")
    hypotheses: list[Hypothesis] = Field(description="Up to N ranked hypotheses; empty if insufficient_evidence.")


def inline_schema(model: type[BaseModel]) -> dict:
    """JSON schema with $defs inlined and titles dropped (providers handle plain nested schemas most reliably)."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(dict(defs[node["$ref"].split("/")[-1]]))
            return {k: walk(v) for k, v in node.items() if k != "title"}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)

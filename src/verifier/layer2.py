"""Verifier layer 2: LLM entailment. Does the cited evidence actually support the claim?

The judge sees only the claim, the FULL cited log lines and the cited passages (not the rest of the incident), so it
judges the citation, not its own idea of the root cause. Output: supported / partial / unsupported with a reason, and
whether the suggested fix applies to this failure.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from src.agents.schemas import Hypothesis, inline_schema
from src.llm.client import LLMClient

PASSAGE_CHARS = 1200


class Entailment(BaseModel):
    reason: str
    verdict: Literal["supported", "partial", "unsupported"]
    fix_applies: Literal["yes", "no", "no_fix"]


SCHEMA = inline_schema(Entailment)
SYSTEM = "You check whether cited evidence supports a claim about a failed Hadoop job. You are careful and literal."
PROMPT = """Claim (cause category: {category}):
{claim}

Cited log lines:
{lines}

Cited documentation passages:
{passages}

Suggested fix: {fix}

Questions:
1. verdict: do the cited log lines support the claim?
   supported = the lines directly show what the claim says;
   partial = the lines are consistent with the claim but show only part of it, or the claim goes beyond them;
   unsupported = the lines do not show it, or contradict it.
   Judge only from the text above, not from what usually happens.
2. fix_applies: does the suggested fix address the claimed failure in this setting? "no_fix" if there is none.
Give a short reason first."""


def render(h: Hypothesis, session_lines: dict[str, str], corpus: dict[str, str]) -> str:
    lines = "\n".join(f"- {e.line_id}: {session_lines.get(e.line_id, '(line does not exist)')}" for e in h.evidence)
    pids = list(dict.fromkeys(h.passage_ids + ([h.fix_passage_id] if h.fix_passage_id else [])))
    passages = "\n".join(f"- {p}: {corpus.get(p, '(passage does not exist)')[:PASSAGE_CHARS]}" for p in pids)
    return PROMPT.format(category=h.cause_category, claim=h.claim, lines=lines or "(none)",
                         passages=passages or "(none)", fix=h.fix or "(none)")


class EntailmentJudge:
    def __init__(self, client: LLMClient, params: dict | None = None):
        self.client, self.params = client, params or {}

    def judge(self, h: Hypothesis, session_lines: dict[str, str], corpus: dict[str, str]) -> Entailment:
        r = self.client.complete_json(render(h, session_lines, corpus), system=SYSTEM, schema=SCHEMA, **self.params)
        return Entailment.model_validate(r.data)

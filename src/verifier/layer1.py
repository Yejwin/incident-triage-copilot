"""Verifier layer 1: deterministic checks on one hypothesis. No LLM.

Checks (a hypothesis passes only if every applicable check passes):
  has_evidence        at least one evidence line is cited
  line_exists         every cited line_id exists in the session's log
  line_shown          every cited line_id was in the incident shown to the agent (citing an unseen line = guessing)
  quote_matches       every quote is a verbatim span (whitespace-normalised) of the full cited line, >= 10 chars
  error_in_lines      every exception/error name in the claim (e.g. NoRouteToHostException) appears in a cited line
  passage_exists      every cited passage_id exists in the corpus
  passage_retrieved   every cited passage_id (and fix_passage_id) was among the passages retrieved for the incident
  fix_traceable       if a fix is given: fix_passage_id is set, fix_quote is a verbatim span of that passage, and at
                      least FIX_OVERLAP of the fix's content words occur in that passage
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.agents.schemas import Hypothesis, Incident

MIN_QUOTE = 10
FIX_OVERLAP = 0.6
ERR_NAME = re.compile(r"\b[A-Za-z_][\w.]*?(?:Exception|Error)\b")
WORD = re.compile(r"[a-z0-9]+")
STOP = set("a an the of to in on for and or is are be by with from as at it this that if then not no use set "
           "make sure can should".split())


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def content_words(s: str) -> set[str]:
    return {w for w in WORD.findall(s.lower()) if w not in STOP and len(w) > 2}


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class Layer1Result:
    passed: bool
    checks: list[Check] = field(default_factory=list)

    @property
    def failed(self) -> list[str]:
        return [c.name for c in self.checks if not c.passed]


def verify_layer1(h: Hypothesis, inc: Incident, session_lines: dict[str, str],
                  corpus: dict[str, str]) -> Layer1Result:
    """session_lines: line_id -> full raw line for the whole session; corpus: passage_id -> full passage text."""
    checks: list[Check] = []
    shown_lines = {ln.line_id for c in inc.clusters for ln in c.lines}
    shown_pass = {p.passage_id for p in inc.passages}
    lids = [e.line_id for e in h.evidence]

    checks.append(Check("has_evidence", bool(lids), "" if lids else "no evidence lines cited"))
    missing = [x for x in lids if x not in session_lines]
    checks.append(Check("line_exists", not missing, f"unknown line_ids: {missing}" if missing else ""))
    unseen = [x for x in lids if x in session_lines and x not in shown_lines]
    checks.append(Check("line_shown", not unseen, f"not shown to the agent: {unseen}" if unseen else ""))

    bad_q = []
    for e in h.evidence:
        line = session_lines.get(e.line_id)
        q = norm(e.quote)
        if line is None or len(q) < MIN_QUOTE or q not in norm(line):
            bad_q.append(e.line_id)
    checks.append(Check("quote_matches", not bad_q, f"quote not found verbatim in: {bad_q}" if bad_q else ""))

    cited_text = " ".join(session_lines.get(x, "") for x in lids)
    names = sorted({m.split(".")[-1] for m in ERR_NAME.findall(h.claim)})
    absent = [n for n in names if n not in cited_text]
    checks.append(Check("error_in_lines", not absent, f"named in claim but not in cited lines: {absent}"
                        if absent else ""))

    pids = list(h.passage_ids) + ([h.fix_passage_id] if h.fix_passage_id else [])
    unknown = [p for p in pids if p not in corpus]
    checks.append(Check("passage_exists", not unknown, f"unknown passage_ids: {unknown}" if unknown else ""))
    not_ret = [p for p in pids if p in corpus and p not in shown_pass]
    checks.append(Check("passage_retrieved", not not_ret, f"not retrieved for this incident: {not_ret}"
                        if not_ret else ""))

    if norm(h.fix):
        why = ""
        text = corpus.get(h.fix_passage_id, "")
        if not h.fix_passage_id or not text:
            why = "fix has no valid fix_passage_id"
        elif len(norm(h.fix_quote)) < MIN_QUOTE or norm(h.fix_quote) not in norm(text):
            why = "fix_quote is not a verbatim span of the fix passage"
        else:
            fw = content_words(h.fix)
            overlap = len(fw & content_words(text)) / len(fw) if fw else 0.0
            if overlap < FIX_OVERLAP:
                why = f"only {overlap:.0%} of the fix's content words occur in the passage"
        checks.append(Check("fix_traceable", not why, why))

    return Layer1Result(all(c.passed for c in checks), checks)

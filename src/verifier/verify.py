"""Verifier: layer 1 (deterministic) then layer 2 (LLM entailment), and the accept/reject decision.

Decision:
  fix removed  if layer 1 fails ONLY because of the fix (the fix is not traceable to a retrieved passage, or its
               fix_passage_id is invalid), the fix is removed with a warning and the diagnosis is verified without
               it. An untraceable fix is never shown; a correct diagnosis is not thrown away for it.
               (Policy chosen on dev, 2026-12-07: 15 of 25 rejections of qwen3:4b hypotheses were fix-only.)
  rejected     layer 1 still fails (layer 2 is then skipped: no point asking an LLM about a fabricated citation),
               or layer 2 says "unsupported".
  accepted     otherwise; "partial" is accepted with a warning shown to the user (user decision, 2026-12-07).
  If the layer-2 judge returns invalid output 3 times, the hypothesis is rejected as "verifier error".
  If layer 2 says the fix does not apply, the hypothesis is kept but the fix is flagged.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from src.agents.schemas import Hypothesis, Incident
from src.llm.client import InvalidOutput
from src.verifier.layer1 import Layer1Result, verify_layer1
from src.verifier.layer2 import Entailment, EntailmentJudge


@dataclass
class Verdict:
    accepted: bool
    layer1: Layer1Result
    layer2: Entailment | None
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: bool = False
    fix_removed: bool = False
    hypothesis: Hypothesis | None = None   # the hypothesis as verified (fix removed if fix_removed)


def strip_fix(h: Hypothesis) -> Hypothesis:
    return h.model_copy(update={"fix": "", "fix_passage_id": "", "fix_quote": ""})


def verify(h: Hypothesis, inc: Incident, session_lines: dict[str, str], corpus: dict[str, str],
           judge: EntailmentJudge | None) -> Verdict:
    l1 = verify_layer1(h, inc, session_lines, corpus)
    fix_removed, warnings = False, []
    if not l1.passed and h.fix:
        stripped = strip_fix(h)
        l1s = verify_layer1(stripped, inc, session_lines, corpus)
        if l1s.passed:
            warnings.append("fix removed: " + "; ".join(f"{c.name}: {c.detail}" for c in l1.checks if not c.passed))
            h, fix_removed = stripped, True
    if not l1.passed and not fix_removed:
        return Verdict(False, l1, None, [f"{c.name}: {c.detail}" for c in l1.checks if not c.passed],
                       hypothesis=h)
    if judge is None:
        return Verdict(True, l1, None, warnings=warnings + ["layer 2 not run"], fix_removed=fix_removed,
                       hypothesis=h)
    try:
        l2 = judge.judge(h, session_lines, corpus)
    except InvalidOutput as e:
        # Cannot verify -> do not accept. Counted separately in the evaluation.
        return Verdict(False, l1, None, [f"verifier error: {e}"], warnings, error=True, fix_removed=fix_removed,
                       hypothesis=h)
    v = Verdict(l2.verdict != "unsupported", l1, l2, warnings=warnings, fix_removed=fix_removed, hypothesis=h)
    if l2.verdict == "unsupported":
        v.reasons.append(f"entailment: unsupported: {l2.reason}")
    elif l2.verdict == "partial":
        v.warnings.append(f"entailment: partial: {l2.reason}")
    if l2.fix_applies == "no":
        v.warnings.append("fix does not apply to this failure (per entailment check)")
    return v

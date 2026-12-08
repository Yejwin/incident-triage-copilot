"""Anomaly signals per session: which templates look unusual, and the lines that show them.

Rarity is measured against DEV sessions labelled normal only (never test). For a template t:
    rarity(t) = -log((df_normal(t) + 1) / (N_normal + 2))
where df_normal is the number of dev-normal sessions containing t. A template that every normal session shows
scores low; a template no normal session shows scores high. Severity adds weight for WARN/ERROR/FATAL levels
and exception-like text. Continuation lines (stack frames) are down-weighted: they say where, not what.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

EXC = re.compile(r"Exception|Error|refused|timed out|No route|not enough space|No space|unreachable|failed",
                 re.I)
LEVEL_W = {"FATAL": 1.5, "ERROR": 1.0, "WARN": 0.5}
MASK_TOKEN = re.compile(r"<[A-Z]+>|<\*>")


@dataclass
class NormalProfile:
    n_normal: int
    df: Counter = field(default_factory=Counter)

    def rarity(self, tid: str) -> float:
        return -math.log((self.df.get(tid, 0) + 1) / (self.n_normal + 2))


def build_normal_profile(sessions: list[dict]) -> NormalProfile:
    """sessions: dicts with 'split', 'anomalous', 'template_seq'. Uses dev-normal sessions only."""
    normal = [s for s in sessions if s["split"] == "dev" and not s["anomalous"]]
    df = Counter()
    for s in normal:
        df.update(set(s["template_seq"]))
    return NormalProfile(len(normal), df)


@dataclass
class Cluster:
    template_id: str
    template: str
    score: float
    count: int
    line_ids: list[str]
    example: str  # first raw line showing this template


def score_clusters(lines: list[dict], profile: NormalProfile, templates: dict[str, dict],
                   max_line_ids: int = 20) -> list[Cluster]:
    """lines: one session's line dicts (line_id, template_id, level, message, raw, is_continuation)."""
    by_t: dict[str, list[dict]] = defaultdict(list)
    for ln in lines:
        by_t[ln["template_id"]].append(ln)
    out = []
    for tid, lns in by_t.items():
        first = lns[0]
        text = templates.get(tid, {}).get("template", first["message"])
        sev = max(LEVEL_W.get(ln["level"] or "", 0.0) for ln in lns[:50])
        sev += 1.0 if EXC.search(text) else 0.0
        cont = all(ln.get("is_continuation") for ln in lns)
        score = profile.rarity(tid) * (1.0 + sev) * (0.3 if cont else 1.0)
        out.append(Cluster(tid, text, round(score, 4), len(lns), [ln["line_id"] for ln in lns[:max_line_ids]],
                           first["raw"]))
    out.sort(key=lambda c: (-c.score, c.template_id))
    return out


def build_query(clusters: list[Cluster], k: int = 5) -> str:
    """Retrieval query from the top-k clusters: their templates with mask tokens removed, de-duplicated."""
    parts, seen = [], set()
    for c in clusters[:k]:
        q = re.sub(r"\s+", " ", MASK_TOKEN.sub(" ", c.template)).strip()
        if q and q not in seen:
            seen.add(q)
            parts.append(q)
    return "\n".join(parts)

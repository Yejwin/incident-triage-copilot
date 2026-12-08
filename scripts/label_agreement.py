"""Independent second-annotator check of the (LLM) relevance judgments.

Two other models grade the same stratified sample as the human spot-check (scripts/make_spotcheck.py: 20 items the
primary judge graded relevant, 20 not relevant, seed 7), blind to the primary grade and to the retrieval mode, using
the same guideline as labels/label_template.html. Reports agreement with the primary judge (Cohen's kappa on binary
relevance, grade >= 1, and linear-weighted kappa on 0/1/2) with 95% bootstrap CIs over items, plus agreement between
the two second annotators. All LLM calls are cached (.cache/llm).

Note: agreement between models is not the same as validity. Models may share biases; a human check is still better.

Usage: .venv/Scripts/python.exe scripts/label_agreement.py [--annotators local hosted]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.make_spotcheck import SEED, SPOT_N_EACH, sample_items  # noqa: E402
from src.llm.client import LLMClient  # noqa: E402
from src.reporting import write_section  # noqa: E402

# The guideline must match labels/label_template.html exactly. A first run (2026-12-07) had an extra "Be strict." here,
# which the primary judge never saw; it gave kappa 0.05 vs the primary. Removed so both annotators share one guideline.
SYSTEM = "You are an experienced Hadoop operations engineer grading search results for relevance."
PROMPT = """Question: would this passage help an engineer diagnose or fix a Hadoop MapReduce job failure caused by: **{cause}**?

Grades:
2 = directly relevant: explains this failure mode, its symptom (for example the exception text), or a setting or fix for it.
1 = partly relevant: related mechanism or component, useful background, but would not by itself diagnose or fix it.
0 = not relevant.

Passage (source: {source_path})
Title: {title}
Section: {section}
---
{text}
---

Give a one or two sentence reason, then the grade."""
SCHEMA = {"type": "object", "properties": {"reason": {"type": "string"}, "grade": {"type": "integer", "enum": [0, 1, 2]}},
          "required": ["reason", "grade"]}
PARAMS = {"local": {"think": True, "max_tokens": 4096}, "hosted": {"max_tokens": 4096}}


def kappa(a: np.ndarray, b: np.ndarray, k: int, weighted: bool) -> float:
    """Cohen's kappa for labels in 0..k-1; linear weights if weighted."""
    o = np.zeros((k, k))
    for x, y in zip(a, b):
        o[x, y] += 1
    o /= o.sum()
    e = np.outer(o.sum(1), o.sum(0))
    i, j = np.indices((k, k))
    w = np.abs(i - j) / (k - 1) if weighted else (i != j).astype(float)
    de = (w * e).sum()
    return float("nan") if de == 0 else 1 - (w * o).sum() / de


def kappa_ci(a, b, k, weighted, n_boot=1000, seed=42):
    a, b = np.asarray(a), np.asarray(b)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(a), len(a))
        v = kappa(a[idx], b[idx], k, weighted)
        if not np.isnan(v):
            vals.append(v)
    return kappa(a, b, k, weighted), float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def fmt(t):
    return f"{t[0]:.2f} [{t[1]:.2f}, {t[2]:.2f}]"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--annotators", nargs="+", default=["local", "hosted"])
    args = ap.parse_args()
    items = sample_items()
    jd = json.loads((ROOT / "labels" / "retrieval_judgments.json").read_text())
    primary = {(j["cause"], j["passage_id"]): j["grade"] for j in jd["judgments"]}
    p = np.array([primary[(it["cause"], it["passage_id"])] for it in items])

    grades, models, out = {}, {}, {}
    for name in args.annotators:
        c = LLMClient.from_config(name)
        models[name] = f"{c.provider}/{c.model}"
        g = []
        for n, it in enumerate(items, 1):
            r = c.complete(PROMPT.format(**it), system=SYSTEM, schema=SCHEMA, **PARAMS.get(name, {}))
            g.append(int(r.data["grade"]))
            out.setdefault(name, []).append({"cause": it["cause"], "passage_id": it["passage_id"],
                                             "grade": g[-1], "reason": r.data["reason"]})
            print(f"[{name}] {n}/{len(items)} grade {g[-1]} (primary {p[n - 1]}){' cached' if r.cached else ''}",
                  flush=True)
        grades[name] = np.array(g)
    (ROOT / "labels" / "agreement_grades.json").write_text(
        json.dumps({"models": models, "seed": SEED, "grades": out}, indent=1), encoding="utf-8")

    rows = []
    for name, g in grades.items():
        tab = {(x, y): int((((p >= 1) == bool(x)) & ((g >= 1) == bool(y))).sum()) for x in (1, 0) for y in (1, 0)}
        rows.append(f"| Primary vs {models[name]} | {int(((p >= 1) == (g >= 1)).sum())}/{len(p)} | "
                    f"{fmt(kappa_ci((p >= 1).astype(int), (g >= 1).astype(int), 2, False))} | "
                    f"{fmt(kappa_ci(p, g, 3, True))} | {tab[(1, 1)]} / {tab[(1, 0)]} / {tab[(0, 1)]} / {tab[(0, 0)]} |")
    if len(grades) == 2:
        (a, ga), (b, gb) = grades.items()
        tab = {(x, y): int((((ga >= 1) == bool(x)) & ((gb >= 1) == bool(y))).sum()) for x in (1, 0) for y in (1, 0)}
        rows.append(f"| {models[a]} vs {models[b]} | {int(((ga >= 1) == (gb >= 1)).sum())}/{len(p)} | "
                    f"{fmt(kappa_ci((ga >= 1).astype(int), (gb >= 1).astype(int), 2, False))} | "
                    f"{fmt(kappa_ci(ga, gb, 3, True))} | {tab[(1, 1)]} / {tab[(1, 0)]} / {tab[(0, 1)]} / {tab[(0, 0)]} |")
    dist = "; ".join(f"{models[n]}: " + ", ".join(f"{k}={int((g == k).sum())}" for k in (0, 1, 2))
                     for n, g in grades.items())
    body = (f"Second-annotator check of the primary relevance judgments ({jd['annotator']}). Sample: {len(items)} items, "
            f"stratified (up to {SPOT_N_EACH} the primary judge graded relevant, {SPOT_N_EACH} not relevant; seed {SEED}). "
            "Second annotators are other LLMs, blind to the primary grade and retrieval mode, same guideline, full "
            "passage text (the primary judge read most passages from their first 520-650 characters). "
            "Kappa values: estimate [95% bootstrap CI over items, 1000 resamples, seed 42]. Because the sample is "
            "stratified 50/50, kappa here is not kappa over the full pool. **Model-model agreement is not a human "
            "validation: the models may share the same biases.**\n\n"
            "| Pair | Binary agreement | Cohen's kappa (binary, grade >= 1) | Weighted kappa (0/1/2, linear) | "
            "Both rel. / only 1st / only 2nd / neither |\n|---|---|---|---|---|\n" + "\n".join(rows) +
            f"\n\nGrade counts in the sample: primary: " + ", ".join(f"{k}={int((p == k).sum())}" for k in (0, 1, 2)) +
            f"; {dist}. Per-item grades and reasons: labels/agreement_grades.json.\n\n"
            "Protocol note: a first Gemini run used a system prompt with an extra \"Be strict.\" that the primary "
            "judge never saw (binary kappa 0.05 vs primary). It was removed so all annotators share one guideline; "
            "the table above is the corrected run.")
    write_section("retrieval_label_agreement", "Relevance judgments: second-annotator agreement", body,
                  "python scripts/label_agreement.py --annotators " + " ".join(args.annotators))
    print(body)


if __name__ == "__main__":
    main()

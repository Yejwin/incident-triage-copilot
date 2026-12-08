"""Retrieval ablation: BM25 vs dense vs hybrid vs hybrid+rerank, on hand-judged relevance.

Inputs: data/processed/retrieval_runs.json (from make_label_pool.py) and labels/retrieval_judgments.json
(downloaded from labels/label_retrieval.html). Relevance is judged per cause; a passage counts as relevant to a
job if it is relevant to the job's labelled cause. Unjudged passages (below pool depth) count as not relevant.

Usage: .venv/Scripts/python.exe scripts/eval_retrieval.py [--split test|dev]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.eval.stats import bootstrap_ci, fmt_ci  # noqa: E402
from src.reporting import write_section  # noqa: E402

MODES = ["bm25", "dense", "hybrid", "hybrid_rerank"]
NAMES = {"bm25": "BM25 only", "dense": "Dense only", "hybrid": "Hybrid (RRF)", "hybrid_rerank": "Hybrid + rerank"}


def first_rel_rank(ranked: list[str], rel: set[str]) -> int | None:
    return next((i + 1 for i, p in enumerate(ranked) if p in rel), None)


def main(split: str) -> None:
    runs = json.loads((ROOT / "data" / "processed" / "retrieval_runs.json").read_text())
    jpath = ROOT / "labels" / "retrieval_judgments.json"
    if not jpath.exists():
        raise SystemExit(f"missing {jpath}: label the pool in labels/label_retrieval.html first")
    jfile = json.loads(jpath.read_text())
    J = jfile["judgments"]
    annotator = jfile.get("annotator", "the project owner (human)")
    grade = {(j["cause"], j["passage_id"]): j["grade"] for j in J}
    pool = json.loads((ROOT / "labels" / "retrieval_pool.json").read_text())
    missing = [it for it in pool["items"] if (it["cause"], it["passage_id"]) not in grade]
    if missing:
        raise SystemExit(f"{len(missing)} pooled passages are not judged yet")

    jobs = {j: r for j, r in runs.items() if r["split"] == split}
    lines = []
    for thr, name in ((1, "relevant = grade 1 or 2"), (2, "relevant = grade 2 only")):
        rel_by_cause: dict[str, set[str]] = {}
        for (cause, pid), g in grade.items():
            if g >= thr:
                rel_by_cause.setdefault(cause, set()).add(pid)
        lines += [f"**{name}**", "", "| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 |", "|---|---|---|---|---|"]
        for m in MODES:
            ranks = [first_rel_rank(r["modes"][m], rel_by_cause.get(r["label"], set())) for r in jobs.values()]
            cells = [fmt_ci(*bootstrap_ci([1.0 if (x is not None and x <= k) else 0.0 for x in ranks]))
                     for k in (1, 3, 5)]
            cells.append(fmt_ci(*bootstrap_ci([1.0 / x if x else 0.0 for x in ranks]), pct=False))
            lines.append(f"| {NAMES[m]} | " + " | ".join(cells) + " |")
        lines.append("")

    by_label: dict[str, int] = {}
    for r in jobs.values():
        by_label[r["label"]] = by_label.get(r["label"], 0) + 1
    judged_at_10 = sum(1 for r in jobs.values() for m in MODES for p in r["modes"][m]
                       if (r["label"], p) in grade) / max(1, sum(len(r["modes"][m]) for r in jobs.values() for m in MODES))
    head = (f"Split: **{split}**, {len(jobs)} failed jobs ({', '.join(f'{k} {v}' for k, v in sorted(by_label.items()))}). "
            f"{len(grade)} (cause, passage) judgments; annotator: **{annotator}** Values: estimate "
            f"[95% bootstrap CI over jobs, 1000 resamples, seed 42]. Pool depth {pool['pool_k']} per mode; "
            f"{100 * judged_at_10:.0f}% of the top-10 results are judged, the rest count as not relevant, so MRR@10 "
            f"is a lower bound. Small sample: treat differences between modes with overlapping CIs as not shown.")
    body = head + "\n\n" + "\n".join(lines)
    if split == "test":
        write_section("retrieval_test_final", "Retrieval ablation (test, final)", body,
                      "python scripts/eval_retrieval.py --split test --final")
    else:
        write_section("retrieval_dev", "Retrieval ablation (dev)", body, "python scripts/eval_retrieval.py --split dev")
    print(body)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["test", "dev"], default="dev")
    ap.add_argument("--final", action="store_true", help="required for --split test: the one final test run")
    a = ap.parse_args()
    if a.split == "test" and not a.final:
        raise SystemExit("refusing to evaluate on test: tune on dev; run the test split once at the end with --final")
    main(a.split)

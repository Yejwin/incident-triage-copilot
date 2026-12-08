"""Build the blind relevance-judging pool for the retrieval evaluation.

For every failed Hadoop job (dev and test), build the anomaly query, run all four retrieval modes, take the top
POOL_K of each, and pool the union per cause. Judging is per cause: "would this passage help an engineer diagnose or
fix <cause>?". Passages are shuffled with a fixed seed and the retrieving system is hidden from the judge.

Usage: .venv/Scripts/python.exe scripts/make_label_pool.py
Writes labels/retrieval_pool.json (input to labels/label_retrieval.html) and data/processed/retrieval_runs.json
(the ranked lists per job and mode, reused by scripts/eval_retrieval.py).
"""
from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.parsing.dataset import CAUSES, HadoopData  # noqa: E402
from src.parsing.signals import build_query, score_clusters  # noqa: E402
from src.retrieval.search import Retriever  # noqa: E402

MODES = ["bm25", "dense", "hybrid", "hybrid_rerank"]
RUN_K = 10   # depth stored per run (for MRR@10)
POOL_K = 5   # depth pooled for judging
SEED = 42


def main() -> None:
    D = HadoopData()
    R = Retriever.load(ROOT / "data" / "processed" / "corpus")
    runs, pool = {}, defaultdict(set)
    for s in D.jobs(anomalous=True):
        q = build_query(score_clusters(D.lines(s["session_id"]), D.profile, D.templates))
        runs[s["session_id"]] = {"label": s["label"], "split": s["split"], "query": q,
                                 "modes": {m: [h.passage_id for h in R.search(q, mode=m, k=RUN_K)] for m in MODES}}
        for m in MODES:
            pool[s["label"]].update(runs[s["session_id"]]["modes"][m][:POOL_K])
        print(f"{s['session_id']} {s['label']}: pool sizes " + ", ".join(f"{c} {len(pool[c])}" for c in CAUSES),
              flush=True)

    (ROOT / "data" / "processed" / "retrieval_runs.json").write_text(json.dumps(runs, indent=1))
    rng = random.Random(SEED)
    items = []
    for cause in CAUSES:
        pids = sorted(pool[cause])
        rng.shuffle(pids)
        for pid in pids:
            p = R.by_id[pid]
            items.append({"cause": cause, "passage_id": pid, "title": p["title"], "section": p["section"],
                          "text": p["text"], "source_path": p["source_path"]})
    out = ROOT / "labels" / "retrieval_pool.json"
    out.parent.mkdir(exist_ok=True)
    data = {"seed": SEED, "pool_k": POOL_K, "modes": MODES, "items": items}
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    # Self-contained labelling page. "</" is escaped so passage text cannot close the <script> tag.
    page = (ROOT / "labels" / "label_template.html").read_text(encoding="utf-8")
    page = page.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    (ROOT / "labels" / "label_retrieval.html").write_text(page, encoding="utf-8")
    print(f"{len(items)} items in pool -> {out} and labels/label_retrieval.html")
    jpath = ROOT / "labels" / "retrieval_judgments.json"
    if jpath.exists():
        done = {(j["cause"], j["passage_id"]) for j in json.loads(jpath.read_text())["judgments"]}
        todo = [it for it in items if (it["cause"], it["passage_id"]) not in done]
        (ROOT / "labels" / "unjudged.json").write_text(json.dumps(todo, indent=1), encoding="utf-8")
        print(f"{len(todo)} pooled items not yet judged -> labels/unjudged.json")


if __name__ == "__main__":
    main()

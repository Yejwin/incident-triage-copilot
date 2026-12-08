"""Human spot-check of the LLM relevance judgments.

Samples SPOT_N_EACH items the LLM judged relevant (grade >= 1) and SPOT_N_EACH it judged not relevant, shuffles them,
and builds labels/spotcheck.html (the LLM's grades are hidden). The person grades them; the downloaded file goes to
labels/spotcheck_human.json. Then:  python scripts/make_spotcheck.py --agreement   writes agreement to results.md.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.reporting import write_section  # noqa: E402

SPOT_N_EACH = 20
SEED = 7


def sample_items() -> list[dict]:
    """The stratified spot-check sample (shared with scripts/label_agreement.py)."""
    pool = json.loads((ROOT / "labels" / "retrieval_pool.json").read_text(encoding="utf-8"))
    llm = {(j["cause"], j["passage_id"]): j["grade"]
           for j in json.loads((ROOT / "labels" / "retrieval_judgments.json").read_text())["judgments"]}
    rng = random.Random(SEED)
    pos = [it for it in pool["items"] if llm[(it["cause"], it["passage_id"])] >= 1]
    neg = [it for it in pool["items"] if llm[(it["cause"], it["passage_id"])] == 0]
    sample = rng.sample(pos, min(SPOT_N_EACH, len(pos))) + rng.sample(neg, SPOT_N_EACH)
    rng.shuffle(sample)
    sample.sort(key=lambda it: it["cause"])  # group by cause for the judge; order within a cause stays random
    return sample


def build() -> None:
    pool = json.loads((ROOT / "labels" / "retrieval_pool.json").read_text(encoding="utf-8"))
    sample = sample_items()
    data = {"seed": SEED, "pool_k": pool["pool_k"], "items": sample}
    page = (ROOT / "labels" / "label_template.html").read_text(encoding="utf-8")
    page = (page.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
                .replace("retrieval-judgments-v1", "spotcheck-v1")
                .replace("Retrieval relevance labelling", "Spot-check: retrieval relevance")
                .replace('"retrieval_judgments.json"', '"spotcheck_human.json"'))
    (ROOT / "labels" / "spotcheck.html").write_text(page, encoding="utf-8")
    print(f"{len(sample)} items -> labels/spotcheck.html")


def agreement() -> None:
    llm = {(j["cause"], j["passage_id"]): j["grade"]
           for j in json.loads((ROOT / "labels" / "retrieval_judgments.json").read_text())["judgments"]}
    human = json.loads((ROOT / "labels" / "spotcheck_human.json").read_text())["judgments"]
    pairs = [(1 if llm[(h["cause"], h["passage_id"])] >= 1 else 0, 1 if h["grade"] >= 1 else 0) for h in human]
    n = len(pairs)
    agree = sum(a == b for a, b in pairs)
    pa = agree / n
    p_l = sum(a for a, _ in pairs) / n
    p_h = sum(b for _, b in pairs) / n
    pe = p_l * p_h + (1 - p_l) * (1 - p_h)
    kappa = (pa - pe) / (1 - pe) if pe < 1 else float("nan")
    tab = {(a, b): sum(1 for x in pairs if x == (a, b)) for a in (0, 1) for b in (0, 1)}
    body = (f"Human spot-check of the LLM relevance judgments: {n} items (stratified: up to {SPOT_N_EACH} the LLM "
            f"judged relevant, {SPOT_N_EACH} it judged not relevant; seed {SEED}). Binary relevance (grade >= 1).\n\n"
            f"Raw agreement: {agree}/{n} ({100 * pa:.1f}%). Cohen's kappa: {kappa:.2f}. Because the sample is "
            f"stratified 50/50, kappa here is not the same as kappa over the full pool.\n\n"
            "| | Human: relevant | Human: not relevant |\n|---|---|---|\n"
            f"| LLM: relevant | {tab[(1, 1)]} | {tab[(1, 0)]} |\n| LLM: not relevant | {tab[(0, 1)]} | {tab[(0, 0)]} |")
    write_section("retrieval_spotcheck", "Relevance judgments: human spot-check", body,
                  "python scripts/make_spotcheck.py --agreement")
    print(body)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--agreement", action="store_true")
    (agreement if ap.parse_args().agreement else build)()

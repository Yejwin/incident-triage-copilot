"""Run the Hypothesis agent on a few DEV incidents (Phase 3 smoke run; not an evaluation).

Picks --n-incidents failed dev jobs, stratified by cause with a fixed seed, builds each incident (clusters +
retrieved passages), calls the agent, and saves the incident, prompt and output under
data/processed/hypotheses/<provider>/. Prints a short summary, including how many cited ids exist in the incident
(a preview of the verifier's first check; the real verifier is Phase 4).

Usage: .venv/Scripts/python.exe scripts/run_hypothesis.py --provider local|hosted [--n-incidents 5]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.hypothesis import HypothesisAgent, build_incident, render_prompt  # noqa: E402
from src.agents.schemas import LABEL_TO_CATEGORY  # noqa: E402
from src.llm.client import LLMClient  # noqa: E402
from src.parsing.dataset import CAUSES, HadoopData  # noqa: E402
from src.retrieval.search import Retriever  # noqa: E402

PARAMS = {"local": {"think": False, "max_tokens": 3000, "num_ctx": 10240}, "hosted": {"max_tokens": 8192}}


def pick(data: HadoopData, n: int, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    per = {c: sorted((s for s in data.jobs(split="dev", anomalous=True) if s["label"] == c),
                     key=lambda s: s["session_id"]) for c in CAUSES}
    for c in CAUSES:
        rng.shuffle(per[c])
    out, i = [], 0
    while len(out) < n and any(per.values()):
        c = CAUSES[i % len(CAUSES)]
        if per[c]:
            out.append(per[c].pop())
        i += 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="local")
    ap.add_argument("--n-incidents", type=int, default=5)
    args = ap.parse_args()
    D = HadoopData()
    R = Retriever.load(ROOT / "data" / "processed" / "corpus")
    agent = HypothesisAgent(LLMClient.from_config(args.provider), n=3, params=PARAMS.get(args.provider, {}))
    out_dir = ROOT / "data" / "processed" / "hypotheses" / args.provider
    out_dir.mkdir(parents=True, exist_ok=True)
    for s in pick(D, args.n_incidents):
        assert s["split"] == "dev"
        inc = build_incident(s["session_id"], D, R)
        hs, r = agent.run(inc)
        lids = {ln.line_id for c in inc.clusters for ln in c.lines}
        pids = {p.passage_id for p in inc.passages}
        cited_l = [e.line_id for h in hs.hypotheses for e in h.evidence]
        cited_p = [p for h in hs.hypotheses for p in h.passage_ids + ([h.fix_passage_id] if h.fix_passage_id else [])]
        (out_dir / f"{s['session_id']}.json").write_text(json.dumps(
            {"label": s["label"], "incident": inc.model_dump(), "prompt": render_prompt(inc, agent.n),
             "output": hs.model_dump(), "llm": {"model": r.model, "input_tokens": r.input_tokens,
                                                "output_tokens": r.output_tokens, "latency_s": r.latency_s,
                                                "cache_key": r.key}}, indent=1, ensure_ascii=False),
            encoding="utf-8")
        cats = [h.cause_category for h in hs.hypotheses]
        print(f"{s['session_id']} label={LABEL_TO_CATEGORY[s['label']]:<22} insufficient={hs.insufficient_evidence} "
              f"ranked={cats} | line_ids in incident {sum(x in lids for x in cited_l)}/{len(cited_l)}, "
              f"passage_ids {sum(x in pids for x in cited_p)}/{len(cited_p)} | {r.input_tokens} in / "
              f"{r.output_tokens} out tok, {r.latency_s:.1f}s{' (cached)' if r.cached else ''}", flush=True)
        for h in hs.hypotheses:
            print(f"   #{h.rank} [{h.cause_category}, {h.confidence}] {h.claim[:160]}")
            print(f"      fix: {h.fix[:120]!r} from {h.fix_passage_id or '-'}")


if __name__ == "__main__":
    main()

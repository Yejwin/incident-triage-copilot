"""Build the demo replays: the final test-set runs of a few curated incidents, rebuilt from the on-disk LLM cache.

The LLM clients run OFFLINE (a cache miss is an error), with the exact agent/judge settings of the final evaluation,
so each replay is the run that was scored in docs/results.md, not a new or re-tried run. The script checks that the
rebuilt top-1 matches the stored evaluation row.

Curated samples (held-out test split, one per cause plus one failure case). They were chosen to show different
outcomes, including the most common failure (machine down read as a network fault); they are NOT representative,
and the UI says so and links to the Evaluation tab.

Usage: .venv/Scripts/python.exe scripts/build_replays.py
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.eval_rootcause import AGENT_PARAMS, JUDGE_PARAMS, score  # noqa: E402
from src.agents.hypothesis import HypothesisAgent  # noqa: E402
from src.agents.pipeline import build_graph, run_multi_agent, run_single_agent  # noqa: E402
from src.llm.client import LLMClient  # noqa: E402
from src.parsing.dataset import HadoopData  # noqa: E402
from src.retrieval.search import Retriever  # noqa: E402
from src.service import DEMO, serialize  # noqa: E402
from src.verifier.layer2 import EntailmentJudge  # noqa: E402

PROMPT = "v2"
SAMPLES = [
    ("application_1445144423722_0022", "Network disconnection",
     "correct with both models; the local model's run has 1 rejected hypothesis"),
    ("application_1445182159119_0003", "Disk full",
     "correct with both models; the local model's run has 2 rejected hypotheses"),
    ("application_1445094324383_0003", "Machine down", "correct with both models"),
    ("application_1445062781478_0012", "Machine down",
     "FAILURE CASE with the local model (reads it as a network fault, the most common test error); "
     "Gemini is correct"),
]
NOTE = ("Four held-out test jobs, chosen by hand to show different outcomes, including a failure. They are not "
        "representative of overall accuracy: see the Evaluation tab for the scores on all 28 failed test jobs.")


def main() -> None:
    D = HadoopData()
    R = Retriever.load(ROOT / "data" / "processed" / "corpus")
    corpus = {pid: p["text"] for pid, p in R.by_id.items()}
    out_samples = []
    for provider in ("local", "hosted"):
        evalrows = {r["session_id"]: r for r in json.loads(
            (ROOT / "data" / "processed" / f"rootcause_test_final_{provider}_{provider}_{PROMPT}.json").read_text(
                encoding="utf-8"))}
        agent = HypothesisAgent(LLMClient.from_config(provider, offline=True), n=3, params=AGENT_PARAMS[provider],
                                prompt_version=PROMPT)
        judge = EntailmentJudge(LLMClient.from_config(provider, offline=True), JUDGE_PARAMS[provider])
        graph = build_graph(D, R, agent, judge, corpus)
        (DEMO / "replays" / provider).mkdir(parents=True, exist_ok=True)
        for sid, label, desc in SAMPLES:
            s = D.by_id[sid]
            assert s["split"] == "test" and s["label"] == label, (sid, s["split"], s["label"])
            state = run_multi_agent(graph, sid)
            single = run_single_agent(sid, D, R, agent)
            sc = score(state["report"], label)
            assert sc == evalrows[sid]["multi"], f"replay differs from the scored run: {provider} {sid}"
            run = serialize(state, single, {
                "mode": "replayed", "provider": provider,
                "agent_model": f"{agent.client.provider}/{agent.client.model}",
                "judge_model": f"{judge.client.provider}/{judge.client.model}", "prompt_version": PROMPT,
                "label": label, "split": "test", "score": sc,
                "source": f"final test evaluation (docs/results.md, rootcause_test_{provider}_{PROMPT}_final), "
                          "rebuilt from the on-disk LLM cache with offline clients",
                "built": dt.date.today().isoformat()})
            (DEMO / "replays" / provider / f"{sid}.json").write_text(
                json.dumps(run, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
            print(f"{provider} {sid} {label}: top1={sc['top1']} accepted={sc['n_accepted']} "
                  f"rejected={sc['n_rejected']}")
    for sid, label, desc in SAMPLES:
        out_samples.append({"session_id": sid, "label": label, "description": desc,
                            "providers": ["local", "hosted"]})
    (DEMO / "samples.json").write_text(json.dumps({"note": NOTE, "samples": out_samples}, indent=1),
                                       encoding="utf-8")


if __name__ == "__main__":
    main()

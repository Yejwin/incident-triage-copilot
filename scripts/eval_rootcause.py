"""Evaluations C (root-cause quality), E (multi-agent vs single-agent) and F (cost and latency).

For every failed job of the split, run the multi-agent LangGraph pipeline and the single-agent baseline (same inputs,
same prompt, no verifier; the hypothesis call is shared through the cache, so the comparison isolates the verifier).
The reference cause is the Loghub label of the job (the injected fault). Metrics per system:
  top-1 / top-3 correct   the labelled cause is the category of the first / any of the first 3 (accepted) hypotheses
  abstained               the system returned no (accepted) hypothesis
  wrong-confident         top-1 is a different cause than the label
95% bootstrap CIs over jobs (1000 resamples, seed 42). Cost: tokens and wall time per node, from the pipeline's
step records; "llm_latency_s" is the latency of the original uncached call, so re-runs from cache still report it.

Usage: .venv/Scripts/python.exe scripts/eval_rootcause.py --split dev --provider local|hosted [--judge local|hosted]
       ... --split test --final   (once, at the end)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.hypothesis import HypothesisAgent  # noqa: E402
from src.agents.pipeline import build_graph, run_multi_agent, run_single_agent  # noqa: E402
from src.agents.schemas import LABEL_TO_CATEGORY  # noqa: E402
from src.eval.seeded_faults import ANY_SIG  # noqa: E402
from src.eval.stats import bootstrap_ci  # noqa: E402
from src.llm.client import LLMClient  # noqa: E402
from src.parsing.dataset import HadoopData  # noqa: E402
from src.reporting import write_section  # noqa: E402
from src.retrieval.search import Retriever  # noqa: E402
from src.verifier.layer2 import EntailmentJudge  # noqa: E402

AGENT_PARAMS = {"local": {"think": False, "max_tokens": 3000, "num_ctx": 10240}, "hosted": {"max_tokens": 8192}}
JUDGE_PARAMS = {"local": {"think": False, "max_tokens": 2048, "num_ctx": 8192}, "hosted": {"max_tokens": 2048}}


def score(report: dict, label: str) -> dict:
    cats = [a["hypothesis"]["cause_category"] for a in report["accepted"]]
    gold = LABEL_TO_CATEGORY[label]
    return {"top1": int(bool(cats) and cats[0] == gold), "top3": int(gold in cats[:3]), "abstain": int(not cats),
            "wrong_confident": int(bool(cats) and cats[0] != gold), "n_accepted": len(cats),
            "n_rejected": len(report["rejected"])}


def ci(vals):
    _, lo, hi = bootstrap_ci(np.array(vals, dtype=float))
    return f"{100 * np.mean(vals):.1f}% [{100 * lo:.1f}, {100 * hi:.1f}]"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--provider", default="local", choices=["local", "hosted"])
    ap.add_argument("--prompt", default="v1", choices=["v1", "v2"], help="hypothesis prompt version")
    ap.add_argument("--judge", default=None, choices=["local", "hosted"], help="defaults to --provider")
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        sys.exit("refusing to evaluate on test without --final (the test split is touched once, at the end)")
    jname = args.judge or args.provider

    D = HadoopData()
    R = Retriever.load(ROOT / "data" / "processed" / "corpus")
    corpus = {pid: p["text"] for pid, p in R.by_id.items()}
    agent = HypothesisAgent(LLMClient.from_config(args.provider), n=3, params=AGENT_PARAMS[args.provider],
                            prompt_version=args.prompt)
    judge = EntailmentJudge(LLMClient.from_config(jname), JUDGE_PARAMS[jname])
    graph = build_graph(D, R, agent, judge, corpus)

    rows, jobs = [], D.jobs(split=args.split, anomalous=True)
    for n, s in enumerate(jobs, 1):
        sid, label = s["session_id"], s["label"]
        multi = run_multi_agent(graph, sid)
        single = run_single_agent(sid, D, R, agent)
        rows.append({"session_id": sid, "label": label,
                     "multi": score(multi["report"], label), "single": score(single["report"], label),
                     "multi_steps": multi["steps"], "single_steps": single["steps"],
                     "multi_report": multi["report"], "insufficient": multi["hypotheses"].insufficient_evidence,
                     "signature_visible": any(ANY_SIG.search(ln.text) for c in multi["incident"].clusters
                                              for ln in c.lines)})
        m, b = rows[-1]["multi"], rows[-1]["single"]
        print(f"{n}/{len(jobs)} {sid} {label}: multi top1={m['top1']} acc={m['n_accepted']} rej={m['n_rejected']} "
              f"| single top1={b['top1']} n={b['n_accepted']}", flush=True)

    tag = f"{args.split}{'_final' if args.final else ''}_{args.provider}_{jname}_{args.prompt}"
    (ROOT / "data" / "processed" / f"rootcause_{tag}.json").write_text(json.dumps(rows, indent=1, default=str),
                                                                       encoding="utf-8")
    from collections import Counter
    by_label = Counter(r["label"] for r in rows)
    lines = [f"Split **{args.split}**, {len(rows)} failed jobs (" + ", ".join(f"{k} {v}" for k, v in
             sorted(by_label.items())) + f"). Hypothesis agent: `{agent.client.provider}/{agent.client.model}`; "
             f"layer-2 judge: `{judge.client.provider}/{judge.client.model}`; hypothesis prompt {args.prompt}. Reference cause: the Loghub label "
             "(injected fault) of each job, not a hand-written diagnosis. The cause categories are given to the "
             "model (fixed taxonomy). Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. "
             "**Small sample: differences with overlapping CIs are not shown to be real.**", "",
             "| System | Top-1 correct | Top-3 correct | Abstained | Top-1 wrong cause |", "|---|---|---|---|---|"]
    for sysname, key in [("Multi-agent (with verifier)", "multi"), ("Single-agent baseline (no verifier)", "single")]:
        v = {k: [r[key][k] for r in rows] for k in ("top1", "top3", "abstain", "wrong_confident")}
        lines.append(f"| {sysname} | {ci(v['top1'])} | {ci(v['top3'])} | {ci(v['abstain'])} | "
                     f"{ci(v['wrong_confident'])} |")
    lines += ["", "Per cause, top-1 correct (multi / single): " + "; ".join(
        f"{c}: {sum(r['multi']['top1'] for r in rows if r['label'] == c)}/{by_label[c]} / "
        f"{sum(r['single']['top1'] for r in rows if r['label'] == c)}/{by_label[c]}" for c in sorted(by_label)),
              f"Agent said 'insufficient evidence' on {sum(r['insufficient'] for r in rows)}/{len(rows)} jobs. "
              f"Verifier: {sum(r['multi']['n_rejected'] for r in rows)} hypotheses rejected, "
              f"{sum(r['multi']['n_accepted'] for r in rows)} accepted."]

    # F: cost and latency (per job, from step records)
    def agg(steps_key, field):
        return [sum(st[field] for st in r[steps_key]) for r in rows]
    lines += ["", "**Cost and latency per job** (mean [min, max]; LLM latency is of the original uncached call; "
              "wall time of a cached re-run is not reported). Price: 0 (local model / free tier).", "",
              "| System | LLM calls | Input tokens | Output tokens | LLM latency (s) |", "|---|---|---|---|---|"]
    for sysname, key in [("Multi-agent", "multi_steps"), ("Single-agent", "single_steps")]:
        cells = []
        for f in ("llm_calls", "input_tokens", "output_tokens", "llm_latency_s"):
            v = agg(key, f)
            cells.append(f"{np.mean(v):.1f} [{min(v):.0f}, {max(v):.0f}]" if f != "llm_latency_s"
                         else f"{np.mean(v):.1f} [{min(v):.1f}, {max(v):.1f}]")
        lines.append(f"| {sysname} | {' | '.join(cells)} |")
    body = "\n".join(lines)
    key = f"rootcause_{args.split}_{args.provider}_{args.prompt}" + ("_final" if args.final else "")
    cmd = (f"python scripts/eval_rootcause.py --split {args.split} --provider {args.provider} --judge {jname} "
           f"--prompt {args.prompt}" + (" --final" if args.final else ""))
    write_section(key, f"Root cause, multi vs single, cost ({args.split}, {args.provider}, prompt {args.prompt}"
                       f"{', final' if args.final else ''})", body, cmd)
    print(body)


if __name__ == "__main__":
    main()

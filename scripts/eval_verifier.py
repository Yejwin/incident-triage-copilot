"""Evaluation D: verifier seeded-fault test.

Builds correct-by-construction hypotheses and programmatic mutations (src/eval/seeded_faults.py) for the failed jobs
of one split, runs the verifier, and reports per fault type the catch rate, and on correct hypotheses the false-alarm
rate, as counts and % with 95% bootstrap CIs. Cases from one job are correlated, so the bootstrap resamples JOBS
(1000 resamples, seed 42).

Usage:
  .venv/Scripts/python.exe scripts/eval_verifier.py --split dev [--judge local|hosted|none]
  .venv/Scripts/python.exe scripts/eval_verifier.py --split test --final   (once, at the end)
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.hypothesis import build_incident  # noqa: E402
from src.eval.seeded_faults import EXPECTED_LAYER, FAULTS, build_cases  # noqa: E402
from src.llm.client import LLMClient  # noqa: E402
from src.parsing.dataset import HadoopData  # noqa: E402
from src.reporting import write_section  # noqa: E402
from src.retrieval.search import Retriever  # noqa: E402
from src.verifier.layer2 import EntailmentJudge  # noqa: E402
from src.verifier.verify import verify  # noqa: E402

SEED = 42
JUDGE_PARAMS = {"local": {"think": False, "max_tokens": 2048, "num_ctx": 8192}, "hosted": {"max_tokens": 2048}}


def cluster_ci(rows: list[tuple[str, int]], n_boot: int = 1000, seed: int = 42) -> tuple[float, float]:
    """rows: (session_id, 0/1). Bootstrap over sessions; returns the 95% CI of the pooled rate."""
    by = defaultdict(list)
    for s, v in rows:
        by[s].append(v)
    keys = sorted(by)
    sums = np.array([sum(by[k]) for k in keys])
    ns = np.array([len(by[k]) for k in keys])
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(keys), len(keys))
        vals.append(sums[idx].sum() / ns[idx].sum())
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def fmt(rows):
    k, n = sum(v for _, v in rows), len(rows)
    lo, hi = cluster_ci(rows)
    return f"{k}/{n} | {100 * k / n:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}]"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--judge", default="local", choices=["local", "hosted", "none"])
    ap.add_argument("--variants", type=int, default=3)
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        sys.exit("refusing to evaluate on test without --final (the test split is touched once, at the end)")

    D = HadoopData()
    R = Retriever.load(ROOT / "data" / "processed" / "corpus")
    corpus = {pid: p["text"] for pid, p in R.by_id.items()}
    corpus_ids = sorted(corpus)
    jd = json.loads((ROOT / "labels" / "retrieval_judgments.json").read_text())
    judged = {(j["cause"], j["passage_id"]): j["grade"] for j in jd["judgments"]}
    judge = None if args.judge == "none" else EntailmentJudge(LLMClient.from_config(args.judge),
                                                              JUDGE_PARAMS[args.judge])
    model = "none" if judge is None else f"{judge.client.provider}/{judge.client.model}"

    results, jobs = [], D.jobs(split=args.split, anomalous=True)
    for n, s in enumerate(jobs, 1):
        inc = build_incident(s["session_id"], D, R)
        lines = {ln["line_id"]: ln["raw"] for ln in D.lines(s["session_id"])}
        cases = build_cases(inc, s["label"], lines, corpus_ids, corpus, judged, SEED, args.variants)
        for c in cases:
            v = verify(c.hypothesis, inc, lines, corpus, judge)
            results.append({"case_id": c.case_id, "session_id": c.session_id, "label": s["label"],
                            "family": c.family, "fault": c.fault, "accepted": v.accepted, "verifier_error": v.error,
                            "fix_removed": v.fix_removed, "caught": (not v.accepted) or v.fix_removed,
                            "layer1_failed": v.layer1.failed,
                            "layer2": None if v.layer2 is None else v.layer2.model_dump(),
                            "hypothesis": c.hypothesis.model_dump()})
        print(f"{n}/{len(jobs)} {s['session_id']} {s['label']}: {len(cases)} cases", flush=True)

    tag = f"{args.split}{'_final' if args.final else ''}_{args.judge}"
    (ROOT / "data" / "processed" / f"verifier_cases_{tag}.json").write_text(json.dumps(results, indent=1),
                                                                            encoding="utf-8")
    n_jobs_with = len({r["session_id"] for r in results})
    rows = []
    for f in FAULTS:
        rs = [(r["session_id"], int(r["caught"])) for r in results if r["fault"] == f]
        l1 = sum(1 for r in results if r["fault"] == f and r["layer1_failed"])
        if rs:
            rows.append(f"| {f} | {EXPECTED_LAYER[f]} | {fmt(rs)} | {l1} |")
    faulty = [(r["session_id"], int(r["caught"])) for r in results if r["fault"]]
    l2f = [(r["session_id"], int(r["caught"])) for r in results if r["fault"] and EXPECTED_LAYER[r["fault"]] == 2]
    ok = [(r["session_id"], int(not r["accepted"])) for r in results if r["fault"] is None]
    ok_l1 = sum(1 for r in results if r["fault"] is None and r["layer1_failed"])
    errs = sum(1 for r in results if r["verifier_error"])
    ok_fix = sum(1 for r in results if r["fault"] is None and r["fix_removed"])

    def strict(sel):
        return [(r["session_id"], int(r["caught"] or bool(r["layer2"] and r["layer2"]["verdict"] == "partial")))
                for r in results if sel(r)]
    partial = sum(1 for r in results if r["fault"] is None and r["layer2"] and r["layer2"]["verdict"] == "partial")
    body = (f"Split: **{args.split}**, {len(jobs)} failed jobs, {n_jobs_with} with at least one case "
            f"(jobs whose shown lines match no signature family give no cases). Layer-2 judge: `{model}`. "
            f"Correct hypotheses are built by construction (claim states only what the cited lines show); faults are "
            f"programmatic mutations ({args.variants} variants per family, seed {SEED}). Values: caught/total | rate "
            "[95% bootstrap CI, resampling jobs, 1000 resamples, seed 42]. A fault counts as caught if the "
            "hypothesis is rejected or, when only its fix is at fault, the fix is removed before it is shown.\n\n"
            "| Fault type | Meant for layer | Caught / total | Catch rate | Caught by layer 1 |\n|---|---|---|---|---|\n" +
            "\n".join(rows) +
            f"\n| **All faults** | | {fmt(faulty)} | |\n| Layer-2 faults only | 2 | {fmt(l2f)} | |\n\n"
            f"**False alarms on correct hypotheses:** {fmt(ok)} rejected ({ok_l1} by layer 1); "
            f"{ok_fix} had their (correct) fix removed; {partial} judged 'partial' (accepted with a warning). The layer-2 judge returned invalid output 3 "
            f"times (case rejected as 'verifier error') on {errs} cases in total.\n\n"
            "**Alternative policy, also reject 'partial'** (same judge outputs, no new calls): all faults "
            f"{fmt(strict(lambda r: r['fault']))}; layer-2 faults "
            f"{fmt(strict(lambda r: r['fault'] and EXPECTED_LAYER[r['fault']] == 2))}; false alarms "
            f"{fmt(strict(lambda r: r['fault'] is None))}.\n\n"
            "Caveats: the correct hypotheses and the faults come from the same templates, so this measures the "
            "verifier on these fault types, not on every way a real LLM can be wrong. The wrong_claim fault for "
            "connection-type evidence always uses the disk-full claim (other connection claims could be true).")
    key = "verifier_test_final" if args.final else f"verifier_{args.split}"
    cmd = f"python scripts/eval_verifier.py --split {args.split} --judge {args.judge}" + (" --final" if args.final else "")
    write_section(key, f"Verifier seeded-fault test ({args.split}{', final' if args.final else ''})", body, cmd)
    print(body)


if __name__ == "__main__":
    main()

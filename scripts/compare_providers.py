"""Paired comparison of the two hypothesis models on the same jobs (multi-agent pipeline, prompt v2).

Reads the stored evaluation rows (no LLM calls) and reports, per metric, the difference hosted - local with a 95%
paired bootstrap CI (resampling jobs, 1000 resamples, seed 42), plus the discordant-pair counts for top-1
(jobs where only one model is right). A paired analysis is more sensitive than comparing two separate CIs.
Added 2026-12-08 after the final run, as a post-hoc analysis of the stored outputs; nothing was re-run or re-tuned.

Usage: .venv/Scripts/python.exe scripts/compare_providers.py --split test --final
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.reporting import write_section  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--prompt", default="v2")
    args = ap.parse_args()
    tag = f"{args.split}{'_final' if args.final else ''}"
    load = lambda p: {r["session_id"]: r for r in json.loads(  # noqa: E731
        (ROOT / "data" / "processed" / f"rootcause_{tag}_{p}_{p}_{args.prompt}.json").read_text(encoding="utf-8"))}
    H, L = load("hosted"), load("local")
    sids = sorted(H)
    assert sids == sorted(L), "the two runs cover different jobs"
    rng = np.random.default_rng(42)
    idx = rng.integers(0, len(sids), (1000, len(sids)))
    lines = [f"Split **{args.split}**, {len(sids)} failed jobs, same jobs for both models (multi-agent pipeline, "
             f"prompt {args.prompt}). Difference = Gemini (`hosted`) minus qwen3:4b (`local`), in percentage points, "
             "with a 95% paired bootstrap CI over jobs (1000 resamples, seed 42). A CI that includes 0 means the "
             "difference is not shown on this sample. Post-hoc analysis of the stored outputs (no new LLM calls).",
             "", "| Metric | Gemini | qwen3:4b | Difference (pp) |", "|---|---|---|---|"]
    for m, name in [("top1", "Top-1 correct"), ("top3", "Top-3 correct"), ("abstain", "Abstained"),
                    ("wrong_confident", "Top-1 wrong cause")]:
        h = np.array([H[s]["multi"][m] for s in sids], float)
        l_ = np.array([L[s]["multi"][m] for s in sids], float)
        d = h - l_
        boots = d[idx].mean(axis=1)
        lo, hi = np.percentile(boots, [2.5, 97.5])
        lines.append(f"| {name} | {100 * h.mean():.1f}% | {100 * l_.mean():.1f}% | {100 * d.mean():+.1f} "
                     f"[{100 * lo:+.1f}, {100 * hi:+.1f}] |")
    only_h = sum(H[s]["multi"]["top1"] and not L[s]["multi"]["top1"] for s in sids)
    only_l = sum(L[s]["multi"]["top1"] and not H[s]["multi"]["top1"] for s in sids)
    both = sum(H[s]["multi"]["top1"] and L[s]["multi"]["top1"] for s in sids)
    lines += ["", f"Top-1, job by job: both correct {both}, only Gemini correct {only_h}, only qwen3:4b correct "
                  f"{only_l}, neither {len(sids) - both - only_h - only_l}."]
    body = "\n".join(lines)
    key = f"compare_providers_{tag}"
    cmd = f"python scripts/compare_providers.py --split {args.split}" + (" --final" if args.final else "")
    write_section(key, f"Gemini vs qwen3:4b, paired ({args.split}{', final' if args.final else ''})", body, cmd)
    print(body)


if __name__ == "__main__":
    main()

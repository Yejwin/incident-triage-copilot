"""Run the full evaluation suite and write every number to docs/results.md.

  --split dev            all evaluations on the dev split (for development; thresholds and prompts chosen here)
  --split test --final   the one-time final run on the held-out test split

Each step is its own script (so it can be re-run alone); this file only runs them in order and stops on the first
failure. LLM calls are cached, so a re-run replays the cache.

Usage: .venv/Scripts/python.exe scripts/run_eval.py --split dev [--provider hosted --prompt v2]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--providers", nargs="+", default=["hosted", "local"])
    ap.add_argument("--prompt", default="v2")
    ap.add_argument("--verifier-judge", default="local")
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        sys.exit("refusing to evaluate on test without --final")
    fin = ["--final"] if args.final else []
    sp = ["--split", args.split]
    steps = [
        ["scripts/eval_detection.py", "--dataset", "hadoop", *sp, *fin],                 # A
        ["scripts/eval_detection.py", "--dataset", "hdfs_v1", *sp, *fin],                # A
        ["scripts/eval_retrieval.py", *sp, *fin],                                        # B
        ["scripts/eval_verifier.py", *sp, "--judge", args.verifier_judge, *fin],         # D
    ]
    for p in args.providers:                                                             # C, E, F
        steps.append(["scripts/eval_rootcause.py", *sp, "--provider", p, "--prompt", args.prompt, *fin])
        tag = f"{args.split}{'_final' if args.final else ''}_{p}_{p}_{args.prompt}"
        steps.append(["scripts/failure_analysis.py", "--run", f"rootcause_{tag}"])      # G
    for s in steps:
        print(">>", " ".join(s), flush=True)
        subprocess.run([PY, *s], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()

"""Evaluation G: failure analysis of a root-cause run (reads the JSON written by eval_rootcause.py; no LLM calls).

For every failed job, classify the multi-agent outcome:
  correct              top-1 accepted hypothesis has the labelled cause
  agent_abstained      the agent said "insufficient evidence" (no hypotheses)
  verifier_rejected    the agent proposed hypotheses but the verifier rejected all of them
  wrong_cause          top-1 accepted hypothesis names another cause
plus a confusion table (label x top-1 category), the verifier's rejection reasons, and whether the incident's shown
lines contained any known error signature (a proxy for "the evidence was visible to the agent at all").

Usage: .venv/Scripts/python.exe scripts/failure_analysis.py --run rootcause_dev_hosted_hosted_v2
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agents.schemas import LABEL_TO_CATEGORY  # noqa: E402
from src.eval.seeded_faults import ANY_SIG  # noqa: E402
from src.reporting import write_section  # noqa: E402

CATS = ["machine_down", "network_disconnection", "disk_full", "other", "(none)"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="file stem under data/processed/, e.g. rootcause_dev_hosted_hosted_v2")
    args = ap.parse_args()
    rows = json.loads((ROOT / "data" / "processed" / f"{args.run}.json").read_text(encoding="utf-8"))

    outcome, conf, reasons, sig_by_outcome = Counter(), Counter(), Counter(), Counter()
    for r in rows:
        rep = r["multi_report"]
        gold = LABEL_TO_CATEGORY[r["label"]]
        top = rep["accepted"][0]["hypothesis"]["cause_category"] if rep["accepted"] else "(none)"
        if top == gold:
            o = "correct"
        elif r["insufficient"] or (not rep["accepted"] and not rep["rejected"]):
            o = "agent_abstained"
        elif not rep["accepted"]:
            o = "verifier_rejected"
        else:
            o = "wrong_cause"
        outcome[o] += 1
        conf[(gold, top)] += 1
        for rej in rep["rejected"]:
            for why in rej["verifier"]["reasons"]:
                reasons[re.split(r"[:(]", why)[0].strip()] += 1
        sig_by_outcome[(o, r.get("signature_visible"))] += 1

    n = len(rows)
    golds = [c for c in CATS if any(conf[(c, t)] for t in CATS)]
    body = [f"Run `{args.run}`: {n} failed jobs.", "",
            "| Outcome | Jobs |", "|---|---|"] + [f"| {k} | {outcome[k]}/{n} |" for k in
                                                ("correct", "agent_abstained", "verifier_rejected", "wrong_cause")]
    body += ["", "Confusion (rows: labelled cause, columns: top-1 accepted category):", "",
             "| Label \\ top-1 | " + " | ".join(CATS) + " |", "|---" * (len(CATS) + 1) + "|"]
    body += [f"| {g} | " + " | ".join(str(conf[(g, t)]) for t in CATS) + " |" for g in golds]
    body += ["", "Verifier rejection reasons (count of hypotheses): " +
             (", ".join(f"{k} {v}" for k, v in reasons.most_common()) or "none")]
    vis = {k: v for k, v in sig_by_outcome.items() if k[1] is not None}
    if vis:
        body += ["", "Known error signature visible in the shown lines, by outcome: " +
                 "; ".join(f"{o} {'yes' if s else 'no'}: {v}" for (o, s), v in sorted(vis.items()))]
    text = "\n".join(body)
    write_section(f"failure_{args.run}", f"Failure analysis ({args.run})", text,
                  f"python scripts/failure_analysis.py --run {args.run}")
    print(text)


if __name__ == "__main__":
    main()

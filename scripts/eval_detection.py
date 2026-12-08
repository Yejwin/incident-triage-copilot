"""Evaluation A: detection. Does the system flag the failing sessions?

Detectors (each gives a session score; a session is flagged if score >= threshold):
  severity_rarity  max over the session's templates of rarity(t) * (1 + severity(t))  (the Log Parser agent's signal;
                   rarity from DEV-normal sessions only, see src/parsing/signals.py)
  rare_template    max over templates of rarity(t)  (no severity weighting)
  any_warn_error   1 if any line is WARN/ERROR/FATAL, else 0  (no threshold)
Thresholds are chosen on DEV (max F1) and applied unchanged to TEST. Metrics: precision, recall, F1 with 95%
bootstrap CIs over sessions (1000 resamples, seed 42).

HDFS: test blocks often repeat a dev block exactly (split audit). Results are also reported on the "novel" subset:
test blocks whose template sequence never occurs in dev.

Usage: .venv/Scripts/python.exe scripts/eval_detection.py --dataset hadoop|hdfs_v1 --split dev
       .venv/Scripts/python.exe scripts/eval_detection.py --dataset hadoop|hdfs_v1 --split test --final
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.parsing.signals import EXC, LEVEL_W  # noqa: E402
from src.reporting import write_section  # noqa: E402

DETECTORS = ["severity_rarity", "rare_template", "any_warn_error"]


def template_levels(d: Path) -> dict[str, float]:
    """Highest level weight seen for each template (from the lines table)."""
    t = pq.read_table(d / "lines.parquet", columns=["template_id", "level"])
    t = t.group_by(["template_id", "level"]).aggregate([])
    w: dict[str, float] = defaultdict(float)
    for tid, lvl in zip(t["template_id"].to_pylist(), t["level"].to_pylist()):
        w[tid] = max(w[tid], LEVEL_W.get(lvl or "", 0.0))
    return w


def scores(sessions, templates, lvl_w) -> dict[str, np.ndarray]:
    normal = [s for s in sessions if s["split"] == "dev" and not s["anomalous"]]
    df = Counter()
    for s in normal:
        df.update(set(s["template_seq"]))
    n = len(normal)

    def rarity(dfc, nn):
        return -math.log((dfc + 1) / (nn + 2))

    tids = {t for s in sessions for t in s["template_seq"]}
    rar = {t: rarity(df.get(t, 0), n) for t in tids}
    sev = {t: lvl_w.get(t, 0.0) + (1.0 if EXC.search(templates.get(t, {}).get("template", "")) else 0.0)
           for t in tids}
    out = {k: np.zeros(len(sessions)) for k in DETECTORS}
    for i, s in enumerate(sessions):
        u = set(s["template_seq"])
        if s["split"] == "dev" and not s["anomalous"]:
            # leave-one-out: a dev-normal session must not count towards its own rarity profile
            r = {t: rarity(df[t] - 1, n - 1) for t in u}
        else:
            r = rar
        out["severity_rarity"][i] = max(r[t] * (1 + sev[t]) for t in u)
        out["rare_template"][i] = max(r[t] for t in u)
        out["any_warn_error"][i] = float(any(lvl_w.get(t, 0.0) > 0 for t in u))
    return out


def prf(y: np.ndarray, p: np.ndarray) -> tuple[float, float, float]:
    tp = float((y & p).sum())
    prec = tp / p.sum() if p.sum() else 0.0
    rec = tp / y.sum() if y.sum() else 0.0
    return prec, rec, (2 * prec * rec / (prec + rec) if prec + rec else 0.0)


def best_threshold(y, s) -> float:
    cands = np.unique(s)
    if len(cands) > 2000:
        cands = np.unique(np.quantile(s, np.linspace(0, 1, 2001)))
    f1 = [prf(y, s >= c)[2] for c in cands]
    return float(cands[int(np.argmax(f1))])


def boot(y, p, n_boot=1000, seed=42):
    rng = np.random.default_rng(seed)
    vals = np.array([prf(y[idx], p[idx]) for idx in (rng.integers(0, len(y), len(y)) for _ in range(n_boot))])
    return np.percentile(vals, 2.5, axis=0), np.percentile(vals, 97.5, axis=0)


def table(y, preds: dict[str, np.ndarray]) -> str:
    rows = ["| Detector | Precision | Recall | F1 | Flagged |", "|---|---|---|---|---|"]
    for k, p in preds.items():
        est, (lo, hi) = prf(y, p), boot(y, p)
        cell = [f"{100 * est[j]:.1f}% [{100 * lo[j]:.1f}, {100 * hi[j]:.1f}]" for j in range(3)]
        rows.append(f"| {k} | {' | '.join(cell)} | {int(p.sum())} |")
    return "\n".join(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="hadoop", choices=["hadoop", "hdfs_v1"])
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--final", action="store_true")
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        sys.exit("refusing to evaluate on test without --final (the test split is touched once, at the end)")
    d = ROOT / "data" / "processed" / args.dataset
    sessions = pq.read_table(d / "sessions.parquet",
                             columns=["session_id", "anomalous", "split", "template_seq"]).to_pylist()
    templates = json.loads((d / "templates.json").read_text(encoding="utf-8"))
    if "seq_index" in templates:  # HDFS: template_seq stores integer indices into seq_index
        idx = {int(k): v for k, v in templates["seq_index"].items()}
        templates = templates["templates"]
        for s in sessions:
            s["template_seq"] = [idx[i] for i in s["template_seq"]]
    sc = scores(sessions, templates, template_levels(d))
    split = np.array([s["split"] for s in sessions])
    y_all = np.array([bool(s["anomalous"]) for s in sessions])
    dev, ev = split == "dev", split == args.split
    thr = {k: (0.5 if k == "any_warn_error" else best_threshold(y_all[dev], sc[k][dev])) for k in DETECTORS}
    preds = {k: sc[k][ev] >= thr[k] for k in DETECTORS}
    y = y_all[ev]

    parts = [f"Dataset **{args.dataset}**, split **{args.split}**: {int(ev.sum())} sessions, {int(y.sum())} "
             f"anomalous. Thresholds chosen on dev (max F1): " +
             ", ".join(f"{k} {v:.3f}" for k, v in thr.items() if k != "any_warn_error") + ". Values: estimate "
             "[95% bootstrap CI over sessions, 1000 resamples, seed 42]." +
             (" Dev-normal sessions are scored leave-one-out against the normal profile. **Dev numbers are in-sample for the threshold (optimistic).**" if args.split == "dev" else ""),
             "", table(y, preds)]
    if args.dataset == "hdfs_v1" and args.split == "test":
        dev_seqs = {tuple(s["template_seq"]) for s in sessions if s["split"] == "dev"}
        seq_labels = defaultdict(set)
        for s in sessions:
            seq_labels[tuple(s["template_seq"])].add(bool(s["anomalous"]))
        conflict = sum(1 for v in seq_labels.values() if len(v) > 1)
        novel = np.array([tuple(s["template_seq"]) not in dev_seqs for s in sessions])[ev]
        parts += ["", f"**Novel test blocks only** (template sequence never seen in dev): {int(novel.sum())} "
                      f"blocks, {int(y[novel].sum())} anomalous.", "",
                  table(y[novel], {k: p[novel] for k, p in preds.items()}), "",
                  f"Label conflicts: {conflict} distinct template sequences occur with both labels "
                  f"(out of {len(seq_labels)} distinct sequences)."]
    body = "\n".join(parts)
    key = f"detection_{args.dataset}_{args.split}" + ("_final" if args.final else "")
    cmd = f"python scripts/eval_detection.py --dataset {args.dataset} --split {args.split}" + \
          (" --final" if args.final else "")
    write_section(key, f"Detection: {args.dataset} ({args.split}{', final' if args.final else ''})", body, cmd)
    print(body)


if __name__ == "__main__":
    main()

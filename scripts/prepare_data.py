"""Parse raw logs, split by session, mine templates on dev only, write processed files.

Usage:
  .venv/Scripts/python.exe scripts/prepare_data.py --dataset hadoop
  .venv/Scripts/python.exe scripts/prepare_data.py --dataset hdfs

Outputs (data/processed/<dataset>/):
  lines.parquet     one row per physical log line, with line_id, split and template_id
  sessions.parquet  one row per session: label, split, template sequence
  templates.json    template_id -> template text and dev count (mined on dev only)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from array import array
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.parsing.loaders import (iter_hadoop_lines, iter_hdfs_lines,  # noqa: E402
                                 read_hadoop_labels, read_hdfs_labels)
from src.parsing.split import stratified_split  # noqa: E402
from src.parsing.templates import TemplateStore  # noqa: E402


def load_cfg() -> dict:
    return yaml.safe_load((ROOT / "config" / "config.yaml").read_text(encoding="utf-8"))


def drain_kwargs(cfg: dict) -> dict:
    d = cfg["drain"]
    return {"sim_th": d["sim_th"], "depth": d["depth"], "max_children": d["max_children"]}


# ---------------------------------------------------------------- Hadoop

def prepare_hadoop(cfg: dict) -> None:
    dcfg = cfg["datasets"]["hadoop"]
    root = ROOT / dcfg["root"]
    out = ROOT / cfg["paths"]["processed"] / "hadoop"
    out.mkdir(parents=True, exist_ok=True)

    labels = read_hadoop_labels(ROOT / dcfg["labels"])
    missing = [a for a in labels if not (root / a).is_dir()]
    if missing:
        raise SystemExit(f"label file lists jobs with no log folder: {missing}")
    split = stratified_split({a: v["label"] for a, v in labels.items()}, dcfg["dev_fraction"], cfg["seed"])

    store = TemplateStore("H", **drain_kwargs(cfg))
    rows: list[dict] = []
    # Fit on dev jobs first (sorted, deterministic), then assign test jobs.
    for phase in ("dev", "test"):
        if phase == "test":
            store.finish_fit()
        for app in sorted(a for a in labels if split[a] == phase):
            for r in iter_hadoop_lines(root, app):
                r["template_id"] = store.fit_one(r["message"]) if phase == "dev" else store.assign(r["message"])
                r["split"] = phase
                rows.append(r)

    pq.write_table(pa.Table.from_pylist(rows), out / "lines.parquet")
    store.save(out / "templates.json")

    seqs: dict[str, list[str]] = {}
    for r in rows:
        seqs.setdefault(r["session_id"], []).append(r["template_id"])
    sessions = [{
        "session_id": a,
        "app": labels[a]["app"],
        "label": labels[a]["label"],
        "anomalous": labels[a]["label"] != "Normal",
        "cluster_run": a.split("_")[1],
        "split": split[a],
        "n_lines": len(seqs[a]),
        "template_seq": seqs[a],
    } for a in sorted(labels)]
    pq.write_table(pa.Table.from_pylist(sessions), out / "sessions.parquet")
    print(f"hadoop: {len(rows)} lines, {len(sessions)} jobs, {len(store.templates())} dev templates -> {out}")


# ---------------------------------------------------------------- HDFS

def prepare_hdfs(cfg: dict) -> None:
    dcfg = cfg["datasets"]["hdfs_v1"]
    log = ROOT / dcfg["log"]
    out = ROOT / cfg["paths"]["processed"] / "hdfs_v1"
    out.mkdir(parents=True, exist_ok=True)

    labels = read_hdfs_labels(ROOT / dcfg["labels"])
    split = stratified_split(labels, dcfg["dev_fraction"], cfg["seed"])

    def line_split(blocks: list[str]) -> str:
        sides = {split.get(b, "unlabelled") for b in blocks}
        if not sides:
            return "none"
        return sides.pop() if len(sides) == 1 else "mixed"

    store = TemplateStore("D", **drain_kwargs(cfg))

    # Pass 1: mine templates on lines that belong only to dev blocks.
    t = time.time()
    n_fit = 0
    for r in iter_hdfs_lines(log):
        if line_split(r["session_ids"]) == "dev":
            store.fit_one(r["message"])
            n_fit += 1
    store.finish_fit()
    print(f"hdfs pass 1: fitted {n_fit} dev lines, {len(store.templates())} templates, {time.time() - t:.0f}s", flush=True)

    # Pass 2: assign every line (dev lines re-match their own fitted templates), write parquet in batches.
    t = time.time()
    tid_index: dict[str, int] = {}
    seqs: dict[str, array] = {b: array("i") for b in labels}
    schema = pa.schema([
        ("line_id", pa.string()), ("lineno", pa.int64()), ("ts", pa.string()), ("level", pa.string()),
        ("component", pa.string()), ("message", pa.string()), ("raw", pa.string()),
        ("session_ids", pa.list_(pa.string())), ("split", pa.string()), ("template_id", pa.string()),
    ])
    writer = pq.ParquetWriter(out / "lines.parquet", schema)
    batch: list[dict] = []
    counts = {"dev": 0, "test": 0, "mixed": 0, "none": 0, "unlabelled": 0}
    for r in iter_hdfs_lines(log):
        r["split"] = line_split(r["session_ids"])
        counts[r["split"]] += 1
        tid = store.assign(r["message"])
        r["template_id"] = tid
        idx = tid_index.setdefault(tid, len(tid_index))
        for b in r["session_ids"]:
            if b in seqs:
                seqs[b].append(idx)
        batch.append(r)
        if len(batch) >= 500_000:
            writer.write_table(pa.Table.from_pylist(batch, schema))
            batch.clear()
            print(f"  ... {r['lineno']:,} lines", flush=True)
    if batch:
        writer.write_table(pa.Table.from_pylist(batch, schema))
    writer.close()

    templates = store.templates()
    index_to_tid = {i: t_ for t_, i in tid_index.items()}
    (out / "templates.json").write_text(json.dumps({
        "templates": templates,
        "seq_index": index_to_tid,  # template_seq in sessions.parquet stores these integer indices
    }, indent=1), encoding="utf-8")

    sessions = pa.table({
        "session_id": list(labels),
        "label": [labels[b] for b in labels],
        "anomalous": [labels[b] == "Anomaly" for b in labels],
        "split": [split[b] for b in labels],
        "template_seq": pa.array([seqs[b].tolist() for b in labels], pa.list_(pa.int32())),
    })
    pq.write_table(sessions, out / "sessions.parquet")
    print(f"hdfs pass 2: {sum(counts.values())} lines {counts}, {time.time() - t:.0f}s -> {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=["hadoop", "hdfs"], required=True)
    a = ap.parse_args()
    cfg = load_cfg()
    {"hadoop": prepare_hadoop, "hdfs": prepare_hdfs}[a.dataset](cfg)

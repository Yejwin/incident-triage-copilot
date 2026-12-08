"""Audit the dev/test split for leakage. Writes data/processed/<ds>/split_audit.json and a docs/results.md section.

Usage: .venv/Scripts/python.exe scripts/split_audit.py --dataset hadoop|hdfs

Checks
  1. No session appears in both splits.
  2. Exact duplicates: test sessions whose masked message sequence equals some dev session's
     (masking replaces ids, IPs, hosts, paths, numbers stay; same masks as template mining).
  3. Normalised-template duplicates: test sessions whose template-id sequence equals some dev session's,
     and whose template multiset (order ignored) equals some dev session's.
  4. Lines that belong to sessions on both sides (HDFS lines can name several blocks).
  5. Test lines whose message matched no dev template ("unseen").
  6. Hadoop only: cluster runs present on both sides; nearest dev job by template-set Jaccard.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.parsing.templates import TemplateStore  # noqa: E402
from src.reporting import write_section  # noqa: E402


def pct(a: int, b: int) -> str:
    return f"{a:,} / {b:,} ({100 * a / b:.1f}%)" if b else f"{a} / 0"


def dup_counts(sessions: list[dict], key: str) -> dict:
    dev_keys = {s[key] for s in sessions if s["split"] == "dev"}
    out = defaultdict(lambda: [0, 0])  # label -> [dup, total] over test sessions
    for s in sessions:
        if s["split"] == "test":
            out[s["label"]][1] += 1
            out[s["label"]][0] += s[key] in dev_keys
    return dict(out)


def audit(ds: str) -> None:
    d = ROOT / "data" / "processed" / ("hadoop" if ds == "hadoop" else "hdfs_v1")
    masker = TemplateStore("tmp").miner.masker
    sess_tbl = pq.read_table(d / "sessions.parquet")
    sessions = sess_tbl.to_pylist()
    r: dict = {"dataset": ds}

    # 1. disjoint
    ids_by_split = defaultdict(set)
    for s in sessions:
        ids_by_split[s["split"]].add(s["session_id"])
    r["sessions_in_both_splits"] = len(ids_by_split["dev"] & ids_by_split["test"])
    r["sessions"] = {k: len(v) for k, v in ids_by_split.items()}
    r["sessions_by_label_split"] = {f"{lab}|{sp}": n for (lab, sp), n in
                                    sorted(Counter((s["label"], s["split"]) for s in sessions).items())}

    # 2. exact (masked message sequence) - stream lines, hash per session
    hashes: dict[str, "hashlib._Hash"] = defaultdict(hashlib.sha1)
    cols = ["message", "session_id" if ds == "hadoop" else "session_ids", "split", "template_id"]
    pf = pq.ParquetFile(d / "lines.parquet")
    unseen = Counter()
    line_splits = Counter()
    for batch in pf.iter_batches(batch_size=200_000, columns=cols):
        b = batch.to_pydict()
        sid_col = b[cols[1]]
        for msg, sids, sp, tid in zip(b["message"], sid_col, b["split"], b["template_id"]):
            line_splits[sp] += 1
            if sp == "test":
                unseen["test_lines"] += 1
                unseen["unseen_lines"] += tid[1] == "U"
            h = masker.mask(msg).encode() + b"\n"
            for sid in ([sids] if ds == "hadoop" else sids):
                hashes[sid].update(h)
    for s in sessions:
        s["exact_key"] = hashes[s["session_id"]].hexdigest()
        seq = s["template_seq"]
        s["seq_key"] = hashlib.sha1(json.dumps(seq).encode()).hexdigest()
        s["bag_key"] = hashlib.sha1(json.dumps(sorted(Counter(seq).items(), key=str)).encode()).hexdigest()
    r["exact_duplicate_test_sessions"] = dup_counts(sessions, "exact_key")
    r["template_sequence_duplicate_test_sessions"] = dup_counts(sessions, "seq_key")
    r["template_multiset_duplicate_test_sessions"] = dup_counts(sessions, "bag_key")

    # 4/5
    r["lines_by_split"] = dict(line_splits)
    r["unseen_template_test_lines"] = dict(unseen)

    # 6. Hadoop only
    if ds == "hadoop":
        runs = defaultdict(lambda: defaultdict(set))
        for s in sessions:
            runs[s["cluster_run"]][s["split"]].add(s["label"])
        r["cluster_runs"] = {k: {sp: sorted(v) for sp, v in d_.items()} for k, d_ in sorted(runs.items())}
        r["cluster_runs_on_both_sides"] = sum(1 for d_ in runs.values() if "dev" in d_ and "test" in d_)
        dev = [s for s in sessions if s["split"] == "dev"]
        nn = []
        for s in sessions:
            if s["split"] != "test":
                continue
            ts = set(s["template_seq"])
            best = max(dev, key=lambda x: len(ts & set(x["template_seq"])) / len(ts | set(x["template_seq"])))
            jac = len(ts & set(best["template_seq"])) / len(ts | set(best["template_seq"]))
            nn.append({"test": s["session_id"], "label": s["label"], "nearest_dev": best["session_id"],
                       "nearest_dev_label": best["label"], "jaccard": round(jac, 3)})
        r["nearest_dev_by_template_jaccard"] = nn

    out = d / "split_audit.json"
    out.write_text(json.dumps(r, indent=1), encoding="utf-8")
    write_section(f"split_audit_{ds}", f"Split audit: {ds}", render(r), f"python scripts/split_audit.py --dataset {ds}")
    print(render(r))


def render(r: dict) -> str:
    L = [f"Sessions: dev {r['sessions'].get('dev', 0):,}, test {r['sessions'].get('test', 0):,}. "
         f"Sessions in both splits: **{r['sessions_in_both_splits']}**.", "",
         "| Label | Split | Sessions |", "|---|---|---|"]
    for k, n in r["sessions_by_label_split"].items():
        lab, sp = k.split("|")
        L.append(f"| {lab} | {sp} | {n:,} |")
    L += ["", "Test sessions that duplicate some dev session:", "",
          "| Label | Exact (masked messages, in order) | Same template sequence | Same template multiset |",
          "|---|---|---|---|"]
    for lab in sorted(r["exact_duplicate_test_sessions"]):
        e, s, b = (r[k][lab] for k in ("exact_duplicate_test_sessions", "template_sequence_duplicate_test_sessions",
                                        "template_multiset_duplicate_test_sessions"))
        L.append(f"| {lab} | {pct(*e)} | {pct(*s)} | {pct(*b)} |")
    u = r["unseen_template_test_lines"]
    L += ["", f"Lines by split: {', '.join(f'{k} {v:,}' for k, v in sorted(r['lines_by_split'].items()))}.",
          f"Test lines whose message matched no dev template: {pct(u.get('unseen_lines', 0), u.get('test_lines', 0))}."]
    if "cluster_runs" in r:
        L += ["", f"Cluster runs with jobs on both sides of the split: {r['cluster_runs_on_both_sides']} "
                  f"of {len(r['cluster_runs'])}.", "", "| Cluster run | Dev labels | Test labels |", "|---|---|---|"]
        for k, v in r["cluster_runs"].items():
            L.append(f"| {k} | {', '.join(v.get('dev', [])) or '-'} | {', '.join(v.get('test', [])) or '-'} |")
        nn = r["nearest_dev_by_template_jaccard"]
        same = sum(1 for x in nn if x["label"] == x["nearest_dev_label"])
        hi = sum(1 for x in nn if x["jaccard"] >= 0.9)
        L += ["", f"Nearest dev job by template-set Jaccard: {pct(same, len(nn))} test jobs have a nearest dev job "
                  f"with the same label; {hi} of {len(nn)} have Jaccard >= 0.9."]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=["hadoop", "hdfs"], required=True)
    audit(ap.parse_args().dataset)

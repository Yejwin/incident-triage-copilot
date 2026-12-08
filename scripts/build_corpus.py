"""Chunk the fetched Hadoop docs into passages. Writes data/processed/corpus/passages.jsonl and a results section.

Usage: .venv/Scripts/python.exe scripts/build_corpus.py   (run scripts/fetch_corpus.py first)
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.reporting import write_section  # noqa: E402
from src.retrieval.corpus import chunk_file, load_files  # noqa: E402

SRC = ROOT / "data" / "raw" / "corpus" / "hadoop"
OUT = ROOT / "data" / "processed" / "corpus"


def main() -> None:
    manifest = json.loads((SRC / "manifest.json").read_text())
    passages = [p for path, text in load_files(SRC) for p in chunk_file(path, text)]
    ids = [p["passage_id"] for p in passages]
    assert len(ids) == len(set(ids)), "duplicate passage ids"
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "passages.jsonl").open("w", encoding="utf-8") as f:
        for p in passages:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    kinds = Counter(p["kind"] for p in passages)
    rows = ["| Kind | Passages | Median chars | Source files |", "|---|---|---|---|"]
    files_by_kind = Counter(p["source_path"] for p in passages)
    for k in ("doc", "changelog", "relnotes", "config"):
        lens = [len(p["text"]) for p in passages if p["kind"] == k]
        nfiles = len({p["source_path"] for p in passages if p["kind"] == k})
        rows.append(f"| {k} | {kinds[k]:,} | {statistics.median(lens):.0f} | {nfiles} |")
    rows.append(f"| **total** | **{len(passages):,}** | | {len(files_by_kind)} |")
    n_xml = sum(1 for f in manifest["files"] if f["path"].endswith(".xml"))
    body = (f"Source: apache/hadoop at commit `{manifest['commit']}` ({len(manifest['files']) - n_xml} markdown files "
            f"under `src/site/` and {n_xml} `*-default.xml` files), licence {manifest['licence']}. "
            f"Changelogs: BUG FIXES rows only, "
            f"8 rows per passage, reporter/contributor names dropped. Release notes without text are skipped. "
            f"Config: one passage per documented property in core/hdfs/yarn/mapred-default.xml (added 2026-12-07, "
            f"after the first retrieval run on dev showed no passage explaining the failure modes; properties "
            f"without a description are skipped).\n\n"
            + "\n".join(rows))
    write_section("corpus", "Knowledge corpus", body, "python scripts/build_corpus.py")
    print(body)


if __name__ == "__main__":
    main()

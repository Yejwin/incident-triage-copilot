"""Download the knowledge corpus: Apache Hadoop site documentation (markdown) at a pinned commit.

Licence: Apache License 2.0 (https://github.com/apache/hadoop/blob/<sha>/LICENSE.txt). See docs/DATA_SOURCES.md.

Usage: .venv/Scripts/python.exe scripts/fetch_corpus.py
Writes data/raw/corpus/hadoop/<repo path> and data/raw/corpus/hadoop/manifest.json.
"""
from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHA = "84f6d3953eb0c2d5ea5a099a94716822b65b3940"  # apache/hadoop trunk, 2026-12-03T08:07:49Z
TREE = f"https://api.github.com/repos/apache/hadoop/git/trees/{SHA}?recursive=1"
RAW = f"https://raw.githubusercontent.com/apache/hadoop/{SHA}/{{}}"
DEST = ROOT / "data" / "raw" / "corpus" / "hadoop"


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "corpus-fetch"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


CONFIG_FILES = [  # default configuration with descriptions of every setting (Apache-2.0, same commit)
    "hadoop-common-project/hadoop-common/src/main/resources/core-default.xml",
    "hadoop-hdfs-project/hadoop-hdfs/src/main/resources/hdfs-default.xml",
    "hadoop-yarn-project/hadoop-yarn/hadoop-yarn-common/src/main/resources/yarn-default.xml",
    "hadoop-mapreduce-project/hadoop-mapreduce-client/hadoop-mapreduce-client-core/src/main/resources/mapred-default.xml",
]


def fetch_configs() -> None:
    """Add the *-default.xml files to the corpus and manifest (no tree API call needed)."""
    mpath = DEST / "manifest.json"
    manifest = json.loads(mpath.read_text())
    have = {f["path"] for f in manifest["files"]}
    for p in CONFIG_FILES:
        out = DEST / p
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(get(RAW.format(p)))
        if p not in have:
            manifest["files"].append({"path": p, "size": out.stat().st_size, "blob_sha": None})
    mpath.write_text(json.dumps(manifest, indent=1))
    print(f"config files: {len(CONFIG_FILES)} -> {DEST}")


def main() -> None:
    tree = json.loads(get(TREE))
    if tree.get("truncated"):
        raise SystemExit("tree listing truncated; cannot guarantee a complete corpus")
    files = [e for e in tree["tree"] if e["type"] == "blob" and "/src/site/" in e["path"]
             and e["path"].endswith((".md", ".md.vm"))]

    def fetch(e: dict) -> dict:
        out = DEST / e["path"]
        if not (out.exists() and out.stat().st_size == e["size"]):
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(get(RAW.format(e["path"])))
        return {"path": e["path"], "size": e["size"], "blob_sha": e["sha"]}

    with ThreadPoolExecutor(8) as ex:
        manifest = list(ex.map(fetch, files))
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "manifest.json").write_text(json.dumps({"repo": "apache/hadoop", "commit": SHA,
                                                    "licence": "Apache-2.0", "files": manifest}, indent=1))
    print(f"{len(manifest)} files, {sum(m['size'] for m in manifest):,} bytes -> {DEST}")


if __name__ == "__main__":
    import sys
    if "--configs-only" not in sys.argv:
        main()
    fetch_configs()

"""Download the Loghub datasets used by this project and verify their md5 checksums (from the Zenodo record).

Usage: .venv/Scripts/python.exe scripts/download_data.py [--dataset hadoop|hdfs|all]

Loghub licence: free for research or academic work; refer to https://github.com/logpai/loghub and cite
Zhu et al., "Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics", ISSRE 2023.
See docs/DATA_SOURCES.md.
"""
from __future__ import annotations

import argparse
import hashlib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZENODO = "https://zenodo.org/records/8196385/files/{}?download=1"
FILES = {
    "hadoop": ("Hadoop.zip", "34e28a9943704fd54933e2b455829fcc", ROOT / "data/raw/hadoop"),
    "hdfs": ("HDFS_v1.zip", "76a24b4d9a6164d543fb275f89773260", ROOT / "data/raw/hdfs_v1"),
}


def md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(name: str) -> None:
    fname, expected, dest = FILES[name]
    dest.mkdir(parents=True, exist_ok=True)
    zpath = dest / fname
    if not zpath.exists() or md5(zpath) != expected:
        print(f"downloading {fname} ...")
        urllib.request.urlretrieve(ZENODO.format(fname), zpath)
    got = md5(zpath)
    if got != expected:
        raise SystemExit(f"{fname}: md5 {got} != expected {expected}")
    with zipfile.ZipFile(zpath) as z:
        for m in z.namelist():  # refuse paths that escape the destination
            if not (dest / m).resolve().is_relative_to(dest.resolve()):
                raise SystemExit(f"unsafe path in archive: {m}")
        z.extractall(dest)
    print(f"{fname}: md5 ok, extracted to {dest}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=["hadoop", "hdfs", "all"], default="all")
    a = ap.parse_args()
    for n in (FILES if a.dataset == "all" else [a.dataset]):
        fetch(n)

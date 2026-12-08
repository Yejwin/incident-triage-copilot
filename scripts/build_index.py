"""Build BM25 and dense (FAISS) indexes over data/processed/corpus/passages.jsonl.

Usage: .venv/Scripts/python.exe scripts/build_index.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.retrieval.search import Retriever  # noqa: E402

if __name__ == "__main__":
    t = time.time()
    r = Retriever.load(ROOT / "data" / "processed" / "corpus")
    r.build()
    print(f"indexed {len(r.ids)} passages in {time.time() - t:.0f}s -> {r.index_dir}")

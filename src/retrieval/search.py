"""Hybrid retrieval: BM25 + dense (bge-small, FAISS) fused with reciprocal rank fusion, optional cross-encoder rerank.

Models are pinned to Hugging Face revisions (licences checked 2026-12-03, see docs/DATA_SOURCES.md):
  BAAI/bge-small-en-v1.5                 MIT
  cross-encoder/ms-marco-MiniLM-L6-v2    Apache-2.0
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from src.retrieval.corpus import index_text

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
EMBED_REV = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
RERANK_REV = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
RRF_K = 60

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9]+|\d+")
STOP = {"the", "and", "for", "are", "this", "that", "with", "from", "not", "but", "was", "can", "will", "has",
        "have", "its", "into", "when", "then", "than", "which", "you", "your", "all", "any", "use", "used", "using",
        "org", "apache", "hadoop", "java", "info"}


def tokenize(text: str) -> list[str]:
    """Lowercased word tokens; camelCase and dotted names are split; the original compound is kept too."""
    out = []
    for tok in _TOKEN.findall(text):
        parts = _CAMEL.sub(" ", tok).split()
        cand = [tok.lower()] + ([p.lower() for p in parts] if len(parts) > 1 else [])
        out.extend(t for t in cand if len(t) > 1 and t not in STOP)
    return out


@dataclass
class Hit:
    passage_id: str
    score: float
    rank: int


class Retriever:
    def __init__(self, passages: list[dict], index_dir: Path | None = None):
        self.passages = passages
        self.ids = [p["passage_id"] for p in passages]
        self.by_id = {p["passage_id"]: p for p in passages}
        self.index_dir = index_dir
        self._bm25 = None
        self._faiss = None
        self._embedder = None
        self._reranker = None

    # ---------------- build / load

    @classmethod
    def load(cls, corpus_dir: Path) -> "Retriever":
        passages = [json.loads(l) for l in (corpus_dir / "passages.jsonl").read_text(encoding="utf-8").splitlines()]
        return cls(passages, corpus_dir / "index")

    def build(self) -> None:
        import bm25s
        import faiss

        self.index_dir.mkdir(parents=True, exist_ok=True)
        texts = [index_text(p) for p in self.passages]
        bm = bm25s.BM25()
        bm.index([tokenize(t) for t in texts], show_progress=False)
        bm.save(str(self.index_dir / "bm25"))
        emb = self.embedder().encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=True)
        idx = faiss.IndexFlatIP(emb.shape[1])
        idx.add(np.asarray(emb, dtype="float32"))
        faiss.write_index(idx, str(self.index_dir / "dense.faiss"))
        (self.index_dir / "ids.json").write_text(json.dumps(self.ids))
        self._bm25, self._faiss = bm, idx

    def _check_ids(self) -> None:
        saved = json.loads((self.index_dir / "ids.json").read_text())
        if saved != self.ids:
            raise RuntimeError("index is stale: passage ids differ from passages.jsonl; rebuild the index")

    def bm25(self):
        if self._bm25 is None:
            import bm25s
            self._check_ids()
            self._bm25 = bm25s.BM25.load(str(self.index_dir / "bm25"))
        return self._bm25

    def dense(self):
        if self._faiss is None:
            import faiss
            self._check_ids()
            self._faiss = faiss.read_index(str(self.index_dir / "dense.faiss"))
        return self._faiss

    def embedder(self):
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer(EMBED_MODEL, revision=EMBED_REV, device="cpu")
        return self._embedder

    def reranker(self):
        if self._reranker is None:
            from sentence_transformers import CrossEncoder
            self._reranker = CrossEncoder(RERANK_MODEL, revision=RERANK_REV, device="cpu")
        return self._reranker

    # ---------------- search

    def search_bm25(self, query: str, k: int = 50) -> list[Hit]:
        toks = tokenize(query)
        if not toks:
            return []
        docs, scores = self.bm25().retrieve([toks], k=min(k, len(self.ids)), show_progress=False)
        return [Hit(self.ids[int(d)], float(s), r) for r, (d, s) in enumerate(zip(docs[0], scores[0])) if s > 0]

    def search_dense(self, query: str, k: int = 50) -> list[Hit]:
        q = self.embedder().encode([BGE_QUERY_PREFIX + query], normalize_embeddings=True)
        scores, docs = self.dense().search(np.asarray(q, dtype="float32"), min(k, len(self.ids)))
        return [Hit(self.ids[int(d)], float(s), r) for r, (d, s) in enumerate(zip(docs[0], scores[0])) if d >= 0]

    @staticmethod
    def rrf(*rankings: list[Hit], k: int = 50) -> list[Hit]:
        score: dict[str, float] = {}
        for hits in rankings:
            for h in hits:
                score[h.passage_id] = score.get(h.passage_id, 0.0) + 1.0 / (RRF_K + h.rank + 1)
        order = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
        return [Hit(pid, s, r) for r, (pid, s) in enumerate(order)]

    def search_hybrid(self, query: str, k: int = 50, depth: int = 100) -> list[Hit]:
        return self.rrf(self.search_bm25(query, depth), self.search_dense(query, depth), k=k)

    def rerank(self, query: str, hits: list[Hit], k: int = 10) -> list[Hit]:
        if not hits:
            return []
        pairs = [(query, index_text(self.by_id[h.passage_id])) for h in hits]
        scores = self.reranker().predict(pairs, show_progress_bar=False)
        order = sorted(zip(hits, scores), key=lambda x: (-float(x[1]), x[0].passage_id))[:k]
        return [Hit(h.passage_id, float(s), r) for r, (h, s) in enumerate(order)]

    def search(self, query: str, mode: str = "hybrid_rerank", k: int = 10, rerank_depth: int = 30) -> list[Hit]:
        if mode == "bm25":
            return self.search_bm25(query, k)
        if mode == "dense":
            return self.search_dense(query, k)
        if mode == "hybrid":
            return self.search_hybrid(query, k)
        if mode == "hybrid_rerank":
            return self.rerank(query, self.search_hybrid(query, rerank_depth), k)
        raise ValueError(mode)

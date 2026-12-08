"""Template mining with Drain3 (verified against drain3==0.9.11 source).

Leakage rule: templates are mined on DEV sessions only (fit). Test lines are matched to dev templates (assign);
a test line that matches nothing gets an "unseen" template id derived from its masked text. Template mining uses no
labels, but fitting on dev only keeps the test set fully untouched by any fitted state.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from drain3 import TemplateMiner
from drain3.masking import MaskingInstruction
from drain3.template_miner_config import TemplateMinerConfig

# Order matters: specific patterns first.
MASKS = [
    (r"blk_-?\d+", "BLK"),
    (r"hdfs://\S+", "URI"),
    (r"\b(?:app)?(?:attempt|container|application|job|task)_\w+", "HID"),
    (r"/?\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b", "IP"),
    # hostnames with a hyphen and at least one digit, e.g. msra-sa-41, MININT-FNANLI5
    (r"\b(?=[\w-]*\d)[A-Za-z]+(?:-[A-Za-z0-9]+)+\b", "HOST"),
    (r"\b0x[0-9a-fA-F]+\b", "HEX"),
    (r"(?:/[\w.\-]+){2,}", "PATH"),
]


def make_config(sim_th: float = 0.4, depth: int = 4, max_children: int = 100) -> TemplateMinerConfig:
    cfg = TemplateMinerConfig()
    cfg.drain_sim_th = sim_th
    cfg.drain_depth = depth
    cfg.drain_max_children = max_children
    cfg.masking_instructions = [MaskingInstruction(p, m) for p, m in MASKS]
    cfg.profiling_enabled = False
    return cfg


class TemplateStore:
    """Fit on dev messages, then assign template ids to any message."""

    def __init__(self, prefix: str, **drain_kwargs):
        self.prefix = prefix
        self.miner = TemplateMiner(config=make_config(**drain_kwargs))
        self._assign_cache: dict[str, str] = {}
        self.fitted = False

    def fit_one(self, message: str) -> str:
        """Add a dev message; returns its template id (Drain3 never merges clusters, so the id is final)."""
        r = self.miner.add_log_message(message)
        return f"{self.prefix}T{r['cluster_id']}"

    def finish_fit(self) -> None:
        self.fitted = True
        self._assign_cache.clear()

    def assign(self, message: str) -> str:
        """Match a message against fitted templates without changing them."""
        masked = self.miner.masker.mask(message)
        tid = self._assign_cache.get(masked)
        if tid is None:
            c = self.miner.drain.match(masked, full_search_strategy="fallback")
            if c is not None:
                tid = f"{self.prefix}T{c.cluster_id}"
            else:
                tid = f"{self.prefix}U{hashlib.sha1(masked.encode()).hexdigest()[:10]}"
            self._assign_cache[masked] = tid
        return tid

    def templates(self) -> dict[str, dict]:
        return {
            f"{self.prefix}T{c.cluster_id}": {"template": c.get_template(), "dev_count": c.size}
            for c in self.miner.drain.clusters
        }

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.templates(), indent=1), encoding="utf-8")

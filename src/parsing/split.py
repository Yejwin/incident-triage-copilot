"""Session-level stratified dev/test split. Never splits individual lines."""
from __future__ import annotations

import random
from collections import defaultdict


def stratified_split(session_labels: dict[str, str], dev_fraction: float, seed: int) -> dict[str, str]:
    """Return {session_id: "dev" | "test"}.

    Within each label, sessions are sorted (so the result does not depend on dict order), shuffled with a fixed
    seed, and the first round(n * dev_fraction) go to dev. Every label with >= 2 sessions gets at least one session
    on each side.
    """
    by_label: dict[str, list[str]] = defaultdict(list)
    for sid, lab in session_labels.items():
        by_label[lab].append(sid)
    rng = random.Random(seed)
    out: dict[str, str] = {}
    for lab in sorted(by_label):
        ids = sorted(by_label[lab])
        rng.shuffle(ids)
        k = round(len(ids) * dev_fraction)
        if len(ids) >= 2:
            k = min(max(k, 1), len(ids) - 1)
        for i, sid in enumerate(ids):
            out[sid] = "dev" if i < k else "test"
    return out

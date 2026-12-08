"""Bootstrap confidence intervals (percentile method, 1000 resamples, fixed seed)."""
from __future__ import annotations

from typing import Callable, Sequence

import numpy as np

N_BOOT = 1000
SEED = 42


def bootstrap_ci(values: Sequence[float], stat: Callable[[np.ndarray], float] = np.mean,
                 n_boot: int = N_BOOT, seed: int = SEED, alpha: float = 0.05) -> tuple[float, float, float]:
    """Return (point estimate, low, high) for stat over per-item values, resampling items with replacement."""
    x = np.asarray(values, dtype=float)
    if len(x) == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n_boot, len(x)))
    boots = np.array([stat(x[i]) for i in idx])
    lo, hi = np.percentile(boots, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(stat(x)), float(lo), float(hi)


def fmt_ci(est: float, lo: float, hi: float, pct: bool = True) -> str:
    if pct:
        return f"{100 * est:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}]"
    return f"{est:.3f} [{lo:.3f}, {hi:.3f}]"

"""Pure robust statistics for baselines and drift (FR-07, FR-08).

All thresholds/parameters come from config/signals.yaml (DEMO_DEFAULT — not
validated; calibrate in pilot). No I/O, no framework imports.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from statistics import fmean, median
from typing import Literal

# Baseline confidence by history length — DEMO_DEFAULT (mirrors config/signals.yaml).
MIN_HISTORY_FOR_MEDIUM = 8
MIN_HISTORY_FOR_HIGH = 16

# MAD scaling: robust sigma estimate ≈ 1.4826 * MAD for normal-ish data.
MAD_SCALE = 1.4826

# Robust z threshold for "deviated this window" — DEMO_DEFAULT.
DEVIATION_Z_THRESHOLD = 3.0

# CUSUM parameters — DEMO_DEFAULT.
CUSUM_DRIFT_K = 0.5  # allowance (in robust-sigma units)
CUSUM_DRIFT_H = 5.0  # decision threshold (in robust-sigma units)


def rolling_median_mad(series: Sequence[float], window: int) -> tuple[float, float]:
    """(median, MAD*scale) over the LAST `window` values (baseline estimate).

    Falls back to the full series when it is shorter than the window.
    """
    if not series:
        return 0.0, 0.0
    tail = list(series[-window:])
    med = median(tail)
    mad = median(abs(x - med) for x in tail)
    return med, mad * MAD_SCALE


def robust_z(value: float, center: float, scale: float) -> float:
    """Signed robust z-score; 0.0 when the scale is degenerate."""
    if scale <= 0:
        return 0.0
    return (value - center) / scale


def deviated(
    value: float, center: float, scale: float, threshold: float = DEVIATION_Z_THRESHOLD
) -> bool:
    """True when the value is far BELOW the person's own baseline (absence-like
    signals: participation drops, slips rise). One-sided: only the lower side
    counts for participation-style signals; callers invert for slip-style."""
    z = robust_z(value, center, scale)
    return z <= -threshold


def ewma(series: Sequence[float], alpha: float) -> list[float]:
    """Exponentially weighted moving average (FR-07 option)."""
    if not series:
        return []
    out = [series[0]]
    for x in series[1:]:
        out.append(alpha * x + (1 - alpha) * out[-1])
    return out


def cusum(
    series: Sequence[float],
    center: float,
    scale: float,
    k: float = CUSUM_DRIFT_K,
    h: float = CUSUM_DRIFT_H,
    direction: Literal["down", "up"] = "down",
) -> tuple[bool, float]:
    """One-sided CUSUM drift detector (FR-08 gradual drift).

    Returns (drifting, max_cusum). Low-side drift for direction="down"
    (participation fading), high-side for "up" (slips accumulating).
    """
    if not series or scale <= 0:
        return False, 0.0
    s = 0.0
    s_max = 0.0
    for x in series:
        z = robust_z(x, center, scale)
        if direction == "down":
            s = max(0.0, s + (-z - k))
        else:
            s = max(0.0, s + (z - k))
        s_max = max(s_max, s)
    return s_max >= h, s_max


def confidence_for(history_len: int) -> Literal["low", "medium", "high"]:
    """Baseline confidence by amount of history (AT-F2-03)."""
    if history_len >= MIN_HISTORY_FOR_HIGH:
        return "high"
    if history_len >= MIN_HISTORY_FOR_MEDIUM:
        return "medium"
    return "low"


def mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return fmean(values)


def is_finite(value: float) -> bool:
    return math.isfinite(value)

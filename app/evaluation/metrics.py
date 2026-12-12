from __future__ import annotations

import math
from typing import Any


def mean(values: list[float | int]) -> float | None:
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None
    return sum(vals) / len(vals)


def median(values: list[float | int]) -> float | None:
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return None
    mid = len(vals) // 2
    if len(vals) % 2 == 1:
        return vals[mid]
    return (vals[mid - 1] + vals[mid]) / 2


def percentile(values: list[float | int], p: float) -> float | None:
    vals = sorted(float(v) for v in values if v is not None)
    if not vals:
        return None
    if p <= 0:
        return vals[0]
    if p >= 100:
        return vals[-1]
    k = (len(vals) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return vals[int(k)]
    return vals[f] + (vals[c] - vals[f]) * (k - f)


def rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def summarize_latencies(ms_values: list[int | float]) -> dict[str, Any]:
    vals = [float(v) for v in ms_values if v is not None]
    return {
        "count": len(vals),
        "avg_ms": round(mean(vals), 2) if vals else None,
        "median_ms": round(median(vals), 2) if vals else None,
        "p95_ms": round(percentile(vals, 95), 2) if vals else None,
        "min_ms": round(min(vals), 2) if vals else None,
        "max_ms": round(max(vals), 2) if vals else None,
    }

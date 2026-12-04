"""Règles métier : KPI et distributions calculés sur une liste de véhicules."""
from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

CRITICAL_THRESHOLD = 20.0

BATTERY_BUCKETS = [(0, 10), (10, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 80), (80, 90), (90, 100)]
RANGE_BUCKETS_KM = [(0, 10), (10, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70), (70, 80), (80, 90), (90, None)]


def _avg(values: Iterable[float | None]) -> float | None:
    numbers = [v for v in values if v is not None]
    return round(sum(numbers) / len(numbers), 1) if numbers else None


def compute_kpis(vehicles: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "total": len(vehicles),
        "available": sum(1 for v in vehicles if v.get("is_available")),
        "avg_battery": _avg(v.get("battery_pct") for v in vehicles),
        "critical": sum(1 for v in vehicles if v.get("battery_level") == "critical"),
        "low": sum(1 for v in vehicles if v.get("battery_level") == "low"),
        "disabled": sum(1 for v in vehicles if v.get("is_disabled")),
        "reserved": sum(1 for v in vehicles if v.get("is_reserved")),
        "avg_range_km": _avg(v.get("range_km") for v in vehicles),
    }


def _bucket_label(low: float, high: float | None, unit: str) -> str:
    return f"{low}+{unit}" if high is None else f"{low}-{high}{unit}"


def histogram(values: list[float | None], buckets: list[tuple[float, float | None]], unit: str) -> list[dict[str, Any]]:
    """Histogramme à classes [low, high[ ; la dernière classe inclut sa borne haute."""
    counts = [0] * len(buckets)
    for value in values:
        if value is None:
            continue
        for index, (low, high) in enumerate(buckets):
            last = index == len(buckets) - 1
            if value >= low and (high is None or value < high or (last and value == high)):
                counts[index] += 1
                break
    return [
        {"bucket": _bucket_label(low, high, unit), "min": low, "max": high, "count": count}
        for (low, high), count in zip(buckets, counts)
    ]


def distributions(vehicles: list[dict[str, Any]]) -> dict[str, Any]:
    status = Counter(v.get("status", "unknown") for v in vehicles)
    levels = Counter(v.get("battery_level", "unknown") for v in vehicles)
    types = Counter(v.get("vehicle_type_id", "unknown") for v in vehicles)
    return {
        "battery": histogram([v.get("battery_pct") for v in vehicles], BATTERY_BUCKETS, "%"),
        "range": histogram([v.get("range_km") for v in vehicles], RANGE_BUCKETS_KM, "km"),
        "status": [{"status": k, "count": status.get(k, 0)} for k in ("available", "reserved", "disabled")],
        "battery_level": [{"level": k, "count": levels.get(k, 0)} for k in ("critical", "low", "ok", "unknown")],
        "vehicle_type": [{"vehicle_type": k, "count": c} for k, c in types.most_common()],
    }

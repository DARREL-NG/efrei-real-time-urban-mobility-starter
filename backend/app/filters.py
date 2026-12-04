"""Filtres communs aux endpoints véhicules/KPI et leur traduction en SQL paramétré."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from fastapi import HTTPException, Query


class BatteryLevel(str, Enum):
    critical = "critical"
    low = "low"
    ok = "ok"
    unknown = "unknown"


class Status(str, Enum):
    available = "available"
    reserved = "reserved"
    disabled = "disabled"


@dataclass(frozen=True)
class VehicleFilters:
    min_battery: float | None = None
    max_battery: float | None = None
    min_range_km: float | None = None
    max_range_km: float | None = None
    available: bool | None = None
    vehicle_type: str | None = None
    battery_level: BatteryLevel | None = None
    status: Status | None = None

    def to_sql(self) -> tuple[str, dict[str, Any]]:
        """Retourne (clause WHERE, paramètres). Les valeurs ne sont jamais concaténées au SQL."""
        clauses: list[str] = []
        params: dict[str, Any] = {}
        mapping = [
            ("min_battery", "battery_pct >= %(min_battery)s"),
            ("max_battery", "battery_pct <= %(max_battery)s"),
            ("min_range_km", "range_km >= %(min_range_km)s"),
            ("max_range_km", "range_km <= %(max_range_km)s"),
            ("available", "is_available = %(available)s"),
            ("vehicle_type", "vehicle_type_id = %(vehicle_type)s"),
            ("battery_level", "battery_level = %(battery_level)s"),
            ("status", "status = %(status)s"),
        ]
        for name, clause in mapping:
            value = getattr(self, name)
            if value is None:
                continue
            clauses.append(clause)
            params[name] = value.value if isinstance(value, Enum) else value
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return where, params

    def matches(self, vehicle: dict[str, Any]) -> bool:
        """Équivalent Python de `to_sql` (utilisé par le dépôt mémoire des tests)."""
        def between(value, low, high) -> bool:
            if low is None and high is None:
                return True
            if value is None:
                return False
            return (low is None or value >= low) and (high is None or value <= high)

        return (
            between(vehicle.get("battery_pct"), self.min_battery, self.max_battery)
            and between(vehicle.get("range_km"), self.min_range_km, self.max_range_km)
            and (self.available is None or vehicle.get("is_available") == self.available)
            and (self.vehicle_type is None or vehicle.get("vehicle_type_id") == self.vehicle_type)
            and (self.battery_level is None or vehicle.get("battery_level") == self.battery_level.value)
            and (self.status is None or vehicle.get("status") == self.status.value)
        )


def vehicle_filters(
    min_battery: float | None = Query(None, ge=0, le=100, description="Batterie minimale (%)"),
    max_battery: float | None = Query(None, ge=0, le=100, description="Batterie maximale (%) — ex. 19.99 pour les critiques"),
    min_range_km: float | None = Query(None, ge=0, description="Autonomie minimale (km)"),
    max_range_km: float | None = Query(None, ge=0, description="Autonomie maximale (km)"),
    available: bool | None = Query(None, description="Disponibilité estimée (ni désactivé, ni réservé)"),
    vehicle_type: str | None = Query(None, max_length=64, description="Type de véhicule (vehicle_type_id)"),
    battery_level: BatteryLevel | None = Query(None, description="critical (<20), low (20-40), ok (>=40)"),
    status: Status | None = Query(None, description="Statut du véhicule"),
) -> VehicleFilters:
    if min_battery is not None and max_battery is not None and min_battery > max_battery:
        raise HTTPException(status_code=422, detail="min_battery doit être <= max_battery")
    if min_range_km is not None and max_range_km is not None and min_range_km > max_range_km:
        raise HTTPException(status_code=422, detail="min_range_km doit être <= max_range_km")
    return VehicleFilters(min_battery, max_battery, min_range_km, max_range_km, available,
                          vehicle_type, battery_level, status)

"""Transformation : nettoyage, validation et normalisation des données brutes.

Règles appliquées (documentées dans docs/DATA.md) :
- `bike_id` obligatoire, doublons supprimés (on garde la remontée la plus récente) ;
- coordonnées numériques et comprises dans l'emprise Île-de-France ;
- batterie : `current_fuel_percent` (GBFS, fraction 0..1) convertie en pourcentage ;
  une valeur hors bornes devient nulle (le véhicule est conservé) ;
- autonomie : `current_range_meters / 1000` -> kilomètres, négatif -> nul ;
- `last_reported` (epoch s) -> datetime UTC, valeurs futures (> +1 h) rejetées ;
- disponibilité estimée = non désactivé ET non réservé (règle métier simplifiée,
  pas une garantie de disponibilité commerciale).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

# Emprise large Île-de-France : les véhicules Dott peuvent sortir de Paris intra-muros.
LAT_MIN, LAT_MAX = 48.60, 49.10
LON_MIN, LON_MAX = 1.90, 2.80

CRITICAL_THRESHOLD = 20.0
LOW_THRESHOLD = 40.0

VEHICLE_COLUMNS = [
    "bike_id", "vehicle_type_id", "lat", "lon", "battery_pct", "range_km",
    "is_disabled", "is_reserved", "is_available", "battery_level", "status",
    "last_reported", "snapshot_ts",
]


@dataclass
class QualityReport:
    raw_count: int = 0
    valid_count: int = 0
    missing_id: int = 0
    duplicates: int = 0
    invalid_coordinates: int = 0
    invalid_battery: int = 0
    invalid_range: int = 0
    invalid_last_reported: int = 0
    issues: list[str] = field(default_factory=list)

    @property
    def rejected_count(self) -> int:
        return self.raw_count - self.valid_count

    def as_dict(self) -> dict[str, int]:
        return {
            "raw_count": self.raw_count,
            "valid_count": self.valid_count,
            "rejected_count": self.rejected_count,
            "missing_id": self.missing_id,
            "duplicates": self.duplicates,
            "invalid_coordinates": self.invalid_coordinates,
            "invalid_battery": self.invalid_battery,
            "invalid_range": self.invalid_range,
            "invalid_last_reported": self.invalid_last_reported,
        }


def battery_level(battery_pct: float | None) -> str:
    """Catégorie d'affichage : critical (< 20), low (20..<40), ok (>= 40), unknown."""
    if battery_pct is None or pd.isna(battery_pct):
        return "unknown"
    if battery_pct < CRITICAL_THRESHOLD:
        return "critical"
    if battery_pct < LOW_THRESHOLD:
        return "low"
    return "ok"


def vehicle_status(is_disabled: bool, is_reserved: bool) -> str:
    """Statut unique : disabled prime sur reserved, sinon available."""
    if is_disabled:
        return "disabled"
    if is_reserved:
        return "reserved"
    return "available"


def normalize_battery(value: Any) -> float | None:
    """Convertit `current_fuel_percent` en pourcentage [0, 100].

    La spécification GBFS 2.3 définit une fraction 0..1 : 0.81 -> 81 %.
    Une valeur entre 1 et 100 est tolérée comme déjà exprimée en pourcentage.
    """
    number = pd.to_numeric(value, errors="coerce")
    if pd.isna(number) or number < 0 or number > 100:
        return None
    pct = number * 100 if number <= 1 else number
    return round(float(pct), 1)


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not pd.isna(value):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "y"}
    return False


def normalize_vehicles(
    raw: list[dict[str, Any]],
    snapshot_ts: datetime,
    now: datetime | None = None,
) -> tuple[pd.DataFrame, QualityReport]:
    """Nettoie la liste brute `free_bike_status` et retourne (DataFrame, rapport qualité)."""
    report = QualityReport(raw_count=len(raw))
    if not raw:
        return pd.DataFrame(columns=VEHICLE_COLUMNS), report

    now = now or datetime.now(timezone.utc)
    df = pd.DataFrame([r for r in raw if isinstance(r, dict)])
    for column in ("bike_id", "vehicle_type_id", "lat", "lon", "current_fuel_percent",
                   "current_range_meters", "is_disabled", "is_reserved", "last_reported"):
        if column not in df.columns:
            df[column] = None

    # Identifiant obligatoire
    df["bike_id"] = df["bike_id"].astype("string").str.strip()
    missing_id = df["bike_id"].isna() | (df["bike_id"] == "")
    report.missing_id = int(missing_id.sum())
    df = df[~missing_id].copy()

    # Dates de remontée
    reported = pd.to_numeric(df["last_reported"], errors="coerce")
    df["last_reported"] = pd.to_datetime(reported, unit="s", utc=True, errors="coerce")
    future = df["last_reported"] > (now + timedelta(hours=1))
    invalid_date = df["last_reported"].isna() | future
    report.invalid_last_reported = int(invalid_date.sum())
    df.loc[invalid_date, "last_reported"] = pd.NaT

    # Doublons : on conserve la remontée la plus récente
    before = len(df)
    df = df.sort_values("last_reported", ascending=False, na_position="last")
    df = df.drop_duplicates(subset="bike_id", keep="first")
    report.duplicates = before - len(df)

    # Coordonnées
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    valid_coords = df["lat"].between(LAT_MIN, LAT_MAX) & df["lon"].between(LON_MIN, LON_MAX)
    report.invalid_coordinates = int((~valid_coords).sum())
    df = df[valid_coords].copy()

    # Batterie et autonomie (valeurs invalides -> nulles, véhicule conservé)
    df["battery_pct"] = df["current_fuel_percent"].map(normalize_battery)
    report.invalid_battery = int((df["battery_pct"].isna() & df["current_fuel_percent"].notna()).sum())
    range_m = pd.to_numeric(df["current_range_meters"], errors="coerce")
    bad_range = range_m < 0
    report.invalid_range = int(bad_range.sum())
    df["range_km"] = (range_m.mask(bad_range) / 1000).round(2)

    # Statuts
    df["is_disabled"] = df["is_disabled"].map(_to_bool)
    df["is_reserved"] = df["is_reserved"].map(_to_bool)
    df["is_available"] = ~df["is_disabled"] & ~df["is_reserved"]
    df["status"] = [vehicle_status(d, r) for d, r in zip(df["is_disabled"], df["is_reserved"])]
    df["battery_level"] = df["battery_pct"].map(battery_level)

    df["vehicle_type_id"] = df["vehicle_type_id"].fillna("unknown").astype(str)
    df["snapshot_ts"] = snapshot_ts

    df = df[VEHICLE_COLUMNS].reset_index(drop=True)
    df["battery_pct"] = df["battery_pct"].astype("float64")
    report.valid_count = len(df)
    return df, report


def normalize_weather(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Extrait les mesures utiles d'une réponse Open-Meteo (valeurs absentes -> None)."""
    empty = {"observed_at": None, "temperature_c": None, "humidity_pct": None,
             "precipitation_mm": None, "wind_speed_kmh": None}
    if not payload or not isinstance(payload.get("current"), dict):
        return empty
    current = payload["current"]

    def num(key: str) -> float | None:
        value = pd.to_numeric(current.get(key), errors="coerce")
        return None if pd.isna(value) else float(value)

    observed = pd.to_datetime(current.get("time"), errors="coerce")
    if not pd.isna(observed) and observed.tzinfo is None:
        observed = observed.tz_localize("Europe/Paris")
    humidity = num("relative_humidity_2m")
    if humidity is not None and not 0 <= humidity <= 100:
        humidity = None
    precipitation = num("precipitation")
    if precipitation is not None and precipitation < 0:
        precipitation = None
    return {
        "observed_at": None if pd.isna(observed) else observed.to_pydatetime(),
        "temperature_c": num("temperature_2m"),
        "humidity_pct": humidity,
        "precipitation_mm": precipitation,
        "wind_speed_kmh": num("wind_speed_10m"),
    }


def _mean(series: pd.Series) -> float | None:
    value = series.mean()
    return None if pd.isna(value) else round(float(value), 2)


def compute_fleet_stats(df: pd.DataFrame, weather: dict[str, Any], snapshot_ts: datetime) -> dict[str, Any]:
    """Agrégats d'un snapshot (alimentent les séries temporelles du dashboard)."""
    return {
        "snapshot_ts": snapshot_ts,
        "total": int(len(df)),
        "available": int(df["is_available"].sum()) if len(df) else 0,
        "disabled": int(df["is_disabled"].sum()) if len(df) else 0,
        "reserved": int(df["is_reserved"].sum()) if len(df) else 0,
        "critical": int((df["battery_level"] == "critical").sum()) if len(df) else 0,
        "low": int((df["battery_level"] == "low").sum()) if len(df) else 0,
        "avg_battery": _mean(df["battery_pct"]) if len(df) else None,
        "avg_range_km": _mean(df["range_km"]) if len(df) else None,
        "temperature_c": weather.get("temperature_c"),
        "humidity_pct": weather.get("humidity_pct"),
        "precipitation_mm": weather.get("precipitation_mm"),
        "wind_speed_kmh": weather.get("wind_speed_kmh"),
    }


def dataframe_to_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Convertit le DataFrame en dicts Python natifs (NaN/NaT -> None) pour les drivers SQL/CQL."""
    records = []
    for row in df.to_dict(orient="records"):
        clean = {}
        for key, value in row.items():
            if value is None or (not isinstance(value, (list, dict, str)) and pd.isna(value)):
                clean[key] = None
            elif isinstance(value, pd.Timestamp):
                clean[key] = value.to_pydatetime()
            elif hasattr(value, "item"):
                clean[key] = value.item()
            else:
                clean[key] = value
        records.append(clean)
    return records

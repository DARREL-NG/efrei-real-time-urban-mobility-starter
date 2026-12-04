"""Modèles de réponse (documentés automatiquement dans OpenAPI / Swagger)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class Vehicle(BaseModel):
    bike_id: str
    vehicle_type_id: str
    lat: float
    lon: float
    battery_pct: float | None = Field(None, description="Batterie en % (0-100)")
    range_km: float | None = Field(None, description="Autonomie estimée en km")
    is_disabled: bool
    is_reserved: bool
    is_available: bool = Field(description="Estimation : ni désactivé, ni réservé")
    battery_level: str = Field(description="critical (<20 %), low (20-40 %), ok (>=40 %), unknown")
    status: str
    last_reported: datetime | None = None
    snapshot_ts: datetime


class VehicleList(BaseModel):
    count: int
    total_matching: int
    items: list[Vehicle]


class Kpis(BaseModel):
    total: int
    available: int
    avg_battery: float | None
    critical: int
    low: int
    disabled: int
    reserved: int
    avg_range_km: float | None
    snapshot_ts: datetime | None = None


class HistogramBucket(BaseModel):
    bucket: str
    min: float
    max: float | None
    count: int


class Distributions(BaseModel):
    battery: list[HistogramBucket]
    range: list[HistogramBucket]
    status: list[dict]
    battery_level: list[dict]
    vehicle_type: list[dict]


class StatsPoint(BaseModel):
    snapshot_ts: datetime
    total: int
    available: int
    disabled: int
    reserved: int
    critical: int
    low: int
    avg_battery: float | None
    avg_range_km: float | None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    precipitation_mm: float | None = None
    wind_speed_kmh: float | None = None


class Timeseries(BaseModel):
    hours: int
    points: list[StatsPoint]


class Weather(BaseModel):
    snapshot_ts: datetime
    temperature_c: float | None
    humidity_pct: float | None
    precipitation_mm: float | None
    wind_speed_kmh: float | None


class IngestionStatus(BaseModel):
    snapshot_ts: datetime
    status: str
    raw_count: int
    valid_count: int
    rejected_count: int
    duration_ms: int | None
    weather_ok: bool
    cassandra_ok: bool
    error: str | None = None
    last_success_ts: datetime | None = None


class HistoryPoint(BaseModel):
    snapshot_ts: datetime
    lat: float | None
    lon: float | None
    battery_pct: float | None
    range_km: float | None
    status: str | None


class VehicleHistory(BaseModel):
    bike_id: str
    points: list[HistoryPoint]


class Health(BaseModel):
    status: str = Field(description="ok | degraded | down")
    postgres: str
    cassandra: str
    last_ingestion: datetime | None = None
    version: str

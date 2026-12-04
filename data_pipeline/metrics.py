"""Métriques Prometheus du pipeline (exposées sur METRICS_PORT, défaut 8001)."""
from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

RUNS = Counter("etl_runs_total", "Exécutions du pipeline ETL", ["status"])
DURATION = Histogram(
    "etl_run_duration_seconds", "Durée d'une exécution ETL",
    buckets=(1, 2, 5, 10, 20, 30, 60, 120, 300),
)
LAST_SUCCESS = Gauge("etl_last_success_timestamp_seconds", "Horodatage (epoch) du dernier snapshot chargé")
VEHICLES = Gauge("etl_vehicles", "Véhicules du dernier snapshot", ["kind"])
CASSANDRA_UP = Gauge("etl_cassandra_write_ok", "1 si la dernière historisation Cassandra a réussi")
WEATHER_UP = Gauge("etl_weather_ok", "1 si la dernière collecte météo a réussi")


def observe(result) -> None:
    RUNS.labels(status=result.status).inc()
    DURATION.observe(result.duration_ms / 1000)
    CASSANDRA_UP.set(1 if result.cassandra_ok else 0)
    WEATHER_UP.set(1 if result.weather_ok else 0)
    if result.status == "failed":
        return
    LAST_SUCCESS.set(result.snapshot_ts.timestamp())
    VEHICLES.labels(kind="raw").set(result.quality.get("raw_count", 0))
    VEHICLES.labels(kind="valid").set(result.quality.get("valid_count", 0))
    VEHICLES.labels(kind="rejected").set(result.quality.get("rejected_count", 0))
    if result.stats:
        for kind in ("available", "critical", "disabled", "reserved"):
            VEHICLES.labels(kind=kind).set(result.stats[kind])

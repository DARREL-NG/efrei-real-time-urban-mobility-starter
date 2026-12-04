"""Orchestration d'une exécution ETL : extraction -> transformation -> chargement."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from data_pipeline import transform
from data_pipeline.extract import ExtractionError

logger = logging.getLogger(__name__)


@dataclass
class RunResult:
    snapshot_ts: datetime
    status: str
    quality: dict[str, int]
    stats: dict[str, Any] | None
    duration_ms: int
    weather_ok: bool
    cassandra_ok: bool
    error: str | None = None

    def as_run_record(self) -> dict[str, Any]:
        return {
            "snapshot_ts": self.snapshot_ts,
            "status": self.status,
            "raw_count": self.quality.get("raw_count", 0),
            "valid_count": self.quality.get("valid_count", 0),
            "rejected_count": self.quality.get("rejected_count", 0),
            "duration_ms": self.duration_ms,
            "weather_ok": self.weather_ok,
            "cassandra_ok": self.cassandra_ok,
            "error": self.error,
        }


@dataclass
class Sources:
    """Fonctions d'extraction injectées (facilite les tests)."""

    vehicles: Callable[[], list[dict[str, Any]]]
    weather: Callable[[], dict[str, Any] | None]
    vehicle_types: Callable[[], dict[str, dict[str, Any]]] = dict


class ETLPipeline:
    def __init__(self, sources: Sources, postgres, cassandra=None, clock: Callable[[], datetime] | None = None):
        self.sources = sources
        self.postgres = postgres
        self.cassandra = cassandra
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def run_once(self) -> RunResult:
        started = time.perf_counter()
        snapshot_ts = self.clock().replace(microsecond=0)
        quality: dict[str, int] = {}
        try:
            raw_vehicles = self.sources.vehicles()
        except ExtractionError as exc:
            result = self._result(snapshot_ts, "failed", quality, None, started, False, False, str(exc))
            self._record(result)
            return result

        weather_payload = self.sources.weather()
        vehicle_types = self.sources.vehicle_types()

        df, report = transform.normalize_vehicles(raw_vehicles, snapshot_ts)
        quality = report.as_dict()
        weather = transform.normalize_weather(weather_payload)
        stats = transform.compute_fleet_stats(df, weather, snapshot_ts)
        records = transform.dataframe_to_records(df)

        try:
            self.postgres.load_snapshot(records, stats, vehicle_types)
        except Exception as exc:  # erreur de base : l'exécution est marquée en échec
            logger.exception("Échec du chargement PostgreSQL")
            result = self._result(snapshot_ts, "failed", quality, stats, started,
                                  weather_payload is not None, False, f"postgres: {exc}")
            self._record(result)
            return result

        cassandra_ok = self._load_cassandra(records, stats)
        weather_ok = weather_payload is not None
        status = "success" if (cassandra_ok and weather_ok) else "partial"
        result = self._result(snapshot_ts, status, quality, stats, started, weather_ok, cassandra_ok)
        self._record(result)
        logger.info(
            "Snapshot %s : %s, %d véhicules valides / %d bruts, %d critiques",
            snapshot_ts.isoformat(), status, quality["valid_count"], quality["raw_count"], stats["critical"],
        )
        return result

    def _load_cassandra(self, records: list[dict[str, Any]], stats: dict[str, Any]) -> bool:
        if self.cassandra is None:
            return False
        try:
            failures = self.cassandra.load_snapshot(records, stats)
        except Exception:  # l'historique est best-effort : l'état courant reste servi
            logger.exception("Échec de l'historisation Cassandra")
            return False
        return failures == 0

    def _record(self, result: RunResult) -> None:
        try:
            self.postgres.record_run(result.as_run_record())
        except Exception:
            logger.exception("Impossible d'enregistrer le journal d'ingestion")

    @staticmethod
    def _result(snapshot_ts, status, quality, stats, started, weather_ok, cassandra_ok, error=None) -> RunResult:
        return RunResult(
            snapshot_ts=snapshot_ts, status=status, quality=quality, stats=stats,
            duration_ms=int((time.perf_counter() - started) * 1000),
            weather_ok=weather_ok, cassandra_ok=cassandra_ok, error=error,
        )

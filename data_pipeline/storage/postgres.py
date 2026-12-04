"""Chargement PostgreSQL : état courant, référentiel, agrégats et journal d'ingestion."""
from __future__ import annotations

from typing import Any, Callable

from data_pipeline.storage import read_ddl, split_statements

UPSERT_VEHICLE = """
INSERT INTO vehicles_current (
    bike_id, vehicle_type_id, lat, lon, battery_pct, range_km, is_disabled, is_reserved,
    is_available, battery_level, status, last_reported, snapshot_ts, updated_at)
VALUES (%(bike_id)s, %(vehicle_type_id)s, %(lat)s, %(lon)s, %(battery_pct)s, %(range_km)s,
    %(is_disabled)s, %(is_reserved)s, %(is_available)s, %(battery_level)s, %(status)s,
    %(last_reported)s, %(snapshot_ts)s, now())
ON CONFLICT (bike_id) DO UPDATE SET
    vehicle_type_id = EXCLUDED.vehicle_type_id, lat = EXCLUDED.lat, lon = EXCLUDED.lon,
    battery_pct = EXCLUDED.battery_pct, range_km = EXCLUDED.range_km,
    is_disabled = EXCLUDED.is_disabled, is_reserved = EXCLUDED.is_reserved,
    is_available = EXCLUDED.is_available, battery_level = EXCLUDED.battery_level,
    status = EXCLUDED.status, last_reported = EXCLUDED.last_reported,
    snapshot_ts = EXCLUDED.snapshot_ts, updated_at = now()
"""

# Les véhicules absents du dernier flux (loués, retirés) sortent de l'état courant ;
# leur historique reste disponible dans Cassandra.
DELETE_STALE = "DELETE FROM vehicles_current WHERE snapshot_ts < %(snapshot_ts)s"

UPSERT_STATS = """
INSERT INTO fleet_stats (snapshot_ts, total, available, disabled, reserved, critical, low,
    avg_battery, avg_range_km, temperature_c, humidity_pct, precipitation_mm, wind_speed_kmh)
VALUES (%(snapshot_ts)s, %(total)s, %(available)s, %(disabled)s, %(reserved)s, %(critical)s,
    %(low)s, %(avg_battery)s, %(avg_range_km)s, %(temperature_c)s, %(humidity_pct)s,
    %(precipitation_mm)s, %(wind_speed_kmh)s)
ON CONFLICT (snapshot_ts) DO NOTHING
"""

UPSERT_TYPE = """
INSERT INTO vehicle_types (vehicle_type_id, form_factor, propulsion_type, max_range_km, updated_at)
VALUES (%(vehicle_type_id)s, %(form_factor)s, %(propulsion_type)s, %(max_range_km)s, now())
ON CONFLICT (vehicle_type_id) DO UPDATE SET form_factor = EXCLUDED.form_factor,
    propulsion_type = EXCLUDED.propulsion_type, max_range_km = EXCLUDED.max_range_km, updated_at = now()
"""

INSERT_RUN = """
INSERT INTO ingestion_runs (snapshot_ts, status, raw_count, valid_count, rejected_count,
    duration_ms, weather_ok, cassandra_ok, error)
VALUES (%(snapshot_ts)s, %(status)s, %(raw_count)s, %(valid_count)s, %(rejected_count)s,
    %(duration_ms)s, %(weather_ok)s, %(cassandra_ok)s, %(error)s)
"""


def _default_connect(dsn: str):  # pragma: no cover - nécessite une base réelle
    import psycopg

    return psycopg.connect(dsn, connect_timeout=10)


class PostgresLoader:
    """Écrit un snapshot dans PostgreSQL de façon transactionnelle."""

    def __init__(self, dsn: str, connect: Callable[[str], Any] | None = None):
        self._dsn = dsn
        self._connect = connect or _default_connect

    def ensure_schema(self) -> None:
        with self._connect(self._dsn) as conn, conn.cursor() as cur:
            for statement in split_statements(read_ddl("postgres/schema.sql")):
                cur.execute(statement)

    def load_snapshot(
        self,
        vehicles: list[dict[str, Any]],
        stats: dict[str, Any],
        vehicle_types: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        """Remplace l'état courant et ajoute les agrégats dans une seule transaction."""
        with self._connect(self._dsn) as conn, conn.cursor() as cur:
            if vehicle_types:
                cur.executemany(UPSERT_TYPE, [_type_row(t) for t in vehicle_types.values()])
            if vehicles:
                cur.executemany(UPSERT_VEHICLE, vehicles)
                cur.execute(DELETE_STALE, {"snapshot_ts": stats["snapshot_ts"]})
            cur.execute(UPSERT_STATS, stats)

    def record_run(self, run: dict[str, Any]) -> None:
        with self._connect(self._dsn) as conn, conn.cursor() as cur:
            cur.execute(INSERT_RUN, run)


def _type_row(vehicle_type: dict[str, Any]) -> dict[str, Any]:
    max_range = vehicle_type.get("max_range_meters")
    return {
        "vehicle_type_id": str(vehicle_type["vehicle_type_id"]),
        "form_factor": vehicle_type.get("form_factor"),
        "propulsion_type": vehicle_type.get("propulsion_type"),
        "max_range_km": round(float(max_range) / 1000, 2) if isinstance(max_range, (int, float)) else None,
    }

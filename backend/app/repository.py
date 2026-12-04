"""Accès aux données : PostgreSQL (état courant, agrégats) et Cassandra (historique)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Protocol

from backend.app.filters import VehicleFilters

VEHICLE_COLUMNS = (
    "bike_id, vehicle_type_id, lat, lon, battery_pct, range_km, is_disabled, is_reserved, "
    "is_available, battery_level, status, last_reported, snapshot_ts"
)
STATS_COLUMNS = (
    "snapshot_ts, total, available, disabled, reserved, critical, low, avg_battery, avg_range_km, "
    "temperature_c, humidity_pct, precipitation_mm, wind_speed_kmh"
)


class Repository(Protocol):
    def ping(self) -> bool: ...
    def list_vehicles(self, filters: VehicleFilters, limit: int | None = None) -> list[dict[str, Any]]: ...
    def get_vehicle(self, bike_id: str) -> dict[str, Any] | None: ...
    def vehicle_types(self) -> list[dict[str, Any]]: ...
    def timeseries(self, since: datetime) -> list[dict[str, Any]]: ...
    def latest_stats(self) -> dict[str, Any] | None: ...
    def latest_run(self) -> dict[str, Any] | None: ...


class History(Protocol):
    def ping(self) -> bool: ...
    def vehicle_history(self, bike_id: str, limit: int) -> list[dict[str, Any]]: ...


class PostgresRepository:
    """Implémentation PostgreSQL (psycopg 3, pool de connexions)."""

    def __init__(self, pool: Any):
        self.pool = pool

    def _fetch(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        from psycopg.rows import dict_row

        with self.pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params or {})
            return list(cur.fetchall())

    def ping(self) -> bool:
        try:
            return self._fetch("SELECT 1 AS ok")[0]["ok"] == 1
        except Exception:
            return False

    def list_vehicles(self, filters: VehicleFilters, limit: int | None = None) -> list[dict[str, Any]]:
        where, params = filters.to_sql()
        sql = f"SELECT {VEHICLE_COLUMNS} FROM vehicles_current {where} ORDER BY battery_pct ASC NULLS LAST, bike_id"
        if limit is not None:
            sql += " LIMIT %(limit)s"
            params["limit"] = limit
        return self._fetch(sql, params)

    def get_vehicle(self, bike_id: str) -> dict[str, Any] | None:
        rows = self._fetch(f"SELECT {VEHICLE_COLUMNS} FROM vehicles_current WHERE bike_id = %(id)s", {"id": bike_id})
        return rows[0] if rows else None

    def vehicle_types(self) -> list[dict[str, Any]]:
        return self._fetch(
            "SELECT v.vehicle_type_id, t.form_factor, t.propulsion_type, t.max_range_km, count(*) AS count "
            "FROM vehicles_current v LEFT JOIN vehicle_types t USING (vehicle_type_id) "
            "GROUP BY v.vehicle_type_id, t.form_factor, t.propulsion_type, t.max_range_km ORDER BY count DESC"
        )

    def timeseries(self, since: datetime) -> list[dict[str, Any]]:
        return self._fetch(
            f"SELECT {STATS_COLUMNS} FROM fleet_stats WHERE snapshot_ts >= %(since)s ORDER BY snapshot_ts",
            {"since": since},
        )

    def latest_stats(self) -> dict[str, Any] | None:
        rows = self._fetch(f"SELECT {STATS_COLUMNS} FROM fleet_stats ORDER BY snapshot_ts DESC LIMIT 1")
        return rows[0] if rows else None

    def latest_run(self) -> dict[str, Any] | None:
        rows = self._fetch(
            "SELECT snapshot_ts, status, raw_count, valid_count, rejected_count, duration_ms, weather_ok, "
            "cassandra_ok, error, (SELECT max(snapshot_ts) FROM ingestion_runs WHERE status <> 'failed') "
            "AS last_success_ts FROM ingestion_runs ORDER BY snapshot_ts DESC LIMIT 1"
        )
        return rows[0] if rows else None


class CassandraHistory:
    """Lecture de l'historique d'un véhicule dans Cassandra.

    La session est créée à la première utilisation puis réutilisée : si le cluster
    n'est pas prêt au démarrage de l'API, la connexion est retentée à l'appel suivant.
    """

    def __init__(self, session_factory: Callable[[], Any], keyspace: str, consistency: str = "LOCAL_ONE"):
        self._factory = session_factory
        self._session = None
        self.keyspace = keyspace
        self.consistency = consistency
        self._stmt = None

    @property
    def session(self) -> Any:
        if self._session is None:
            self._session = self._factory()
        return self._session

    def ping(self) -> bool:
        try:
            self.session.execute("SELECT release_version FROM system.local")
            return True
        except Exception:
            return False

    def vehicle_history(self, bike_id: str, limit: int) -> list[dict[str, Any]]:
        if self._stmt is None:
            from cassandra import ConsistencyLevel

            self._stmt = self.session.prepare(
                f"SELECT snapshot_ts, lat, lon, battery_pct, range_km, status "
                f"FROM {self.keyspace}.vehicle_snapshots_by_vehicle WHERE bike_id = ? LIMIT ?"
            )
            self._stmt.consistency_level = ConsistencyLevel.name_to_value[self.consistency.upper()]
        rows = self.session.execute(self._stmt, (bike_id, limit))
        return [_utc(dict(row._asdict())) for row in rows]


def _utc(row: dict[str, Any]) -> dict[str, Any]:
    """Le driver Cassandra renvoie des datetimes naïfs exprimés en UTC : on rend le fuseau explicite."""
    return {k: v.replace(tzinfo=timezone.utc) if isinstance(v, datetime) and v.tzinfo is None else v
            for k, v in row.items()}


def default_since(hours: int, now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> datetime:
    return now() - timedelta(hours=hours)

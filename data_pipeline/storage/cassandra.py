"""Historisation Cassandra des snapshots (keyspace répliqué, RF configurable)."""
from __future__ import annotations

import logging
import re
from typing import Any, Callable

from data_pipeline.storage import read_ddl, split_statements

logger = logging.getLogger(__name__)

_IDENTIFIER = re.compile(r"^[a-zA-Z_]\w{0,47}$")

INSERT_VEHICLE = (
    "INSERT INTO {ks}.vehicle_snapshots_by_vehicle (bike_id, snapshot_ts, vehicle_type_id, lat, lon, "
    "battery_pct, range_km, is_disabled, is_reserved, status, last_reported) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) USING TTL ?"
)
INSERT_FLEET = (
    "INSERT INTO {ks}.fleet_snapshots_by_day (day, snapshot_ts, total, available, disabled, reserved, "
    "critical, low, avg_battery, avg_range_km, temperature_c) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def validate_identifier(name: str) -> str:
    """Les noms de keyspace/DC sont injectés dans du CQL : on n'accepte que des identifiants simples."""
    if not _IDENTIFIER.match(name):
        raise ValueError(f"Identifiant Cassandra invalide : {name!r}")
    return name


def keyspace_ddl(keyspace: str, datacenter: str, replication_factor: int) -> str:
    if replication_factor < 1:
        raise ValueError("Le facteur de réplication doit être >= 1")
    return (
        f"CREATE KEYSPACE IF NOT EXISTS {validate_identifier(keyspace)} WITH replication = "
        f"{{'class': 'NetworkTopologyStrategy', '{validate_identifier(datacenter)}': {replication_factor}}}"
    )


def vehicle_row(v: dict[str, Any], ttl: int) -> tuple:
    return (
        v["bike_id"], v["snapshot_ts"], v["vehicle_type_id"], v["lat"], v["lon"], v["battery_pct"],
        v["range_km"], v["is_disabled"], v["is_reserved"], v["status"], v["last_reported"], ttl,
    )


def fleet_row(stats: dict[str, Any]) -> tuple:
    ts = stats["snapshot_ts"]
    return (
        ts.date(), ts, stats["total"], stats["available"], stats["disabled"], stats["reserved"],
        stats["critical"], stats["low"], stats["avg_battery"], stats["avg_range_km"], stats["temperature_c"],
    )


def connect_session(settings) -> Any:  # pragma: no cover - nécessite un cluster réel
    from cassandra.auth import PlainTextAuthProvider
    from cassandra.cluster import Cluster
    from cassandra.policies import DCAwareRoundRobinPolicy, TokenAwarePolicy

    auth = None
    if settings.cassandra_username:
        auth = PlainTextAuthProvider(settings.cassandra_username, settings.cassandra_password)
    cluster = Cluster(
        contact_points=settings.cassandra_hosts,
        port=settings.cassandra_port,
        auth_provider=auth,
        load_balancing_policy=TokenAwarePolicy(DCAwareRoundRobinPolicy(local_dc=settings.cassandra_datacenter)),
        protocol_version=5,
        connect_timeout=15,
    )
    return cluster.connect()


def _default_concurrent(session, statement, params):  # pragma: no cover - driver réel
    from cassandra.concurrent import execute_concurrent_with_args

    results = execute_concurrent_with_args(session, statement, params, concurrency=64, raise_on_first_error=False)
    return sum(1 for ok, _ in results if not ok)


class CassandraLoader:
    def __init__(
        self,
        session: Any,
        keyspace: str,
        datacenter: str,
        replication_factor: int,
        write_consistency: str = "LOCAL_QUORUM",
        ttl_seconds: int = 30 * 24 * 3600,
        execute_concurrent: Callable[[Any, Any, list], int] | None = None,
    ):
        self.session = session
        self.keyspace = validate_identifier(keyspace)
        self.datacenter = datacenter
        self.replication_factor = replication_factor
        self.write_consistency = write_consistency
        self.ttl_seconds = ttl_seconds
        self._execute_concurrent = execute_concurrent or _default_concurrent
        self._insert_vehicle = None
        self._insert_fleet = None

    def ensure_schema(self) -> None:
        self.session.execute(keyspace_ddl(self.keyspace, self.datacenter, self.replication_factor))
        for statement in split_statements(read_ddl("cassandra/schema.cql")):
            self.session.execute(statement.replace("{keyspace}", self.keyspace))
        self._prepare()

    def _prepare(self) -> None:
        self._insert_vehicle = self.session.prepare(INSERT_VEHICLE.format(ks=self.keyspace))
        self._insert_fleet = self.session.prepare(INSERT_FLEET.format(ks=self.keyspace))
        for stmt in (self._insert_vehicle, self._insert_fleet):
            stmt.consistency_level = _consistency(self.write_consistency)

    def load_snapshot(self, vehicles: list[dict[str, Any]], stats: dict[str, Any]) -> int:
        """Écrit le snapshot ; retourne le nombre d'écritures véhicules en échec."""
        if self._insert_vehicle is None:
            self._prepare()
        params = [vehicle_row(v, self.ttl_seconds) for v in vehicles]
        failures = self._execute_concurrent(self.session, self._insert_vehicle, params) if params else 0
        self.session.execute(self._insert_fleet, fleet_row(stats))
        if failures:
            logger.warning("Cassandra : %d écritures véhicules en échec sur %d", failures, len(params))
        return failures


def _consistency(name: str) -> int:
    from cassandra import ConsistencyLevel

    level = ConsistencyLevel.name_to_value.get(name.upper())
    if level is None:
        raise ValueError(f"Niveau de cohérence inconnu : {name}")
    return level

import pytest

from data_pipeline.config import build_postgres_dsn, load_settings
from data_pipeline.storage import split_statements
from data_pipeline.storage.cassandra import (
    CassandraLoader, _consistency, fleet_row, keyspace_ddl, validate_identifier, vehicle_row,
)
from data_pipeline.storage.postgres import PostgresLoader, _type_row
from tests.conftest import SNAPSHOT_TS
from tests.etl.test_pipeline import FakeSession

VEHICLE = {
    "bike_id": "a", "vehicle_type_id": "dott_bicycle", "lat": 48.85, "lon": 2.35, "battery_pct": 50.0,
    "range_km": 40.0, "is_disabled": False, "is_reserved": False, "is_available": True,
    "battery_level": "ok", "status": "available", "last_reported": SNAPSHOT_TS, "snapshot_ts": SNAPSHOT_TS,
}
STATS = {"snapshot_ts": SNAPSHOT_TS, "total": 1, "available": 1, "disabled": 0, "reserved": 0, "critical": 0,
         "low": 0, "avg_battery": 50.0, "avg_range_km": 40.0, "temperature_c": 8.0, "humidity_pct": 80.0,
         "precipitation_mm": 0.0, "wind_speed_kmh": 5.0}


def test_split_statements_ignores_comments():
    assert split_statements("-- c\nCREATE A;\n\n-- x;\nCREATE B ;") == ["CREATE A", "CREATE B"]


def test_postgres_ensure_schema_runs_all_ddl(fake_connect, sql_log):
    PostgresLoader("dsn", connect=fake_connect).ensure_schema()
    statements = [entry[1] for entry in sql_log if entry[0] == "execute"]
    assert any("CREATE TABLE IF NOT EXISTS vehicles_current" in s for s in statements)
    assert any("fleet_stats" in s for s in statements)
    assert len(statements) >= 7


def test_postgres_load_snapshot(fake_connect, sql_log):
    types = {"dott_bicycle": {"vehicle_type_id": "dott_bicycle", "max_range_meters": 100000}}
    PostgresLoader("dsn", connect=fake_connect).load_snapshot([VEHICLE], STATS, types)
    kinds = [(e[0], e[1].split()[0] if e[1] else None) for e in sql_log if e[0] != "connect"]
    assert kinds == [("executemany", "INSERT"), ("executemany", "INSERT"), ("execute", "DELETE"), ("execute", "INSERT")]
    assert sql_log[1][2][0]["max_range_km"] == 100.0


def test_postgres_load_snapshot_without_vehicles_keeps_state(fake_connect, sql_log):
    PostgresLoader("dsn", connect=fake_connect).load_snapshot([], STATS)
    assert not any(e[0] == "execute" and "DELETE" in e[1] for e in sql_log)


def test_postgres_record_run(fake_connect, sql_log):
    PostgresLoader("dsn", connect=fake_connect).record_run({"status": "success"})
    assert "ingestion_runs" in sql_log[-1][1]


def test_type_row_without_range():
    assert _type_row({"vehicle_type_id": 7})["max_range_km"] is None


def test_keyspace_ddl_rf3():
    ddl = keyspace_ddl("mobility", "datacenter1", 3)
    assert "'datacenter1': 3" in ddl and "NetworkTopologyStrategy" in ddl


@pytest.mark.parametrize("name", ["bad-name", "x; DROP", "", "1abc"])
def test_validate_identifier_rejects_injection(name):
    with pytest.raises(ValueError):
        validate_identifier(name)


def test_keyspace_ddl_rejects_rf0():
    with pytest.raises(ValueError):
        keyspace_ddl("mobility", "dc1", 0)


def test_rows():
    assert vehicle_row(VEHICLE, 60)[-1] == 60
    assert fleet_row(STATS)[0] == SNAPSHOT_TS.date()


def test_consistency_mapping():
    from cassandra import ConsistencyLevel

    assert _consistency("quorum") == ConsistencyLevel.QUORUM
    with pytest.raises(ValueError):
        _consistency("SOMETIMES")


def test_cassandra_loader_schema_and_load():
    session = FakeSession()
    captured = {}

    def concurrent(sess, stmt, params):
        captured["params"] = params
        return 0

    loader = CassandraLoader(session, "mobility", "datacenter1", 3, "QUORUM", 3600, execute_concurrent=concurrent)
    loader.ensure_schema()
    assert "'datacenter1': 3" in session.executed[0]
    assert any("vehicle_snapshots_by_vehicle" in s for s in session.executed[1:])
    assert all("{keyspace}" not in s for s in session.executed)
    assert loader.load_snapshot([VEHICLE], STATS) == 0
    assert captured["params"][0][0] == "a"


def test_cassandra_loader_reports_failures_and_lazy_prepare():
    loader = CassandraLoader(FakeSession(), "mobility", "dc1", 1, execute_concurrent=lambda s, st, p: 2)
    assert loader.load_snapshot([VEHICLE], STATS) == 2
    assert loader.load_snapshot([], STATS) == 0


def test_build_postgres_dsn(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_PASSWORD", "pw")
    monkeypatch.delenv("POSTGRES_DSN", raising=False)
    assert "host=db" in build_postgres_dsn() and "password=pw" in build_postgres_dsn()
    monkeypatch.setenv("POSTGRES_DSN", "postgresql://x")
    assert build_postgres_dsn() == "postgresql://x"


def test_load_settings(monkeypatch):
    monkeypatch.setenv("CASSANDRA_HOSTS", "c0, c1 ,c2")
    monkeypatch.setenv("CASSANDRA_REPLICATION_FACTOR", "3")
    monkeypatch.setenv("CASSANDRA_ENABLED", "false")
    settings = load_settings()
    assert settings.cassandra_hosts == ["c0", "c1", "c2"]
    assert settings.cassandra_replication_factor == 3
    assert settings.cassandra_enabled is False

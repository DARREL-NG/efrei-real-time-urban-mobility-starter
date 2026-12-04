from datetime import datetime, timedelta, timezone

from backend.app import analytics
from backend.app.filters import BatteryLevel, Status, VehicleFilters
from backend.app.repository import CassandraHistory, PostgresRepository, default_since
from tests.api.test_api import vehicle
from tests.conftest import FakeConnection


def test_histogram_bucket_edges():
    hist = analytics.histogram([0, 9.99, 10, 100, None, 150], analytics.BATTERY_BUCKETS, "%")
    counts = {b["bucket"]: b["count"] for b in hist}
    assert counts["0-10%"] == 2 and counts["10-20%"] == 1 and counts["90-100%"] == 1
    assert sum(counts.values()) == 4  # None et hors bornes ignorés


def test_range_histogram_open_bucket():
    hist = analytics.histogram([95, 250], analytics.RANGE_BUCKETS_KM, "km")
    assert hist[-1] == {"bucket": "90+km", "min": 90, "max": None, "count": 2}


def test_kpis_ignore_missing_values():
    kpis = analytics.compute_kpis([vehicle("a", None, None), vehicle("b", 50.0, 10.0)])
    assert kpis["avg_battery"] == 50.0 and kpis["avg_range_km"] == 10.0
    assert analytics.compute_kpis([])["avg_battery"] is None


def test_distributions_levels_include_unknown():
    levels = analytics.distributions([vehicle("a", None)])["battery_level"]
    assert {"level": "unknown", "count": 1} in levels


def test_filters_to_sql_parameterized():
    where, params = VehicleFilters(max_battery=19.99, available=True, battery_level=BatteryLevel.critical,
                                   status=Status.available, vehicle_type="x'; DROP TABLE").to_sql()
    assert where.startswith("WHERE battery_pct <= %(max_battery)s")
    assert "DROP" not in where
    assert params == {"max_battery": 19.99, "available": True, "battery_level": "critical",
                      "status": "available", "vehicle_type": "x'; DROP TABLE"}
    assert VehicleFilters().to_sql() == ("", {})


def test_filters_matches_null_values():
    assert not VehicleFilters(min_battery=10).matches({"battery_pct": None})
    assert VehicleFilters().matches({"battery_pct": None})


class FakePool:
    def __init__(self, rows=None, fail=False):
        self.log, self.rows, self.fail = [], rows if rows is not None else [{"ok": 1}], fail

    def connection(self):
        if self.fail:
            raise ConnectionError("pool exhausted")
        return FakeConnection(self.log, self.rows)


def test_postgres_repository_queries():
    pool = FakePool()
    repo = PostgresRepository(pool)
    assert repo.ping() is True
    repo.list_vehicles(VehicleFilters(min_battery=5), limit=10)
    sql, params = pool.log[-1][1], pool.log[-1][2]
    assert "WHERE battery_pct >= %(min_battery)s" in sql and "LIMIT %(limit)s" in sql
    assert params == {"min_battery": 5, "limit": 10}
    assert repo.get_vehicle("a") == {"ok": 1}
    repo.vehicle_types()
    repo.timeseries(datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert pool.log[-1][2]["since"].year == 2026
    assert repo.latest_stats() == {"ok": 1}
    assert repo.latest_run() == {"ok": 1}


def test_postgres_repository_empty_and_down():
    repo = PostgresRepository(FakePool(rows=[]))
    assert repo.get_vehicle("a") is None and repo.latest_stats() is None and repo.latest_run() is None
    assert PostgresRepository(FakePool(fail=True)).ping() is False


class Row:
    def __init__(self, **kw):
        self.kw = kw

    def _asdict(self):
        return self.kw


class FakeCassandraSession:
    def __init__(self, fail=False):
        self.fail, self.prepared = fail, []

    def execute(self, stmt, params=None):
        if self.fail:
            raise ConnectionError("no host")
        return [Row(snapshot_ts=datetime(2026, 12, 4, 12, 0), battery_pct=50.0)] if params else []

    def prepare(self, query):
        self.prepared.append(query)

        class Stmt:
            consistency_level = None

        return Stmt()


def test_cassandra_history():
    session = FakeCassandraSession()
    history = CassandraHistory(lambda: session, "mobility", "quorum")
    assert history.ping() is True
    assert history.vehicle_history("a", 5) == [
        {"snapshot_ts": datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc), "battery_pct": 50.0}]
    history.vehicle_history("b", 5)
    assert len(session.prepared) == 1  # requête préparée une seule fois
    assert CassandraHistory(lambda: FakeCassandraSession(fail=True), "mobility").ping() is False

    def refuse():
        raise ConnectionError("cluster pas prêt")

    assert CassandraHistory(refuse, "mobility").ping() is False


def test_default_since():
    now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    assert default_since(2, now=lambda: now) == now - timedelta(hours=2)

import threading

from data_pipeline import metrics
import pytest

from data_pipeline.__main__ import LazyCassandraLoader, build_cassandra_loader, build_pipeline, run_forever
from data_pipeline.config import Settings
from data_pipeline.extract import ExtractionError
from data_pipeline.pipeline import ETLPipeline, Sources
from tests.conftest import SNAPSHOT_TS, raw_vehicle

WEATHER = {"current": {"time": "2026-12-04T13:00", "temperature_2m": 8.0, "relative_humidity_2m": 80,
                       "precipitation": 0.0, "wind_speed_10m": 5.0}}


class FakePostgres:
    def __init__(self, fail=False, fail_record=False):
        self.snapshots, self.runs = [], []
        self.fail, self.fail_record = fail, fail_record

    def load_snapshot(self, vehicles, stats, vehicle_types=None):
        if self.fail:
            raise RuntimeError("db down")
        self.snapshots.append((vehicles, stats, vehicle_types))

    def record_run(self, run):
        if self.fail_record:
            raise RuntimeError("db down")
        self.runs.append(run)


class FakeCassandra:
    def __init__(self, failures=0, exc=None):
        self.failures, self.exc, self.calls = failures, exc, 0

    def load_snapshot(self, vehicles, stats):
        self.calls += 1
        if self.exc:
            raise self.exc
        return self.failures


def sources(vehicles=None, weather=WEATHER, fail=False):
    def get_vehicles():
        if fail:
            raise ExtractionError("GBFS down")
        return vehicles if vehicles is not None else [raw_vehicle("a"), raw_vehicle("b", current_fuel_percent=0.1)]

    return Sources(vehicles=get_vehicles, weather=lambda: weather,
                   vehicle_types=lambda: {"dott_bicycle": {"vehicle_type_id": "dott_bicycle"}})


def make(src, pg, cass=None):
    return ETLPipeline(src, pg, cass, clock=lambda: SNAPSHOT_TS)


def test_run_once_success():
    pg, cass = FakePostgres(), FakeCassandra()
    result = make(sources(), pg, cass).run_once()
    assert result.status == "success"
    assert result.stats["critical"] == 1
    vehicles, stats, types = pg.snapshots[0]
    assert len(vehicles) == 2 and stats["temperature_c"] == 8.0 and "dott_bicycle" in types
    assert pg.runs[0]["status"] == "success" and pg.runs[0]["valid_count"] == 2
    assert cass.calls == 1


def test_run_once_partial_without_weather_or_cassandra():
    pg = FakePostgres()
    result = make(sources(weather=None), pg, None).run_once()
    assert result.status == "partial"
    assert not result.weather_ok and not result.cassandra_ok


def test_run_once_partial_when_cassandra_fails():
    pg = FakePostgres()
    assert make(sources(), pg, FakeCassandra(exc=RuntimeError("timeout"))).run_once().status == "partial"
    assert make(sources(), pg, FakeCassandra(failures=3)).run_once().status == "partial"


def test_run_once_failed_on_extraction():
    pg = FakePostgres()
    result = make(sources(fail=True), pg).run_once()
    assert result.status == "failed" and "GBFS down" in result.error
    assert pg.snapshots == [] and pg.runs[0]["status"] == "failed"


def test_run_once_failed_on_postgres():
    pg = FakePostgres(fail=True)
    result = make(sources(), pg, FakeCassandra()).run_once()
    assert result.status == "failed" and result.error.startswith("postgres")


def test_record_run_failure_is_swallowed():
    result = make(sources(), FakePostgres(fail_record=True)).run_once()
    assert result.status == "partial"


def test_metrics_observe():
    ok = make(sources(), FakePostgres(), FakeCassandra()).run_once()
    metrics.observe(ok)
    assert metrics.LAST_SUCCESS._value.get() == SNAPSHOT_TS.timestamp()
    assert metrics.VEHICLES.labels(kind="critical")._value.get() == 1
    failed = make(sources(fail=True), FakePostgres()).run_once()
    before = metrics.RUNS.labels(status="failed")._value.get()
    metrics.observe(failed)
    assert metrics.RUNS.labels(status="failed")._value.get() == before + 1


def test_build_pipeline_wires_sources(monkeypatch):
    import data_pipeline.__main__ as main

    monkeypatch.setattr(main, "extract_vehicles", lambda retries: [raw_vehicle()])
    monkeypatch.setattr(main, "extract_weather", lambda lat, lon, retries: None)
    monkeypatch.setattr(main, "extract_vehicle_types", lambda retries: {})
    pg = FakePostgres()
    pipeline = build_pipeline(Settings(), postgres=pg)
    assert pipeline.run_once().status == "partial"
    assert len(pg.snapshots) == 1
    assert isinstance(build_pipeline(Settings()).postgres, object)


def test_run_forever_stops_on_event():
    stop = threading.Event()

    class OneShot:
        calls = 0

        def run_once(self):
            self.calls += 1
            stop.set()
            return make(sources(), FakePostgres()).run_once()

    pipeline = OneShot()
    run_forever(pipeline, interval=1, stop=stop)
    assert pipeline.calls == 1


class FakeSession:
    def __init__(self):
        self.executed = []

    def execute(self, stmt, params=None):
        self.executed.append(stmt)

    def prepare(self, query):
        class Stmt:
            consistency_level = None

        return Stmt()


def test_build_cassandra_loader_variants():
    assert build_cassandra_loader(Settings(cassandra_enabled=False)) is None
    loader = build_cassandra_loader(Settings(), connect=lambda s: FakeSession())
    assert loader is not None and loader.keyspace == "mobility"

    def refuse(settings):
        raise ConnectionError("no host")

    assert build_cassandra_loader(Settings(), connect=refuse) is None


def test_lazy_cassandra_loader_retries_until_available():
    attempts = {"n": 0}

    def factory():
        attempts["n"] += 1
        return None if attempts["n"] == 1 else FakeCassandra()

    lazy = LazyCassandraLoader(factory)
    with pytest.raises(ConnectionError):
        lazy.load_snapshot([], {})
    assert lazy.load_snapshot([], {}) == 0
    assert lazy.load_snapshot([], {}) == 0
    assert attempts["n"] == 2  # connexion conservée une fois établie

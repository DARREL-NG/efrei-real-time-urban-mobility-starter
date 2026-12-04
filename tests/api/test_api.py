from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from backend.app.filters import VehicleFilters
from backend.app.main import create_app

TS = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def vehicle(bike_id, battery, range_km=30.0, disabled=False, reserved=False, vtype="dott_bicycle"):
    level = "unknown" if battery is None else ("critical" if battery < 20 else "low" if battery < 40 else "ok")
    status = "disabled" if disabled else "reserved" if reserved else "available"
    return {"bike_id": bike_id, "vehicle_type_id": vtype, "lat": 48.85, "lon": 2.35, "battery_pct": battery,
            "range_km": range_km, "is_disabled": disabled, "is_reserved": reserved,
            "is_available": not disabled and not reserved, "battery_level": level, "status": status,
            "last_reported": TS, "snapshot_ts": TS}


STATS = {"snapshot_ts": TS, "total": 4, "available": 2, "disabled": 1, "reserved": 1, "critical": 2, "low": 1,
         "avg_battery": 33.0, "avg_range_km": 25.0, "temperature_c": 8.0, "humidity_pct": 80.0,
         "precipitation_mm": 0.0, "wind_speed_kmh": 5.0}
RUN = {"snapshot_ts": TS, "status": "success", "raw_count": 4, "valid_count": 4, "rejected_count": 0,
       "duration_ms": 1200, "weather_ok": True, "cassandra_ok": True, "error": None, "last_success_ts": TS}


class MemoryRepository:
    def __init__(self, vehicles=None, stats=STATS, run=RUN, up=True):
        self.vehicles = vehicles if vehicles is not None else [
            vehicle("v1", 10.0, 5.0), vehicle("v2", 15.0, 12.0, reserved=True),
            vehicle("v3", 35.0, 28.0, disabled=True), vehicle("v4", 72.0, 55.0, vtype="dott_scooter"),
        ]
        self.stats, self.run, self.up = stats, run, up
        self.since = None

    def ping(self):
        return self.up

    def list_vehicles(self, filters: VehicleFilters, limit=None):
        rows = [v for v in self.vehicles if filters.matches(v)]
        return rows[:limit] if limit else rows

    def get_vehicle(self, bike_id):
        return next((v for v in self.vehicles if v["bike_id"] == bike_id), None)

    def vehicle_types(self):
        return [{"vehicle_type_id": "dott_bicycle", "count": 3}]

    def timeseries(self, since):
        self.since = since
        return [STATS] if self.stats else []

    def latest_stats(self):
        return self.stats

    def latest_run(self):
        return self.run


class MemoryHistory:
    def __init__(self, up=True):
        self.up = up

    def ping(self):
        return self.up

    def vehicle_history(self, bike_id, limit):
        return [{"snapshot_ts": TS - timedelta(minutes=5 * i), "lat": 48.85, "lon": 2.35, "battery_pct": 50 - i,
                 "range_km": 30.0, "status": "available"} for i in range(limit)]


@pytest.fixture
def repo():
    return MemoryRepository()


@pytest.fixture
def client(repo):
    return TestClient(create_app(repo, MemoryHistory()), raise_server_exceptions=False)


def test_live(client):
    assert client.get("/api/live").json() == {"status": "alive"}


def test_health_ok(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["postgres"] == "ok" and body["cassandra"] == "ok"
    assert body["last_ingestion"].startswith("2026-12-04")


def test_health_degraded_and_down():
    degraded = TestClient(create_app(MemoryRepository(), MemoryHistory(up=False))).get("/api/health")
    assert degraded.status_code == 200 and degraded.json()["status"] == "degraded"
    no_history = TestClient(create_app(MemoryRepository(run=None), None)).get("/api/health").json()
    assert no_history["cassandra"] == "disabled" and no_history["last_ingestion"] is None
    down = TestClient(create_app(MemoryRepository(up=False), MemoryHistory())).get("/api/health")
    assert down.status_code == 503 and down.json()["status"] == "down"


def test_kpis(client):
    body = client.get("/api/kpis").json()
    assert body == {"total": 4, "available": 2, "avg_battery": 33.0, "critical": 2, "low": 1, "disabled": 1,
                    "reserved": 1, "avg_range_km": 25.0, "snapshot_ts": "2026-12-04T12:00:00Z"}


def test_kpis_filtered_on_critical(client):
    body = client.get("/api/kpis", params={"max_battery": 19.99}).json()
    assert body["total"] == 2 and body["critical"] == 2


def test_kpis_without_snapshot():
    body = TestClient(create_app(MemoryRepository(vehicles=[], stats=None))).get("/api/kpis").json()
    assert body["total"] == 0 and body["avg_battery"] is None and body["snapshot_ts"] is None


def test_vehicles_list_and_filters(client):
    assert client.get("/api/vehicles").json()["total_matching"] == 4
    critical = client.get("/api/vehicles", params={"battery_level": "critical"}).json()
    assert [v["bike_id"] for v in critical["items"]] == ["v1", "v2"]
    available = client.get("/api/vehicles", params={"available": "true", "min_range_km": 10}).json()
    assert [v["bike_id"] for v in available["items"]] == ["v4"]
    typed = client.get("/api/vehicles", params={"vehicle_type": "dott_scooter", "status": "available"}).json()
    assert typed["count"] == 1
    limited = client.get("/api/vehicles", params={"limit": 1}).json()
    assert limited["count"] == 1 and limited["total_matching"] == 4


@pytest.mark.parametrize("params", [
    {"min_battery": 50, "max_battery": 10}, {"min_range_km": 9, "max_range_km": 1},
    {"min_battery": 150}, {"battery_level": "purple"}, {"limit": 0},
])
def test_vehicles_invalid_filters(client, params):
    assert client.get("/api/vehicles", params=params).status_code == 422


def test_vehicle_detail_and_404(client):
    assert client.get("/api/vehicles/v3").json()["status"] == "disabled"
    assert client.get("/api/vehicles/nope").status_code == 404


def test_vehicle_history(client):
    body = client.get("/api/vehicles/v1/history", params={"limit": 3}).json()
    assert body["bike_id"] == "v1" and len(body["points"]) == 3


def test_vehicle_history_unavailable():
    client = TestClient(create_app(MemoryRepository(), None))
    assert client.get("/api/vehicles/v1/history").status_code == 503


def test_distributions(client):
    body = client.get("/api/stats/distributions").json()
    assert sum(b["count"] for b in body["battery"]) == 4
    assert {s["status"]: s["count"] for s in body["status"]} == {"available": 2, "reserved": 1, "disabled": 1}
    assert body["vehicle_type"][0] == {"vehicle_type": "dott_bicycle", "count": 3}


def test_timeseries(client, repo):
    body = client.get("/api/stats/timeseries", params={"hours": 6}).json()
    assert body["hours"] == 6 and body["points"][0]["critical"] == 2
    assert datetime.now(timezone.utc) - repo.since > timedelta(hours=5, minutes=59)
    assert client.get("/api/stats/timeseries", params={"hours": 0}).status_code == 422


def test_weather_and_types(client):
    assert client.get("/api/weather/current").json()["temperature_c"] == 8.0
    assert client.get("/api/vehicle-types").json()[0]["count"] == 3


def test_ingestion(client):
    assert client.get("/api/ingestion/latest").json()["status"] == "success"


def test_not_found_when_no_data():
    client = TestClient(create_app(MemoryRepository(stats=None, run=None)))
    assert client.get("/api/weather/current").status_code == 404
    assert client.get("/api/ingestion/latest").status_code == 404


def test_unhandled_errors_return_503():
    class Broken(MemoryRepository):
        def list_vehicles(self, filters, limit=None):
            raise ConnectionError("db gone")

    client = TestClient(create_app(Broken()), raise_server_exceptions=False)
    response = client.get("/api/kpis")
    assert response.status_code == 503
    assert "db gone" not in response.text  # pas de fuite de détails internes


def test_metrics_endpoint(client):
    client.get("/api/kpis")
    client.get("/api/vehicles/v1")
    text = client.get("/metrics").text
    assert 'api_requests_total{method="GET",route="/api/kpis",status="200"}' in text
    assert 'route="/api/vehicles/{bike_id}"' in text
    assert "api_request_duration_seconds_bucket" in text


def test_openapi_documents_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    for path in ("/api/health", "/api/kpis", "/api/vehicles", "/api/stats/timeseries"):
        assert path in paths

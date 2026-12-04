"""Fixtures partagées : véhicules bruts GBFS, fausses connexions de bases."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

SNAPSHOT_TS = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
NOW_EPOCH = int(SNAPSHOT_TS.timestamp())


def raw_vehicle(bike_id="bike-1", **overrides):
    vehicle = {
        "bike_id": bike_id,
        "vehicle_type_id": "dott_bicycle",
        "lat": 48.8566,
        "lon": 2.3522,
        "current_fuel_percent": 0.5,
        "current_range_meters": 40000,
        "is_disabled": False,
        "is_reserved": False,
        "last_reported": NOW_EPOCH - 60,
    }
    vehicle.update(overrides)
    return vehicle


@pytest.fixture
def snapshot_ts():
    return SNAPSHOT_TS


class FakeCursor:
    def __init__(self, log, rows=None, fail_on=None):
        self.log = log
        self.rows = rows or []
        self.fail_on = fail_on

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("boom")
        self.log.append(("execute", sql, params))

    def executemany(self, sql, params):
        self.log.append(("executemany", sql, list(params)))

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, log, rows=None, fail_on=None):
        self.log = log
        self.rows = rows
        self.fail_on = fail_on

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self, **kwargs):
        return FakeCursor(self.log, self.rows, self.fail_on)


@pytest.fixture
def sql_log():
    return []


@pytest.fixture
def fake_connect(sql_log):
    def connect(dsn):
        sql_log.append(("connect", dsn, None))
        return FakeConnection(sql_log)

    return connect

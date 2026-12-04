from datetime import timedelta

import pandas as pd
import pytest

from data_pipeline import transform
from tests.conftest import NOW_EPOCH, SNAPSHOT_TS, raw_vehicle


def normalize(raw):
    return transform.normalize_vehicles(raw, SNAPSHOT_TS, now=SNAPSHOT_TS)


@pytest.mark.parametrize(
    "value, expected",
    [(0.81, 81.0), (1, 100.0), (0, 0.0), (0.095, 9.5), (55, 55.0), ("0.4", 40.0),
     (-0.1, None), (150, None), (None, None), ("abc", None)],
)
def test_normalize_battery(value, expected):
    assert transform.normalize_battery(value) == expected


@pytest.mark.parametrize(
    "pct, level",
    [(0, "critical"), (19.9, "critical"), (20, "low"), (39.9, "low"), (40, "ok"), (100, "ok"),
     (None, "unknown"), (float("nan"), "unknown")],
)
def test_battery_level_thresholds(pct, level):
    assert transform.battery_level(pct) == level


@pytest.mark.parametrize(
    "disabled, reserved, status",
    [(False, False, "available"), (False, True, "reserved"), (True, False, "disabled"), (True, True, "disabled")],
)
def test_vehicle_status(disabled, reserved, status):
    assert transform.vehicle_status(disabled, reserved) == status


def test_normalize_vehicles_converts_units_and_flags():
    df, report = normalize([raw_vehicle(current_fuel_percent=0.15, current_range_meters=12350)])
    row = df.iloc[0]
    assert row["battery_pct"] == 15.0
    assert row["range_km"] == 12.35
    assert row["battery_level"] == "critical"
    assert bool(row["is_available"]) is True
    assert row["status"] == "available"
    assert row["last_reported"] == pd.Timestamp(NOW_EPOCH - 60, unit="s", tz="UTC")
    assert report.valid_count == 1 and report.rejected_count == 0


def test_empty_input_returns_empty_frame():
    df, report = normalize([])
    assert df.empty and list(df.columns) == transform.VEHICLE_COLUMNS
    assert report.raw_count == 0


def test_missing_identifier_is_rejected():
    df, report = normalize([raw_vehicle(bike_id=None), raw_vehicle(bike_id="  "), raw_vehicle("ok")])
    assert list(df["bike_id"]) == ["ok"]
    assert report.missing_id == 2
    assert report.rejected_count == 2


def test_duplicates_keep_most_recent_report():
    df, report = normalize([
        raw_vehicle("dup", current_fuel_percent=0.2, last_reported=NOW_EPOCH - 600),
        raw_vehicle("dup", current_fuel_percent=0.9, last_reported=NOW_EPOCH - 10),
    ])
    assert len(df) == 1
    assert df.iloc[0]["battery_pct"] == 90.0
    assert report.duplicates == 1


def test_invalid_coordinates_are_dropped():
    df, report = normalize([
        raw_vehicle("a", lat=0, lon=0),
        raw_vehicle("b", lat="x"),
        raw_vehicle("c", lon=None),
        raw_vehicle("d"),
    ])
    assert list(df["bike_id"]) == ["d"]
    assert report.invalid_coordinates == 3


def test_invalid_battery_and_range_become_null_but_vehicle_is_kept():
    df, report = normalize([raw_vehicle(current_fuel_percent=3.5e3, current_range_meters=-5)])
    row = df.iloc[0]
    assert pd.isna(row["battery_pct"]) and pd.isna(row["range_km"])
    assert row["battery_level"] == "unknown"
    assert report.invalid_battery == 1 and report.invalid_range == 1


def test_future_and_invalid_dates_are_nulled():
    future = int((SNAPSHOT_TS + timedelta(days=2)).timestamp())
    df, report = normalize([raw_vehicle("f", last_reported=future), raw_vehicle("g", last_reported="bad")])
    assert df["last_reported"].isna().all()
    assert report.invalid_last_reported == 2


def test_missing_columns_and_string_booleans():
    df, _ = normalize([{"bike_id": "x", "lat": 48.85, "lon": 2.35, "is_disabled": "true", "is_reserved": 0}])
    row = df.iloc[0]
    assert row["vehicle_type_id"] == "unknown"
    assert bool(row["is_disabled"]) is True and bool(row["is_reserved"]) is False
    assert row["status"] == "disabled"
    assert bool(row["is_available"]) is False


def test_non_dict_entries_are_ignored():
    df, report = normalize([raw_vehicle("ok"), "garbage"])
    assert list(df["bike_id"]) == ["ok"]
    assert report.raw_count == 2


def test_to_bool_handles_unknown_types():
    assert transform._to_bool(None) is False
    assert transform._to_bool(1.0) is True
    assert transform._to_bool(" YES ") is True


def test_normalize_weather_valid_payload():
    weather = transform.normalize_weather({"current": {
        "time": "2026-12-04T13:00", "temperature_2m": 8.2, "relative_humidity_2m": 83,
        "precipitation": 0.1, "wind_speed_10m": 4.8}})
    assert weather["temperature_c"] == 8.2
    assert weather["humidity_pct"] == 83.0
    assert weather["observed_at"].tzinfo is not None


@pytest.mark.parametrize("payload", [None, {}, {"current": "oops"}])
def test_normalize_weather_missing(payload):
    assert transform.normalize_weather(payload) == {
        "observed_at": None, "temperature_c": None, "humidity_pct": None,
        "precipitation_mm": None, "wind_speed_kmh": None}


def test_normalize_weather_out_of_range_values():
    weather = transform.normalize_weather({"current": {
        "time": "nope", "temperature_2m": "n/a", "relative_humidity_2m": 140, "precipitation": -1}})
    assert weather["observed_at"] is None
    assert weather["temperature_c"] is None
    assert weather["humidity_pct"] is None
    assert weather["precipitation_mm"] is None


def test_compute_fleet_stats():
    df, _ = normalize([
        raw_vehicle("a", current_fuel_percent=0.1, current_range_meters=5000),
        raw_vehicle("b", current_fuel_percent=0.3, is_reserved=True, current_range_meters=15000),
        raw_vehicle("c", current_fuel_percent=0.8, is_disabled=True, current_range_meters=None),
    ])
    stats = transform.compute_fleet_stats(df, {"temperature_c": 9.0}, SNAPSHOT_TS)
    assert stats["total"] == 3
    assert stats["available"] == 1
    assert stats["reserved"] == 1 and stats["disabled"] == 1
    assert stats["critical"] == 1 and stats["low"] == 1
    assert stats["avg_battery"] == 40.0
    assert stats["avg_range_km"] == 10.0
    assert stats["temperature_c"] == 9.0
    assert stats["humidity_pct"] is None


def test_compute_fleet_stats_empty():
    df, _ = normalize([])
    stats = transform.compute_fleet_stats(df, {}, SNAPSHOT_TS)
    assert stats["total"] == 0 and stats["avg_battery"] is None


def test_dataframe_to_records_native_types():
    df, _ = normalize([raw_vehicle(current_range_meters=None, last_reported=None)])
    record = transform.dataframe_to_records(df)[0]
    assert record["range_km"] is None
    assert record["last_reported"] is None
    assert isinstance(record["is_available"], bool)
    assert isinstance(record["battery_pct"], float)
    assert record["snapshot_ts"] == SNAPSHOT_TS

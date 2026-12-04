import pytest

from data_pipeline import extract
from starter.api.dott_api import GBFSError
from starter.api.weather_api import WeatherAPIError


def failing_then(value, failures, exc):
    calls = {"n": 0}

    def func(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] <= failures:
            raise exc("temporaire")
        return value

    return func, calls


def test_with_retries_succeeds_after_transient_errors():
    delays = []
    func, calls = failing_then("ok", 2, GBFSError)
    assert extract.with_retries(func, retries=3, retry_on=(GBFSError,), sleep=delays.append) == "ok"
    assert calls["n"] == 3
    assert delays == [1.0, 2.0]  # backoff exponentiel


def test_with_retries_gives_up():
    func, calls = failing_then("ok", 5, GBFSError)
    with pytest.raises(extract.ExtractionError, match="après 2 tentatives"):
        extract.with_retries(func, retries=2, retry_on=(GBFSError,), sleep=lambda _: None)
    assert calls["n"] == 2


def test_with_retries_does_not_catch_unexpected_errors():
    func, _ = failing_then("ok", 1, KeyError)
    with pytest.raises(KeyError):
        extract.with_retries(func, retries=3, retry_on=(GBFSError,), sleep=lambda _: None)


def test_with_retries_validates_argument():
    with pytest.raises(ValueError):
        extract.with_retries(lambda: 1, retries=0)


def test_extract_vehicles(monkeypatch):
    monkeypatch.setattr(extract, "get_vehicles", lambda: [{"bike_id": "a"}])
    assert extract.extract_vehicles(sleep=lambda _: None) == [{"bike_id": "a"}]


def test_extract_vehicles_failure(monkeypatch):
    def boom():
        raise GBFSError("down")

    monkeypatch.setattr(extract, "get_vehicles", boom)
    with pytest.raises(extract.ExtractionError):
        extract.extract_vehicles(retries=2, sleep=lambda _: None)


def test_extract_vehicle_types(monkeypatch):
    payload = {"data": {"vehicle_types": [{"vehicle_type_id": "dott_bicycle", "form_factor": "bicycle"}, {"x": 1}]}}
    monkeypatch.setattr(extract, "get_feed", lambda name: payload)
    assert list(extract.extract_vehicle_types(sleep=lambda _: None)) == ["dott_bicycle"]


def test_extract_vehicle_types_invalid_and_unavailable(monkeypatch):
    monkeypatch.setattr(extract, "get_feed", lambda name: {"data": {"vehicle_types": "bad"}})
    assert extract.extract_vehicle_types(sleep=lambda _: None) == {}

    def boom(name):
        raise GBFSError("404")

    monkeypatch.setattr(extract, "get_feed", boom)
    assert extract.extract_vehicle_types(retries=1, sleep=lambda _: None) == {}


def test_extract_weather_ok_and_degraded(monkeypatch):
    monkeypatch.setattr(extract, "get_current_weather", lambda **kw: {"current": {"temperature_2m": 5}, **kw})
    assert extract.extract_weather(48.8, 2.3, sleep=lambda _: None)["latitude"] == 48.8

    def boom(**kw):
        raise WeatherAPIError("timeout")

    monkeypatch.setattr(extract, "get_current_weather", boom)
    assert extract.extract_weather(48.8, 2.3, retries=1, sleep=lambda _: None) is None

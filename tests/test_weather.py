import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from wincal.services.errors import ServiceError
from wincal.services.weather import FORECAST_URL, SEARCH_URL, City, WeatherService, parse_forecast

ZONE = "Europe/Vienna"
MIDNIGHT = 1798066800  # 2026-12-24 in Vienna
NOON = datetime(2026, 12, 24, 11, tzinfo=UTC)
CITY = City(name="Salisburgo", region="Salisburgo", country="Austria", latitude=47.8, longitude=13.04)


def answer(**changes: Any) -> dict[str, Any]:
    hours = 8 * 24
    days = [MIDNIGHT + d * 86400 for d in range(8)]
    body: dict[str, Any] = {
        "current": {
            "time": MIDNIGHT + 12 * 3600,
            "temperature_2m": 4.2,
            "apparent_temperature": 1.4,
            "weather_code": 2,
            "is_day": 1,
            "wind_speed_10m": 14.0,
        },
        "hourly": {
            "time": [MIDNIGHT + h * 3600 for h in range(hours)],
            "temperature_2m": [float(h % 24) for h in range(hours)],
            "precipitation_probability": [h % 100 for h in range(hours)],
            "weather_code": [3] * hours,
        },
        "daily": {
            "time": days,
            "weather_code": [61] * 8,
            "temperature_2m_max": [5.0] * 8,
            "temperature_2m_min": [-1.0] * 8,
            "wind_speed_10m_max": [20.0] * 8,
            "sunrise": [d + 8 * 3600 for d in days],
            "sunset": [d + 16 * 3600 for d in days],
        },
    }
    return {**body, **changes}


class Clock:
    def __init__(self) -> None:
        self.now = NOON

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


def make(tmp_path: Path, clock: Clock) -> WeatherService:
    return WeatherService(tmp_path / "city.json", tmp_path / "forecast.json", clock=clock)


@pytest.fixture
def service(tmp_path: Path, clock: Clock) -> WeatherService:
    return make(tmp_path, clock)


def test_parse_forecast() -> None:
    forecast = parse_forecast(answer(), NOON, ZONE)
    assert forecast.temperature == 4.2
    assert len(forecast.days) == 7
    assert forecast.days[0].day.isoformat() == "2026-12-24"
    assert forecast.days[0].sunset == datetime(2026, 12, 24, 15, tzinfo=UTC)
    # The service gives the chance of the hour before each time; Windar the one of the hour that begins.
    assert [h.rain_chance for h in forecast.hours[:3]] == [1, 2, 3]
    assert forecast.hours[-1].rain_chance is None


def test_no_sunset_in_the_polar_night_and_gaps_are_left_out() -> None:
    body = answer()
    body["daily"]["sunset"] = body["daily"]["sunrise"]
    body["hourly"]["temperature_2m"][1] = None
    forecast = parse_forecast(body, NOON, ZONE)
    assert forecast.days[0].sunset is None
    assert forecast.hours[1].time - forecast.hours[0].time == timedelta(hours=2)


@respx.mock
def test_search_cities(service: WeatherService) -> None:
    hit = {
        "name": "Berlino",
        "admin1": "Stato di Berlino",
        "country": "Germania",
        "latitude": 52.5,
        "longitude": 13.4,
    }
    route = respx.get(SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"results": [hit, {"name": "no place"}]})
    )
    assert [c.country for c in service.search_cities(" berlino ", "it")] == ["Germania"]
    params = route.calls[0].request.url.params
    assert (params["name"], params["language"]) == ("berlino", "it")
    assert service.search_cities("b", "it") == []
    assert route.call_count == 1
    route.mock(return_value=httpx.Response(200, json={"generationtime_ms": 0.1}))
    assert service.search_cities("zzqqxx", "it") == []
    route.mock(side_effect=httpx.ConnectError("offline"))
    with pytest.raises(ServiceError, match="No connection to Open-Meteo: try again later"):
        service.search_cities("berlino", "it")


@respx.mock(assert_all_called=False)
def test_nothing_is_sent_without_a_city(service: WeatherService, respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get(FORECAST_URL)
    report = service.report(ZONE)
    assert (report.city, report.forecast, report.offline) == (None, None, False)
    assert not route.called


@respx.mock
def test_asks_again_only_after_half_an_hour(tmp_path: Path, service: WeatherService, clock: Clock) -> None:
    route = respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=answer()))
    service.set_city(CITY)
    service.report(ZONE)
    clock.now += timedelta(minutes=29)
    assert service.report(ZONE).forecast
    assert make(tmp_path, clock).report(ZONE).city == CITY  # both are kept on the disk
    assert route.call_count == 1
    clock.now += timedelta(minutes=2)
    service.report(ZONE)
    assert route.call_count == 2
    service.report("America/New_York")  # other days
    assert route.call_count == 3
    assert set(route.calls[0].request.url.params) == {
        "latitude",
        "longitude",
        "timezone",
        "timeformat",
        "forecast_days",
        "current",
        "hourly",
        "daily",
    }


@respx.mock
def test_offline_keeps_the_last_forecast_and_waits_before_trying_again(
    service: WeatherService, clock: Clock
) -> None:
    route = respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=answer()))
    service.set_city(CITY)
    service.report(ZONE)
    route.mock(side_effect=httpx.ConnectError("offline"))
    clock.now += timedelta(hours=1)
    report = service.report(ZONE)
    assert report.offline
    assert report.forecast
    assert report.forecast.fetched_at == NOON
    service.report(ZONE)
    assert route.call_count == 2
    route.mock(return_value=httpx.Response(200, json=answer()))
    assert not service.report(ZONE, retry=True).offline


@respx.mock
def test_an_unexpected_answer_counts_as_offline(service: WeatherService) -> None:
    respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=answer(hourly={})))
    service.set_city(CITY)
    report = service.report(ZONE)
    assert report.offline
    assert report.forecast is None


@respx.mock
def test_another_city_forgets_the_forecast(tmp_path: Path, service: WeatherService) -> None:
    route = respx.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=answer()))
    service.set_city(CITY)
    service.report(ZONE)
    route.mock(side_effect=httpx.ConnectError("offline"))
    service.set_city(CITY.model_copy(update={"name": "Vienna", "latitude": 48.2}))
    assert service.report(ZONE).forecast is None
    service.set_city(None)
    assert service.report(ZONE).city is None


def test_damaged_files_are_ignored(tmp_path: Path, clock: Clock) -> None:
    (tmp_path / "city.json").write_text(json.dumps({"name": "x", "latitude": 999}), encoding="utf-8")
    (tmp_path / "forecast.json").write_text("{", encoding="utf-8")
    assert make(tmp_path, clock).report(ZONE).city is None

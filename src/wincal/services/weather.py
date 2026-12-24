"""Weather from Open-Meteo (https://open-meteo.com/en/docs): free without a key, for non-commercial use.

It gets the coordinates of the chosen city and the time zone, never anything of the calendar. Its data is
under CC BY 4.0: the UI names the source beside the forecast.
"""

import logging
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from pydantic import AwareDatetime, Field, ValidationError

from ..models import WireModel
from ..store import read_json, write_json
from .errors import ServiceError, ServiceUnavailable
from .http import TIMEOUT, json_body, parse_each, send
from .places import USER_AGENT

log = logging.getLogger(__name__)

SEARCH_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
MAX_RESULTS = 6
MIN_QUERY = 2
DAYS = 7
FRESH = timedelta(minutes=30)
RETRY = timedelta(minutes=5)
"""After a failure, unless asked to try at once."""
MAX_NAME = 200


class City(WireModel):
    name: str = Field(min_length=1, max_length=MAX_NAME)
    region: str | None = Field(default=None, max_length=MAX_NAME)
    country: str | None = Field(default=None, max_length=MAX_NAME)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class WeatherHour(WireModel):
    """The hour that begins at `time`."""

    time: AwareDatetime
    temperature: float
    rain_chance: int | None
    """Of rain or snow, in percent."""
    code: int
    """What the sky does, as a WMO code."""


class WeatherDay(WireModel):
    day: date
    code: int
    low: float
    high: float
    wind: float
    sunset: AwareDatetime | None
    """None where the sun does not set, or does not rise."""


class Forecast(WireModel):
    fetched_at: AwareDatetime
    time_zone: str
    """Whose days these are: the user's, as in the calendar."""
    temperature: float
    feels_like: float
    code: int
    is_day: bool
    wind: float
    hours: list[WeatherHour]
    days: list[WeatherDay]


class WeatherReport(WireModel):
    city: City | None
    """None: not chosen yet, and nothing is asked of the service."""
    forecast: Forecast | None
    offline: bool
    """The service did not answer: the forecast, if any, is the last known one."""


def parse_city(raw: dict[str, Any]) -> City:
    return City(
        name=raw["name"],
        region=raw.get("admin1"),
        country=raw.get("country"),
        latitude=raw["latitude"],
        longitude=raw["longitude"],
    )


def _instant(seconds: int) -> datetime:
    return datetime.fromtimestamp(seconds, UTC)


def parse_forecast(body: dict[str, Any], now: datetime, time_zone: str) -> Forecast:
    current, hourly, daily = body["current"], body["hourly"], body["daily"]
    # The chance is given for the hour that ends at each time: that of the next one is for this hour.
    chances = [*hourly["precipitation_probability"][1:], None]
    hours = [
        WeatherHour(time=_instant(time), temperature=temperature, rain_chance=chance, code=code)
        for time, temperature, chance, code in zip(
            hourly["time"], hourly["temperature_2m"], chances, hourly["weather_code"], strict=True
        )
        if temperature is not None and code is not None
    ]
    zone = ZoneInfo(time_zone)
    days = [
        WeatherDay(
            day=_instant(time).astimezone(zone).date(),
            code=code,
            low=low,
            high=high,
            wind=wind,
            sunset=_instant(sunset) if sunset and sunset != sunrise else None,
        )
        for time, code, low, high, wind, sunrise, sunset in zip(
            daily["time"],
            daily["weather_code"],
            daily["temperature_2m_min"],
            daily["temperature_2m_max"],
            daily["wind_speed_10m_max"],
            daily["sunrise"],
            daily["sunset"],
            strict=True,
        )
        if None not in (code, low, high, wind)
    ]
    return Forecast(
        fetched_at=now,
        time_zone=time_zone,
        temperature=current["temperature_2m"],
        feels_like=current["apparent_temperature"],
        code=current["weather_code"],
        is_day=bool(current["is_day"]),
        wind=current["wind_speed_10m"],
        hours=hours,
        days=days[:DAYS],
    )


def _read[M: WireModel](path: Path, model: type[M]) -> M | None:
    raw = read_json(path)
    if raw is None:
        return None
    try:
        return model.model_validate(raw)
    except ValidationError:
        log.warning("%s cannot be read", path.name)
        return None


class WeatherService:
    def __init__(
        self,
        city_path: Path,
        forecast_path: Path,
        http: httpx.Client | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._city_path = city_path
        self._forecast_path = forecast_path
        self._http = http or httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        self._clock = clock
        self._lock = threading.Lock()
        self._city = _read(city_path, City)
        self._forecast = _read(forecast_path, Forecast) if self._city else None
        self._failed_at: datetime | None = None

    def close_connection(self) -> None:
        self._http.close()

    def search_cities(self, query: str, language: str = "en") -> list[City]:
        query = query.strip()
        if len(query) < MIN_QUERY:
            return []
        params: dict[str, str | int] = {"name": query, "count": MAX_RESULTS, "language": language}
        try:
            found = json_body(send(self._http, "GET", SEARCH_URL, params=params)).get("results")
        except ServiceUnavailable as exc:
            raise ServiceError("No connection to Open-Meteo: try again later.") from exc
        return parse_each(found if isinstance(found, list) else [], parse_city, "city")

    def set_city(self, city: City | None) -> None:
        """None: no weather."""
        with self._lock:
            write_json(self._city_path, city.model_dump(mode="json", by_alias=True) if city else None)
            write_json(self._forecast_path, None)
            self._city, self._forecast, self._failed_at = city, None, None

    def report(self, time_zone: str, *, retry: bool = False) -> WeatherReport:
        """The forecast in the days of `time_zone`: the last one while it is fresh, else a new one.
        `retry`: ask again even if the service did not answer a moment ago."""
        with self._lock:
            if self._city is None:
                return WeatherReport(city=None, forecast=None, offline=False)
            now = self._clock()
            kept = self._forecast
            if kept and kept.time_zone == time_zone and _within(kept.fetched_at, now, FRESH):
                return WeatherReport(city=self._city, forecast=kept, offline=False)
            if retry or not (self._failed_at and _within(self._failed_at, now, RETRY)):
                self._ask(self._city, now, time_zone)
            return WeatherReport(
                city=self._city, forecast=self._forecast, offline=self._failed_at is not None
            )

    def _ask(self, city: City, now: datetime, time_zone: str) -> None:
        params: dict[str, str | int | float] = {
            "latitude": city.latitude,
            "longitude": city.longitude,
            "timezone": time_zone,
            "timeformat": "unixtime",
            "forecast_days": DAYS + 1,  # the last evening needs the hour after it
            "current": "temperature_2m,apparent_temperature,weather_code,is_day,wind_speed_10m",
            "hourly": "temperature_2m,precipitation_probability,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,wind_speed_10m_max,sunrise,sunset",
        }
        try:
            body = json_body(send(self._http, "GET", FORECAST_URL, params=params))
            forecast = parse_forecast(body, now, time_zone)
        except (ServiceError, KeyError, TypeError, ValueError) as exc:
            log.warning("No weather: %s", type(exc).__name__)
            self._failed_at = now
            return
        self._forecast, self._failed_at = forecast, None
        try:
            write_json(self._forecast_path, forecast.model_dump(mode="json", by_alias=True))
        except OSError:  # it is shown all the same
            log.warning("The forecast could not be saved", exc_info=True)


def _within(then: datetime, now: datetime, span: timedelta) -> bool:
    """Not when the clock was put back past `then`."""
    return timedelta(0) <= now - then < span

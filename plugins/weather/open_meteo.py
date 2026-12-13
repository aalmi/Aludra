"""Asks Open-Meteo for forecast and air quality and checks what it answers."""

from __future__ import annotations

import calendar
import datetime
import os
import re
import zoneinfo
from typing import Any

from frame_kit import inputs, net

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
# A run asks two sources one after the other, and the service ends it after 30 s: with the
# 15 s of the kit each, a slow first answer would cost the whole run.
TIMEOUT_S = 12
FORECAST_QUERY = (
    "?latitude={lat}&longitude={lon}&current=temperature_2m,weather_code,is_day,"
    "wind_speed_10m,wind_direction_10m"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,uv_index_max"
    "&hourly=temperature_2m,weather_code,is_day&forecast_hours=10"
    "&timezone=auto&forecast_days=7"
)
AIR_QUERY = (
    "?latitude={lat}&longitude={lon}&timezone=auto&current=european_aqi,alder_pollen,"
    "birch_pollen,grass_pollen,mugwort_pollen,olive_pollen,ragweed_pollen"
)
POLLEN_KINDS = ("alder", "birch", "grass", "mugwort", "olive", "ragweed")
MAX_DAYS = 7
MAX_HOURS = 10
MIN_TEMPERATURE_C = -100.0
MAX_TEMPERATURE_C = 100.0
MAX_WEATHER_CODE = 99
MAX_WIND_KMH = 500.0
FULL_CIRCLE_DEG = 360.0
MAX_UTC_OFFSET_S = 18 * 3600
ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
# Everything that fetching a foreign answer and reading its fields can raise.
FETCH_ERRORS = (net.FetchError, ValueError, KeyError, IndexError, TypeError, AttributeError)


def fetch_forecast(lat: float, lon: float) -> dict[str, Any]:
    """Fetch the forecast for a place and return `current`, `days`, `hours`, `uv_index_max`."""
    base = os.environ.get("ALUDRA_WEATHER") or FORECAST_URL
    return read_forecast(
        net.get_json(base + FORECAST_QUERY.format(lat=lat, lon=lon), timeout_s=TIMEOUT_S)
    )


def fetch_air(lat: float, lon: float) -> dict[str, Any]:
    """Fetch air quality and pollen for a place and return the `air` object."""
    base = os.environ.get("ALUDRA_AIR") or AIR_URL
    return read_air(net.get_json(base + AIR_QUERY.format(lat=lat, lon=lon), timeout_s=TIMEOUT_S))


def read_forecast(answer: Any) -> dict[str, Any]:
    """Return the forecast fields of `data` from an answer of the forecast address.

    Raises:
        ValueError: The answer has no usable current weather or not a single usable day.
    """
    document = _table(answer, "forecast")
    daily = _table(document.get("daily"), "daily")
    days = _days(daily)
    if not days:
        raise ValueError("forecast without a usable day")
    return {
        "current": _current(_table(document.get("current"), "current")),
        "days": days,
        "hours": _hours(document.get("hourly"), _clock_of(document)),
        "uv_index_max": _first_number(daily.get("uv_index_max")),
    }


def read_air(answer: Any) -> dict[str, Any]:
    """Return the `air` object from an answer of the air quality address.

    Raises:
        ValueError: The answer has no current values.
    """
    current = _table(_table(answer, "air quality").get("current"), "current")
    index = inputs.number(current.get("european_aqi"))
    return {
        "european_aqi": index if index is None or index >= 0 else None,
        "pollen": _pollen(current),
    }


def _pollen(current: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Return the kinds above 0, strongest first, None where the source has no pollen at all.

    The pollen forecast covers Europe only. Elsewhere every kind comes as null: that is no
    value, not a day without pollen, and must not be shown as one.
    """
    found = {kind: inputs.number(current.get(kind + "_pollen")) for kind in POLLEN_KINDS}
    if all(grains_m3 is None for grains_m3 in found.values()):
        return None
    pollen = [
        {"kind": kind, "grains_m3": float(grains_m3)}
        for kind, grains_m3 in found.items()
        if grains_m3 is not None and grains_m3 > 0
    ]
    return sorted(pollen, key=lambda entry: -entry["grains_m3"])


def _table(value: Any, name: str) -> dict[str, Any]:
    """Return a JSON object of the answer, or fail when the source sent something else."""
    if not isinstance(value, dict):
        raise ValueError(f"{name}: expected an object, got {type(value).__name__}")
    return value


def _temperature_c(value: Any) -> float | None:
    number = inputs.number(value)
    if number is None or not MIN_TEMPERATURE_C <= number <= MAX_TEMPERATURE_C:
        return None
    return number


def _weather_code(value: Any) -> int | None:
    number = inputs.number(value)
    if number is None or number != int(number) or not 0 <= number <= MAX_WEATHER_CODE:
        return None
    return int(number)


def _is_day(value: Any) -> bool | None:
    """Return the day flag, which the source writes as 1 or 0."""
    if isinstance(value, bool):
        return value
    return bool(value) if inputs.number(value) in (0, 1) else None


def _utc_offset(value: Any) -> int:
    """Return the offset of the place's local time, 0 when the source does not name one."""
    number = inputs.number(value)
    if number is None or number != int(number) or abs(number) > MAX_UTC_OFFSET_S:
        return 0
    return int(number)


def _clock_of(document: dict[str, Any]) -> zoneinfo.ZoneInfo | int:
    """Return how the local times of the place become Unix time: its zone, else its offset.

    The zone also holds when the clocks of the place are put forward or back within the hours
    of the forecast. The one offset of the answer is that of its first hour.
    """
    name = document.get("timezone")
    offset = _utc_offset(document.get("utc_offset_seconds"))
    if not isinstance(name, str) or "/" not in name:
        return offset
    try:
        return zoneinfo.ZoneInfo(name)
    except (ValueError, zoneinfo.ZoneInfoNotFoundError):
        return offset  # a name this device does not know: the offset must do


def _first_number(column: Any) -> float | None:
    return inputs.number(column[0]) if isinstance(column, list) and column else None


def _rows(table: dict[str, Any], keys: tuple[str, ...], limit: int) -> list[tuple[Any, ...]]:
    """Return the first rows of the named columns. No rows when a column is missing."""
    columns = [table.get(key) for key in keys]
    if not all(isinstance(column, list) for column in columns):
        return []
    return list(zip(*columns))[:limit]


def _current(current: dict[str, Any]) -> dict[str, Any]:
    result = {
        "temperature_c": _temperature_c(current.get("temperature_2m")),
        "code": _weather_code(current.get("weather_code")),
        "is_day": _is_day(current.get("is_day")),
    }
    if None in result.values():
        raise ValueError("current weather is incomplete")
    # The wind is an extra for the moving sky: without it the weather is still complete.
    result["wind_speed_kmh"] = _within(current.get("wind_speed_10m"), MAX_WIND_KMH)
    result["wind_direction_deg"] = _within(current.get("wind_direction_10m"), FULL_CIRCLE_DEG)
    return result


def _within(value: Any, highest: float) -> float | None:
    """Return a number from 0 to `highest`, None for anything else."""
    number = inputs.number(value)
    return None if number is None or not 0 <= number <= highest else float(number)


def _days(daily: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the usable days. A day with a wrong value is left out."""
    keys = ("time", "weather_code", "temperature_2m_min", "temperature_2m_max")
    days = []
    for date, code, min_c, max_c in _rows(daily, keys, MAX_DAYS):
        day = {
            "date": date if _is_iso_day(date) else None,
            "code": _weather_code(code),
            "min_c": _temperature_c(min_c),
            "max_c": _temperature_c(max_c),
        }
        if None not in day.values():
            days.append(day)
    return days


def _is_iso_day(value: Any) -> bool:
    if not isinstance(value, str) or not ISO_DAY.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _hours(hourly: Any, clock: zoneinfo.ZoneInfo | int) -> list[dict[str, Any]]:
    """Return the usable hours. An hour with a wrong value is left out."""
    if not isinstance(hourly, dict):
        return []
    keys = ("time", "temperature_2m", "weather_code", "is_day")
    hours = []
    seen: set[datetime.datetime] = set()
    for local_time, temperature, code, is_day in _rows(hourly, keys, MAX_HOURS):
        start = _local_time(local_time)
        if start is not None:
            # The hour that comes twice when the clocks go back: the second time is the later one.
            start = start.replace(fold=1) if start in seen else start
            seen.add(start)
        hour = {
            "time": None if start is None else _unix_time(start, clock),
            "hour": None if start is None else start.hour,
            "temperature_c": _temperature_c(temperature),
            "code": _weather_code(code),
            "is_day": _is_day(is_day),
        }
        if None not in hour.values():
            hours.append(hour)
    return hours


def _unix_time(local: datetime.datetime, clock: zoneinfo.ZoneInfo | int) -> int:
    if isinstance(clock, zoneinfo.ZoneInfo):
        return int(local.replace(tzinfo=clock).timestamp())
    return calendar.timegm(local.timetuple()) - clock


def _local_time(value: Any) -> datetime.datetime | None:
    """Parse the local time of the place as the source writes it (`2026-11-25T14:00`)."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        return None

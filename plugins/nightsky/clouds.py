"""How cloudy the hours of a night are forecast to be, asked from Open-Meteo.

Under a closed cover neither meteors nor aurora are to be seen, so an announcement is held
back then. The forecast is only asked when there is something to announce.
"""

from __future__ import annotations

from typing import Any

from frame_kit import inputs, net

from . import aurora

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
# Three days from midnight of Greenwich hold the coming night anywhere on earth.
QUERY = "?latitude={lat}&longitude={lon}&hourly=cloud_cover&forecast_days=3&timeformat=unixtime"
LIMIT_BYTES = 20_000
TIMEOUT_S = aurora.TIMEOUT_S  # the two share one run
HOUR_S = 3600
MAX_PERCENT = 100
# From this mean cover on the sky counts as closed. Forecasts of clouds are rough: a sky
# forecast as half covered still has gaps worth a look.
OVERCAST_FROM_PERCENT = 80


def fetch_cover(lat: float, lon: float) -> dict[int, float]:
    """Return the forecast cover in percent by the begin of each hour.

    Raises:
        net.FetchError: The source gave no answer.
        ValueError: The answer holds no hours.
    """
    address = FORECAST_URL + QUERY.format(lat=lat, lon=lon)
    answer = net.get_json(address, limit_bytes=LIMIT_BYTES, timeout_s=TIMEOUT_S)
    return read_cover(answer)


def read_cover(answer: Any) -> dict[int, float]:
    """Return the hours of an answer of the forecast address.

    Raises:
        ValueError: The answer does not have the columns asked for.
    """
    table = answer.get("hourly") if isinstance(answer, dict) else None
    times = table.get("time") if isinstance(table, dict) else None
    values = table.get("cloud_cover") if isinstance(table, dict) else None
    if not isinstance(times, list) or not isinstance(values, list):
        raise ValueError("forecast without the hours of cloud cover")
    return {hour: float(value) for hour, value in zip(times, values) if _usable(hour, value)}


def _usable(hour: Any, value: Any) -> bool:
    if isinstance(hour, bool) or not isinstance(hour, int):
        return False
    return inputs.number(value, 0, MAX_PERCENT) is not None


def described(cover: dict[int, float], begin: int, end: int) -> dict[str, Any] | None:
    """Return the mean cover of the hours a span touches, as in `data`. None without any."""
    touched = [value for hour, value in cover.items() if hour + HOUR_S > begin and hour < end]
    if not touched:
        return None
    percent = round(sum(touched) / len(touched))
    return {"percent": percent, "overcast": percent >= OVERCAST_FROM_PERCENT}

"""Asks Open-Meteo for the precipitation of the next hour and checks the answer.

The coarser source for places no radar of the Deutscher Wetterdienst sees: a weather model
in steps of 15 minutes instead of a measurement. A value is named by the end of its 15 minutes.
"""

from __future__ import annotations

from typing import Any

from frame_kit import inputs, net

from . import bright_sky

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
# The steps begin with the one that just ended, so the four of the hour need a fifth. The
# sixth costs nothing and keeps the hour whole should the source already count from the next.
QUERY = (
    "?latitude={lat}&longitude={lon}&minutely_15=precipitation"
    "&forecast_minutely_15=6&timeformat=unixtime"
)
STEP_S = 900
STEPS = 4
STEPS_PER_HOUR = 4
# More than this in 15 minutes is no rain but a wrong value.
MAX_MM = 100.0
LIMIT_BYTES = 20_000
TIMEOUT_S = bright_sky.TIMEOUT_S  # the two share one run

Bar = dict[str, Any]


def fetch_bars(lat: float, lon: float, now: int) -> list[Bar]:
    """Return the four bars from the 15 minutes of `now` on.

    Raises:
        net.FetchError: The source gave no answer.
        ValueError: The answer does not hold the whole hour.
    """
    address = FORECAST_URL + QUERY.format(lat=lat, lon=lon)
    answer = net.get_json(address, limit_bytes=LIMIT_BYTES, timeout_s=TIMEOUT_S)
    return read_bars(answer, now)


def read_bars(answer: Any, now: int) -> list[Bar]:
    """Return the bars of the hour from an answer of the forecast address.

    Raises:
        ValueError: A step of the hour is missing or its value is unusable.
    """
    table = answer.get("minutely_15") if isinstance(answer, dict) else None
    if not isinstance(table, dict):
        raise ValueError("forecast without values every 15 minutes")
    times, values = table.get("time"), table.get("precipitation")
    if not isinstance(times, list) or not isinstance(values, list):
        raise ValueError("forecast without the columns asked for")
    amounts = {end: _amount(value) for end, value in zip(times, values) if _is_time(end)}
    first_end = now - now % STEP_S + STEP_S
    bars = []
    for end in range(first_end, first_end + STEPS * STEP_S, STEP_S):
        amount = amounts.get(end)
        if amount is None:
            raise ValueError("forecast misses a step of the hour")
        bars.append({"time": end - STEP_S, "mm_h": round(amount * STEPS_PER_HOUR, 2)})
    return bars


def _is_time(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _amount(value: Any) -> float | None:
    """Return the millimetres of a step, None for anything that is no plausible amount."""
    return inputs.number(value, 0, MAX_MM)

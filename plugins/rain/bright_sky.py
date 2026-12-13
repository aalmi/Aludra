"""Asks Bright Sky for the radar forecast of the Deutscher Wetterdienst and checks the answer.

The radar product (RV) holds the precipitation of five minutes for every square kilometre:
measured, and extrapolated for the two hours after the last measurement. A frame is named by
the end of its five minutes.
"""

from __future__ import annotations

import datetime
import time
from typing import Any

from frame_kit import net

RADAR_URL = "https://api.brightsky.dev/radar"
# `plain` is a nested list of whole numbers. The source asks for it only for small boxes, and
# 1000 m to each side of the place are three by three pixels.
QUERY = "?lat={lat}&lon={lon}&distance=1000&format=plain&date={first}&last_date={last}"
STEP_S = 300
STEPS = 12
# A pixel holds hundredths of a millimetre in five minutes, at most 4095. What is larger is a
# mark of the product (no data), not rain. In millimetres an hour that is the value times 0.12.
MAX_PIXEL = 4095
MM_H_PER_PIXEL = 0.12
# Frames extrapolated from a measurement older than this are not shown as a forecast of now.
MAX_RUN_AGE_S = 1200
RUN_PREFIX = "RADARCOMP::RV::"
LIMIT_BYTES = 50_000
# A run asks two sources one after the other (radar, then the model), and the service ends it
# after 30 s: with the 15 s of the kit each, a slow first answer would cost the whole run.
TIMEOUT_S = 12

Bar = dict[str, Any]


def fetch_bars(lat: float, lon: float, now: int) -> tuple[list[Bar], int]:
    """Return the twelve bars from the five minutes of `now` on, and when the radar measured.

    Raises:
        net.FetchError: The source gave no answer.
        ValueError: The answer is no usable forecast for this hour.
    """
    first_end = now - now % STEP_S + STEP_S
    last_end = first_end + (STEPS - 1) * STEP_S
    query = QUERY.format(lat=lat, lon=lon, first=_stamp(first_end), last=_stamp(last_end))
    answer = net.get_json(RADAR_URL + query, limit_bytes=LIMIT_BYTES, timeout_s=TIMEOUT_S)
    return read_bars(answer, now)


def read_bars(answer: Any, now: int) -> tuple[list[Bar], int]:
    """Return bars and time of measurement from an answer of the radar address.

    Raises:
        ValueError: A frame of the hour is missing or unusable, the frames are no forecast
            (the clock of the device is off), or they rest on an old measurement.
    """
    frames = _frames(answer)
    first_end = now - now % STEP_S + STEP_S
    bars, runs = [], []
    for end in range(first_end, first_end + STEPS * STEP_S, STEP_S):
        if end not in frames:
            raise ValueError("radar answer misses a frame of the hour")
        pixel, run = frames[end]
        if run >= end:
            raise ValueError("radar frame is a measurement, not a forecast")
        bars.append({"time": end - STEP_S, "mm_h": round(pixel * MM_H_PER_PIXEL, 2)})
        runs.append(run)
    measured = max(runs)
    if now - measured > MAX_RUN_AGE_S:
        raise ValueError("radar forecast rests on an old measurement")
    return bars, measured


def _stamp(seconds: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def _frames(answer: Any) -> dict[int, tuple[int, int]]:
    """Return the usable frames: end of the five minutes -> (largest pixel, time of the run)."""
    records = answer.get("radar") if isinstance(answer, dict) else None
    if not isinstance(records, list):
        raise ValueError("radar answer without frames")
    frames = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        end = _seconds(record.get("timestamp"))
        run = _run(record.get("source"))
        pixel = _largest_pixel(record.get("precipitation_5"))
        if end is not None and run is not None and pixel is not None:
            frames[end] = (pixel, run)
    return frames


def _seconds(value: Any) -> int | None:
    """Return a time the source writes with its offset (`2026-11-26T01:05:00+00:00`)."""
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    return None if moment.tzinfo is None else int(moment.timestamp())


def _run(value: Any) -> int | None:
    """Return the measurement a frame was calculated from (`RADARCOMP::RV::<time>`)."""
    if not isinstance(value, str) or not value.startswith(RUN_PREFIX):
        return None
    return _seconds(value[len(RUN_PREFIX) :])


def _largest_pixel(grid: Any) -> int | None:
    """Return the largest pixel around the place, None if not one of them is a usable value.

    The largest rather than the one of the place: the frames are extrapolated, and a shower
    a kilometre away is within what such a forecast can be wrong by.
    """
    rows = grid if isinstance(grid, list) else []
    pixels = [pixel for row in rows if isinstance(row, list) for pixel in row]
    usable = [
        pixel
        for pixel in pixels
        if isinstance(pixel, int) and not isinstance(pixel, bool) and 0 <= pixel <= MAX_PIXEL
    ]
    return max(usable, default=None)

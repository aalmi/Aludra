"""Whether aurora may show at a place in a night: the Kp forecast of NOAA and what it means here.

Kp measures the unrest of the earth's magnetic field in three-hour steps, from 0 to 9, for the
whole planet. The aurora forms a ring around each magnetic pole. The more unrest, the further
the ring reaches towards the equator. NOAA's rule of thumb (README.md quotes it): its edge
stands at 66 degrees of magnetic latitude at Kp 0 and moves 2 degrees per step of Kp.

The levels are cautious on purpose: the forecast is rough, and a card that calls people out
for nothing is switched off after the third time.
"""

from __future__ import annotations

import calendar
import time
from typing import Any

from frame_kit import astro, inputs, net

from . import night as nights

FORECAST_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"
# The answer has about 7 kB. Ten times that is no forecast any more.
LIMIT_BYTES = 80_000
# A run asks two sources one after the other (Kp, then the clouds), and the service ends it
# after 30 s: with the 15 s of the kit each, a slow first answer would cost the whole run.
TIMEOUT_S = 12
ROW_S = 3 * 3600
MAX_KP = 9.0
# NOAA's rule of thumb for the edge of the ring that faces the equator.
EDGE_AT_KP_0_DEG = 66.0
EDGE_DEG_PER_KP = 2.0
# Aurora shows low above the horizon from further away. NOAA speaks of up to 1000 km (9 degrees)
# from a hilltop. Counted on is far less: with 9 degrees Berlin would be told every other week.
REACH_DEG = 2.0
# What the setting "sensitivity" adds to the Kp a level needs.
SHIFT_KP = {"cautious": 1.0, "normal": 0.0, "early": -1.0}
UNLIKELY, POSSIBLE, LIKELY = "unlikely", "possible", "likely"
# Aurora counts from nautical darkness on, the brighter kind shows through the last twilight.
DARK_BELOW_DEG = astro.NAUTICAL_DEG
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S"
TIME_LENGTH = 19
NORTH_DEG, SOUTH_DEG = 0, 180
# Roughly how wide the ring is towards the pole from its edge. Further poleward, over the polar
# cap, the ring lies towards the equator, and that is where to look.
OVAL_WIDTH_DEG = 8.0

Row = tuple[int, float]


def fetch_rows() -> list[Row]:
    """Ask NOAA for the forecast.

    Raises:
        net.FetchError: The source gave no answer.
        ValueError: The answer holds no forecast.
    """
    return read_rows(net.get_json(FORECAST_URL, limit_bytes=LIMIT_BYTES, timeout_s=TIMEOUT_S))


def read_rows(answer: Any) -> list[Row]:
    """Return the three-hour steps of an answer as (begin, Kp), oldest first.

    Entries that are no step are left out: the source has changed its shape before.

    Raises:
        ValueError: Not one usable step.
    """
    entries = answer if isinstance(answer, list) else []
    rows = sorted({row[0]: row for row in map(_row, entries) if row is not None}.values())
    if not rows:
        raise ValueError("Kp forecast without a usable step")
    return rows


def _row(entry: Any) -> Row | None:
    """Return one step of the source, None for anything that is none."""
    if not isinstance(entry, dict):
        return None
    return _checked(_moment(entry.get("time_tag")), entry.get("kp"))


def _checked(begin: Any, kp: Any) -> Row | None:
    """Return a step from its begin and its Kp when both are what they should be."""
    if isinstance(begin, bool) or not isinstance(begin, int):
        return None
    level = inputs.number(kp, 0, MAX_KP)
    return None if level is None else (begin, level)


def _moment(tag: Any) -> int | None:
    """Return a time of the source (UTC without a mark) as Unix seconds."""
    if not isinstance(tag, str):
        return None
    try:
        return calendar.timegm(time.strptime(tag[:TIME_LENGTH], TIME_FORMAT))
    except ValueError:
        return None


def kept_rows(previous: Any) -> list[Row]:
    """Return the steps an earlier `data` holds. It comes back unchecked, like foreign data."""
    aurora = previous.get("aurora") if isinstance(previous, dict) else None
    listed = aurora.get("kp") if isinstance(aurora, dict) else None
    pairs = [pair for pair in (listed if isinstance(listed, list) else []) if _is_pair(pair)]
    return sorted(row for row in (_checked(*pair) for pair in pairs) if row is not None)


def _is_pair(value: Any) -> bool:
    return isinstance(value, list) and len(value) == len(("begin", "kp"))


def needed_kp(lat: float, lon: float, sensitivity: str) -> tuple[float, float]:
    """Return the Kp from which aurora is possible and from which it is likely at a place."""
    magnetic = abs(astro.geomagnetic_latitude_deg(lat, lon))
    shift = SHIFT_KP.get(sensitivity, 0.0)
    likely = (EDGE_AT_KP_0_DEG - magnetic) / EDGE_DEG_PER_KP + shift
    return likely - REACH_DEG / EDGE_DEG_PER_KP, likely


def towards(magnetic: float, kp: float) -> int:
    """Return the compass direction of the ring of the aurora, seen from a magnetic latitude.

    Equatorward of the ring and in it, that is the magnetic pole of the own hemisphere. Poleward
    of it the other way.
    """
    edge = EDGE_AT_KP_0_DEG - EDGE_DEG_PER_KP * kp
    pole, equator = (NORTH_DEG, SOUTH_DEG) if magnetic >= 0 else (SOUTH_DEG, NORTH_DEG)
    return equator if abs(magnetic) > edge + OVAL_WIDTH_DEG else pole


def dark_span(night: nights.Night) -> tuple[int, int] | None:
    """Return begin and end of the time of a night in which aurora could be seen."""
    dark = [moment for moment, height in zip(night.times, night.sun) if height < DARK_BELOW_DEG]
    return (dark[0], dark[-1]) if dark else None


def judged(
    rows: list[Row], night: nights.Night, sensitivity: str, now: float
) -> dict[str, Any] | None:
    """Return the level for what is left of a night. None when the forecast does not cover it."""
    span = dark_span(night)
    if span is None:
        return None
    begin, end = max(span[0], int(now)), span[1]
    ahead = [row for row in rows if row[0] + ROW_S > begin and row[0] < end]
    if not ahead:
        return None
    possible, likely = needed_kp(night.lat, night.lon, sensitivity)
    highest = max(kp for _, kp in ahead)
    level = LIKELY if highest >= likely else POSSIBLE if highest >= possible else UNLIKELY
    enough = [moment for moment, kp in ahead if kp >= possible]
    magnetic = astro.geomagnetic_latitude_deg(night.lat, night.lon)
    return {
        "level": level,
        "kp_max": round(highest, 2),
        "possible_kp": round(possible, 1),
        "likely_kp": round(likely, 1),
        "magnetic_latitude": round(magnetic, 1),
        "from": max(span[0], enough[0]) if enough else None,
        "until": min(end, enough[-1] + ROW_S) if enough else None,
        "azimuth_deg": towards(magnetic, highest),
        "kp": [[moment, kp] for moment, kp in ahead],
    }

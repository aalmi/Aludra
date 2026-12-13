"""Whether a meteor shower is worth going out for in a night, and when and where to look.

The rate an observer can expect is far below the one of the tables: those hold for a perfect
sky with the radiant overhead. Here the rate is counted down, step by step of the night, for
the height of the radiant, the distance from the peak, the moon and an ordinary sky, and only
a coarse level is passed on. A wrong promise is worse than a missed night.
"""

from __future__ import annotations

import datetime
import math
from typing import Any

from frame_kit import astro

from . import night as nights
from . import showers

# Where people live the sky is not the perfect one of the tables: about a magnitude brighter,
# which hides more than half of the meteors.
ORDINARY_SKY = 0.5
# A night that only gets as dark as nautical twilight hides about half of the rest.
TWILIGHT_SKY = 0.5
# The full moon above the horizon leaves a quarter. Less of it, in proportion, more.
FULL_MOON_LOSS = 0.75
# Below this many meteors an hour in the best hour the night is not announced.
WORTHWHILE_RATE = 10.0
# The levels passed on, each from this rate an hour on.
LEVELS = ((60.0, "plenty"), (25.0, "many"), (WORTHWHILE_RATE, "some"))
# The time to watch is the one in which at least this share of the best rate is reached.
WINDOW_SHARE = 0.5
# A moon that takes more than this share of the meteors is named as a nuisance.
MOONLIT_BELOW = 0.75
# How far apart two moments are that tell whether a point of the sky climbs or sinks.
DRIFT_S = 60
FULL_TURN_DEG = 360
# Straight overhead, or seen from a pole, a point has no compass direction.
NO_DIRECTION_BELOW = 1e-9


def azimuth_deg(
    seconds: float, lat: float, lon: float, right_ascension_deg: float, declination_deg: float
) -> float:
    """Return the compass direction of a fixed point of the sky (0 north, 90 east).

    Worked out from heights alone, because the kit gives no direction: the height fixes the
    angle from north, and a point that climbs stands in the east, one that sinks in the west.
    Right to a degree. At the zenith and at the poles there is no direction. North is returned.
    """
    height = math.radians(
        astro.altitude_deg(seconds, lat, lon, right_ascension_deg, declination_deg)
    )
    latitude = math.radians(lat)
    across = math.cos(latitude) * math.cos(height)
    if abs(across) < NO_DIRECTION_BELOW:
        return 0.0
    cosine = (
        math.sin(math.radians(declination_deg)) - math.sin(latitude) * math.sin(height)
    ) / across
    from_north = math.degrees(math.acos(max(-1.0, min(1.0, cosine))))
    later = astro.altitude_deg(seconds + DRIFT_S, lat, lon, right_ascension_deg, declination_deg)
    return (
        from_north if later > math.degrees(height) else (FULL_TURN_DEG - from_north) % FULL_TURN_DEG
    )


def moon_share(night: nights.Night, position: int) -> float:
    """Return the share of the meteors the moon leaves at one step of the night."""
    if night.moon[position] <= 0:
        return 1.0
    return 1 - FULL_MOON_LOSS * night.moon_fraction


def rates(shower: showers.Shower, night: nights.Night) -> dict[int, float]:
    """Return the meteors an hour to expect at each dark step of the night, by its position."""
    sky = ORDINARY_SKY * (TWILIGHT_SKY if night.depth == nights.NAUTICAL else 1.0)
    expected = {}
    for position in night.dark_steps:
        moment = night.times[position]
        height = astro.altitude_deg(
            moment, night.lat, night.lon, shower.right_ascension_deg, shower.declination_deg
        )
        overhead = max(0.0, math.sin(math.radians(height)))
        expected[position] = (
            showers.zenith_rate_at(shower, moment) * overhead * moon_share(night, position) * sky
        )
    return expected


def level_of(rate: float) -> str | None:
    """Return the coarse level of a rate. None when it is not worth announcing."""
    return next((name for least, name in LEVELS if rate >= least), None)


def best(night: nights.Night) -> dict[str, Any] | None:
    """Return the shower worth watching in a night with its time and direction, or None."""
    day = datetime.datetime.fromtimestamp(night.dark_from, datetime.timezone.utc).date()
    found: tuple[float, showers.Shower, dict[int, float]] | None = None
    for shower in showers.SHOWERS:
        if not showers.is_active(shower, day):
            continue
        expected = rates(shower, night)
        top = max(expected.values(), default=0.0)
        if top >= WORTHWHILE_RATE and (found is None or top > found[0]):
            found = (top, shower, expected)
    return None if found is None else _described(night, *found)


def _window(expected: dict[int, float], top: float) -> tuple[int, int]:
    """Return first and last position of the run of steps around the best one that are worth it."""
    best_position = max(expected, key=lambda position: expected[position])
    first = last = best_position
    while expected.get(first - 1, 0.0) >= top * WINDOW_SHARE:
        first -= 1
    while expected.get(last + 1, 0.0) >= top * WINDOW_SHARE:
        last += 1
    return first, last


def _described(
    night: nights.Night, top: float, shower: showers.Shower, expected: dict[int, float]
) -> dict[str, Any]:
    """Return the shower of a night as it stands in `data`."""
    first, last = _window(expected, top)
    begin = max(night.dark_from, night.times[first])
    end = min(night.dark_until, night.times[last] + nights.STEP_S)
    middle = (begin + end) / 2
    radiant = (shower.right_ascension_deg, shower.declination_deg)
    shares = [moon_share(night, position) for position in range(first, last + 1)]
    return {
        "shower": shower.key,
        "peak": round(showers.peak_near(shower, middle)),
        "zenith_rate": shower.zenith_rate,
        "speed_km_s": shower.speed_km_s,
        "active_from": shower.active[0],
        "active_until": shower.active[1],
        "level": level_of(top),
        "from": begin,
        "until": end,
        "azimuth_deg": round(azimuth_deg(middle, night.lat, night.lon, *radiant)),
        "altitude_deg": round(astro.altitude_deg(middle, night.lat, night.lon, *radiant)),
        "moonlit": sum(shares) / len(shares) < MOONLIT_BELOW,
    }

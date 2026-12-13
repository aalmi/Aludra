"""The large meteor showers of the year: a small table of our own and when each has its peak.

The numbers are common astronomical knowledge, put together for this plugin (README.md says
what they were checked against). A shower peaks when the earth crosses the densest part of
its stream, that is at a fixed ecliptic longitude of the sun, not at a fixed date. The
moment shifts by about six hours a year and jumps back with every leap day. So the peak is
searched from the longitude, and no table per year is needed.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from frame_kit import astro

DAY_S = 86400
YEAR_S = 365.2422 * DAY_S
# The sun moves on by this much a day, on average.
SUN_DEG_PER_DAY = 360 / 365.2422
HALF_TURN_DEG = 180
FULL_TURN_DEG = 360
# Tables name the longitude of the sun against the stars as they stood at the begin of 2000
# (equinox J2000.0). The kit counts from the equinox of the day, which drifts against the
# stars by this much (precession). Left out, every peak would come about nine hours early by now.
J2000_S = 946_728_000
PRECESSION_DEG_PER_DAY = 1.397 / 36525
# Each step of the search lands within a hundredth of the rest. Three are plenty.
PEAK_SEARCH_STEPS = 4


@dataclass(frozen=True)
class Shower:
    """One meteor shower.

    `active` is the usual time of activity as month and day (`"MM-DD"`), `peak_longitude_deg`
    the longitude of the sun at the peak (equinox J2000.0). The radiant is the point of the
    sky the meteors seem to come from, as on a star chart, at the peak. `zenith_rate` are the
    meteors an hour one observer counts at the peak under a perfect sky with the radiant
    overhead, `speed_km_s` is how fast they enter the air. `fade_per_deg` says how quickly
    the rate falls off the peak: to a tenth over `1 / fade_per_deg` degrees of the sun's
    longitude, which is about as many days.
    """

    key: str
    active: tuple[str, str]
    peak_longitude_deg: float
    right_ascension_deg: float
    declination_deg: float
    zenith_rate: int
    speed_km_s: int
    fade_per_deg: float


SHOWERS = (
    Shower("quadrantids", ("12-28", "01-12"), 283.15, 230, 49, 80, 41, 2.5),
    Shower("lyrids", ("04-14", "04-30"), 32.3, 271, 34, 18, 49, 0.22),
    Shower("eta_aquariids", ("04-19", "05-28"), 45.5, 338, -1, 50, 66, 0.08),
    Shower("delta_aquariids", ("07-12", "08-23"), 127.0, 340, -16, 25, 41, 0.09),
    Shower("perseids", ("07-17", "08-24"), 140.0, 48, 58, 100, 59, 0.35),
    Shower("draconids", ("10-06", "10-10"), 195.4, 262, 54, 5, 20, 2.0),
    Shower("orionids", ("10-02", "11-07"), 208.0, 95, 16, 20, 66, 0.12),
    Shower("leonids", ("11-06", "11-30"), 235.27, 152, 22, 15, 71, 0.39),
    Shower("geminids", ("12-04", "12-20"), 262.2, 112, 33, 150, 35, 0.7),
    Shower("ursids", ("12-17", "12-26"), 270.7, 217, 76, 10, 33, 0.6),
)


def _off_peak_deg(shower: Shower, seconds: float) -> float:
    """Return how far the sun is from the longitude of the peak, from -180 (before) to 180."""
    drift = (seconds - J2000_S) / DAY_S * PRECESSION_DEG_PER_DAY
    longitude = astro.sun_longitude_deg(seconds) - drift
    ahead = (longitude - shower.peak_longitude_deg + HALF_TURN_DEG) % FULL_TURN_DEG
    return ahead - HALF_TURN_DEG


def peak_near(shower: Shower, seconds: float) -> float:
    """Return the peak closest to a moment (at most half a year away), right to a few minutes."""
    moment = seconds
    for _ in range(PEAK_SEARCH_STEPS):
        moment -= _off_peak_deg(shower, moment) / SUN_DEG_PER_DAY * DAY_S
    return moment


def next_peak(shower: Shower, after: float) -> float:
    """Return the first peak that is not over at `after`."""
    peak = peak_near(shower, after)
    return peak if peak >= after else peak_near(shower, peak + YEAR_S)


def zenith_rate_at(shower: Shower, seconds: float) -> float:
    """Return the rate under a perfect sky at a moment: the one of the peak, faded with distance."""
    faded: float = shower.zenith_rate * 10 ** (
        -shower.fade_per_deg * abs(_off_peak_deg(shower, seconds))
    )
    return faded


def is_active(shower: Shower, day: datetime.date) -> bool:
    """Tell whether a day lies in the shower's time of activity (which may span New Year)."""
    first, last = shower.active
    today = day.strftime("%m-%d")
    return first <= today <= last if first <= last else today >= first or today <= last


def upcoming(after: float, count: int) -> list[dict[str, Any]]:
    """Return the next peaks of the year, the nearest first."""
    peaks = sorted(
        ((next_peak(shower, after), shower) for shower in SHOWERS), key=lambda found: found[0]
    )
    return [
        {"shower": shower.key, "peak": round(peak), "zenith_rate": shower.zenith_rate}
        for peak, shower in peaks[:count]
    ]

"""Sun and moon for data parts: rise and set, twilight, phase, heights, the subsolar point.

    from frame_kit import astro

    rise, down = astro.sun_times(52.52, 13.405, datetime.date.today()) or (None, None)

Formulas of low precision, taken over from the first service: good for a picture frame, not
for navigation. Every function names its precision. All times are Unix seconds, all angles
degrees. Latitudes count north, longitudes east.

The constants of `sun_times` and of the mean orbit of the moon in `moon_phase_deg` are those of
SunCalc 1.9.0 (https://github.com/mourner/suncalc), "Copyright (c) 2014, Vladimir Agafonkin",
under the BSD 2-Clause License. Its text, with the conditions and the disclaimer, is in
LICENSES/BSD-2-Clause.txt and on the device in /usr/local/share/doc/aludra/BSD-2-Clause.txt.
The position of the sun (`_sun_longitude`, `_sun_equatorial`) follows the approximate solar
coordinates of the US Naval Observatory.
"""

from __future__ import annotations

import datetime
import math
import time

UNIX_EPOCH_JD = 2440587.5
J2000_JD = 2451545.0
DAY_S = 86400.0
HOUR_S = 3600
# Height of the sun's centre at rise and set: refraction plus the radius of the disc.
SUN_HORIZON_DEG = -0.833
# Heights of the sun's centre at which the three kinds of twilight begin and end.
CIVIL_DEG = -6
NAUTICAL_DEG = -12
ASTRONOMICAL_DEG = -18
# The geomagnetic pole of the northern hemisphere. It drifts slowly: look it up every few
# years (World Magnetic Model) and correct these two numbers.
GEOMAGNETIC_POLE_LAT_DEG = 80.7
GEOMAGNETIC_POLE_LON_DEG = -72.7
MOON_STEP_S = 600
BISECTIONS = 12
PHASE_SEARCH_HOURS = 24 * 31
# Halving the hour in which a phase is reached six times narrows it down to under a minute.
PHASE_BISECTIONS = 6


def _days_since_j2000(seconds: float) -> float:
    return seconds / DAY_S + UNIX_EPOCH_JD - J2000_JD


def _sin(degrees: float) -> float:
    return math.sin(math.radians(degrees))


def _cos(degrees: float) -> float:
    return math.cos(math.radians(degrees))


def _asin_deg(sine: float) -> float:
    """Return the angle of a sine that rounding may have pushed a hair beyond 1."""
    return math.degrees(math.asin(max(-1.0, min(1.0, sine))))


def _sidereal_deg(d: float) -> float:
    """Return the sidereal time at Greenwich as an angle, not reduced to one turn."""
    return 280.46061837 + 360.98564736629 * d


def sun_times(
    lat: float, lon: float, day: datetime.date, horizon_deg: float = SUN_HORIZON_DEG
) -> tuple[float, float] | None:
    """Return when the sun climbs above and sinks below a height on a day, right to a minute.

    Without `horizon_deg` these are sunrise and sunset. With `CIVIL_DEG`, `NAUTICAL_DEG` or
    `ASTRONOMICAL_DEG` dawn and dusk. None if the sun does not cross that height on that day
    (polar day and polar night, bright summer nights). Near the poles the times are rougher.
    `day` is a calendar day of the device's time zone: the times are those around the highest
    point of the sun that comes nearest to noon of that day. The constants are those of SunCalc
    1.9.0 (see the top of this file).
    """
    j = _solar_noon_day(lon, day) - lon / 360.0
    m = math.radians((357.5291 + 0.98560028 * j) % 360)
    c = 1.9148 * math.sin(m) + 0.02 * math.sin(2 * m) + 0.0003 * math.sin(3 * m)
    lam = math.radians((math.degrees(m) + c + 180 + 102.9372) % 360)
    noon = J2000_JD + j + 0.0053 * math.sin(m) - 0.0069 * math.sin(2 * lam)
    declination = math.asin(math.sin(lam) * math.sin(math.radians(23.4397)))
    phi = math.radians(lat)
    cos_w = (_sin(horizon_deg) - math.sin(phi) * math.sin(declination)) / (
        math.cos(phi) * math.cos(declination)
    )
    if abs(cos_w) > 1:
        return None
    w = math.degrees(math.acos(cos_w)) / 360.0
    return ((noon - w - UNIX_EPOCH_JD) * DAY_S, (noon + w - UNIX_EPOCH_JD) * DAY_S)


def _solar_noon_day(lon: float, day: datetime.date) -> int:
    """Return the number of the day since 1 January 2000 whose solar noon belongs to `day`.

    The sun stands highest at a longitude about `lon / 15` hours before noon at Greenwich.
    Counting the day at Greenwich is right wherever the zone keeps within 12 hours of that.
    Where it does not (Samoa, Tonga, Kiribati: UTC+13 and +14 east of the date line), the
    sun's noon of the Greenwich day falls on the next local day. The noon nearest to local
    noon is the one of the day asked for.
    """
    local_noon = datetime.datetime(day.year, day.month, day.day, 12).timestamp()
    return round(_days_since_j2000(local_noon) + lon / 360.0)


def _sun_anomaly_deg(d: float) -> float:
    return 357.529 + 0.98560028 * d


def _sun_longitude(d: float) -> float:
    """Return the ecliptic longitude of the sun, not reduced to one turn."""
    anomaly = _sun_anomaly_deg(d)
    return 280.460 + 0.98564736 * d + 1.915 * _sin(anomaly) + 0.020 * _sin(2 * anomaly)


def _sun_equatorial(d: float) -> tuple[float, float]:
    """Return right ascension and declination of the sun."""
    lam = _sun_longitude(d)
    eps = 23.439 - 0.00000036 * d
    right_ascension = math.degrees(math.atan2(_cos(eps) * _sin(lam), _cos(lam))) % 360
    return right_ascension, _asin_deg(_sin(eps) * _sin(lam))


def sun_longitude_deg(seconds: float) -> float:
    """Return the ecliptic longitude of the sun (0 at the March equinox), right to 0.01 degrees."""
    return _sun_longitude(_days_since_j2000(seconds)) % 360


def subsolar_point(seconds: float) -> tuple[float, float]:
    """Return latitude and longitude where the sun is in the zenith, right to a few 0.01 degrees."""
    d = _days_since_j2000(seconds)
    right_ascension, declination = _sun_equatorial(d)
    return declination, (right_ascension - _sidereal_deg(d) % 360 + 540) % 360 - 180


def altitude_deg(
    seconds: float, lat: float, lon: float, right_ascension_deg: float, declination_deg: float
) -> float:
    """Return the height above the horizon of a fixed point of the sky.

    The point is named as on a star chart (the radiant of a meteor shower, a star). As right as
    the place given for the point: precession is not applied, so a point of a chart for the year
    2000 comes out up to about 0.4 degrees off in 2026 (a degree in the 2080s). Without
    refraction, which lifts what stands at the horizon by about half a degree.
    """
    hour_angle = _sidereal_deg(_days_since_j2000(seconds)) + lon - right_ascension_deg
    return _asin_deg(
        _sin(lat) * _sin(declination_deg) + _cos(lat) * _cos(declination_deg) * _cos(hour_angle)
    )


def sun_altitude_deg(seconds: float, lat: float, lon: float) -> float:
    """Return the height of the sun's centre above the horizon, right to about 0.1 degrees.

    Without refraction: at sunrise and sunset it is `SUN_HORIZON_DEG`, not 0.
    """
    right_ascension, declination = _sun_equatorial(_days_since_j2000(seconds))
    return altitude_deg(seconds, lat, lon, right_ascension, declination)


def moon_phase_deg(seconds: float) -> float:
    """Return the angle between moon and sun (0 = new, 180 = full moon), right to a degree."""
    d = _days_since_j2000(seconds)
    sun_anomaly = _sun_anomaly_deg(d)
    # The mean orbit of the moon (218.316, 134.963, 93.272 and their rates) and the term 6.289 are
    # those of SunCalc 1.9.0 (see the top of this file).
    mm, dd, ff = 134.963 + 13.064993 * d, 297.850 + 12.190749 * d, 93.272 + 13.229350 * d
    moon = (
        218.316
        + 13.176396 * d
        + 6.289 * _sin(mm)
        + 1.274 * _sin(2 * dd - mm)
        + 0.658 * _sin(2 * dd)
        + 0.214 * _sin(2 * mm)
        - 0.186 * _sin(sun_anomaly)
        - 0.114 * _sin(2 * ff)
    )
    return (moon - _sun_longitude(d)) % 360


def illuminated_fraction(phase_deg: float) -> float:
    """Return the lit part of the moon's disc for a phase angle, from 0 (new) to 1 (full)."""
    return (1 - math.cos(math.radians(phase_deg))) / 2


def _moon_ecliptic(t: float) -> tuple[float, float, float]:
    """Return longitude, latitude and parallax of the moon, `t` in Julian centuries."""
    longitude = (
        218.32
        + 481267.881 * t
        + 6.29 * _sin(135.0 + 477198.87 * t)
        - 1.27 * _sin(259.3 - 413335.36 * t)
        + 0.66 * _sin(235.7 + 890534.22 * t)
        + 0.21 * _sin(269.9 + 954397.74 * t)
        - 0.19 * _sin(357.5 + 35999.05 * t)
        - 0.11 * _sin(186.5 + 966404.03 * t)
    )
    latitude = (
        5.13 * _sin(93.3 + 483202.02 * t)
        + 0.28 * _sin(228.2 + 960400.89 * t)
        - 0.28 * _sin(318.3 + 6003.15 * t)
        - 0.17 * _sin(217.6 - 407332.21 * t)
    )
    parallax = (
        0.9508
        + 0.0518 * _cos(135.0 + 477198.87 * t)
        + 0.0095 * _cos(259.3 - 413335.36 * t)
        + 0.0078 * _cos(235.7 + 890534.22 * t)
        + 0.0028 * _cos(269.9 + 954397.74 * t)
    )
    return longitude, latitude, parallax


def moon_altitude_deg(seconds: float, lat: float, lon: float) -> float:
    """Return the height of the moon above the horizon. 0 is the moment of rise or set.

    Refraction and parallax are already taken off. Right to about 0.3 degrees.
    """
    d = _days_since_j2000(seconds)
    lam, bet, parallax = _moon_ecliptic(d / 36525.0)
    eps = 23.439 - 0.0000004 * d
    x = _cos(bet) * _cos(lam)
    y = _cos(eps) * _cos(bet) * _sin(lam) - _sin(eps) * _sin(bet)
    z = _sin(eps) * _cos(bet) * _sin(lam) + _cos(eps) * _sin(bet)
    right_ascension, declination = math.degrees(math.atan2(y, x)), math.degrees(math.asin(z))
    altitude = altitude_deg(seconds, lat, lon, right_ascension, declination)
    return altitude - (0.7275 * parallax - 0.5667)


def _horizon_crossing(before: float, after: float, lat: float, lon: float) -> float:
    """Narrow down, to a few seconds, when the moon crosses the horizon between two times."""
    below_before = moon_altitude_deg(before, lat, lon) < 0
    for _ in range(BISECTIONS):
        middle = (before + after) / 2
        if (moon_altitude_deg(middle, lat, lon) < 0) == below_before:
            before = middle
        else:
            after = middle
    return after


def moon_times(lat: float, lon: float, day: datetime.date) -> tuple[float | None, float | None]:
    """Return moonrise and moonset on a day of the device's time zone, right to a few minutes.

    Either is None when the moon does not rise or set on that day.
    """
    # From midnight to midnight of the calendar: a day of 23 or 25 hours (change to and from
    # summer time) ends when it really ends.
    start = time.mktime(day.timetuple())
    end = time.mktime((day + datetime.timedelta(days=1)).timetuple())
    rise = down = None
    before, was_below = start, moon_altitude_deg(start, lat, lon) < 0
    while before < end:
        now = min(before + MOON_STEP_S, end)
        is_below = moon_altitude_deg(now, lat, lon) < 0
        if is_below != was_below:
            crossing = _horizon_crossing(before, now, lat, lon)
            if was_below and rise is None:
                rise = crossing
            elif not was_below and down is None:
                down = crossing
        before, was_below = now, is_below
    return rise, down


def next_phase(after: float, target_deg: float) -> float:
    """Return the next time the moon reaches a phase angle by `moon_phase_deg`, to a minute.

    Searched hour by hour, then narrowed down within the hour. Against the real sky it is right
    to about two hours all the same: the time the moon needs for the degree the phase angle is
    right to.

    Raises:
        ValueError: The phase is not reached within 31 days (longer than any lunar month).
    """
    earlier = after
    before = _phase_distance(after, target_deg)
    for _ in range(PHASE_SEARCH_HOURS):
        later = earlier + HOUR_S
        distance = _phase_distance(later, target_deg)
        if distance < before:  # jumped over 360: the target was passed within this hour
            return _phase_reached(earlier, later, target_deg)
        earlier, before = later, distance
    raise ValueError(f"moon phase {target_deg} not reached within 31 days")


def _phase_distance(seconds: float, target_deg: float) -> float:
    """Return how many degrees the phase angle is past the target (0 up to 360)."""
    return (moon_phase_deg(seconds) - target_deg) % 360


def _phase_reached(earlier: float, later: float, target_deg: float) -> float:
    """Narrow down when the phase passes the target between two times less than a turn apart."""
    start = _phase_distance(earlier, target_deg)
    for _ in range(PHASE_BISECTIONS):
        middle = (earlier + later) / 2
        if _phase_distance(middle, target_deg) < start:
            later = middle
        else:
            earlier = middle
    return later


def geomagnetic_latitude_deg(lat: float, lon: float) -> float:
    """Return the latitude of a place as counted from the geomagnetic pole.

    The edge of the aurora follows this latitude, not the one of the map. Right to 0.1
    degrees for the pole of the constants. The pole wanders, and the real field is no
    exact dipole.
    """
    pole_lat, pole_lon = GEOMAGNETIC_POLE_LAT_DEG, GEOMAGNETIC_POLE_LON_DEG
    return _asin_deg(_sin(lat) * _sin(pole_lat) + _cos(lat) * _cos(pole_lat) * _cos(lon - pole_lon))

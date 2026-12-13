"""The coming night at a place: when it is dark, and where sun and moon stand meanwhile.

A night is looked at as the day from one highest point of the sun to the next, in steps of
ten minutes. That needs no special cases: a bright summer night simply has no dark step, and
a polar night is dark from the first to the last.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Callable

from frame_kit import astro

DAY_S = 86400
HALF_DAY_S = DAY_S // 2
STEP_S = 600
STEPS = DAY_S // STEP_S
# The sun crosses a degree of longitude in this many seconds.
SECONDS_PER_DEGREE = 240
# A crossing between two steps is narrowed down to a few seconds.
BISECTIONS = 8
ASTRONOMICAL, NAUTICAL = "astronomical", "nautical"
# How deep the sun has to stand for a night to count as dark: fully, or at least so far that
# the brighter stars and meteors show.
DEPTHS = ((ASTRONOMICAL, astro.ASTRONOMICAL_DEG), (NAUTICAL, astro.NAUTICAL_DEG))
# From this long after the sun's highest point the coming night is spoken of: the afternoon.
SHOW_AFTER_NOON_S = 2 * 3600

Height = Callable[[float], float]


@dataclass(frozen=True)
class Night:
    """One night: its steps from noon to noon with the heights of sun and moon, and its darkness.

    `depth` says how dark it gets (`ASTRONOMICAL` or `NAUTICAL`), `dark_from` and `dark_until`
    bound that darkness. `sunset` and `sunrise` are None where the sun does not cross the
    horizon. `moon_fraction` is the lit part of the moon's disc in the middle of the darkness.
    """

    lat: float
    lon: float
    times: tuple[int, ...]
    sun: tuple[float, ...]
    moon: tuple[float, ...]
    depth: str
    dark_from: int
    dark_until: int
    sunset: int | None
    sunrise: int | None
    moon_fraction: float

    @property
    def dark_steps(self) -> list[int]:
        """Return the positions of the steps that lie in the darkness."""
        return [
            position
            for position, moment in enumerate(self.times)
            if self.dark_from <= moment <= self.dark_until
        ]

    @property
    def show_from(self) -> int:
        """Return the moment of the afternoon from which this night is the coming one."""
        return self.times[0] + SHOW_AFTER_NOON_S

    def moon_up(self) -> list[list[int]]:
        """Return the spans between dusk and dawn in which the moon is above the horizon."""
        first = self.dark_from if self.sunset is None else self.sunset
        last = self.dark_until if self.sunrise is None else self.sunrise
        spans = []
        for begin, end in _spans(self.times, self.moon, self._moon_height):
            if end > first and begin < last:
                spans.append([max(begin, first), min(end, last)])
        return spans

    def _moon_height(self, seconds: float) -> float:
        return astro.moon_altitude_deg(seconds, self.lat, self.lon)

    def described(self) -> dict[str, Any]:
        """Return the night as it stands in `data`."""
        return {
            "sunset": self.sunset,
            "sunrise": self.sunrise,
            "dark_from": self.dark_from,
            "dark_until": self.dark_until,
            "depth": self.depth,
            "show_from": self.show_from,
            "moon": {
                "illuminated_percent": round(self.moon_fraction * 100),
                "up": self.moon_up(),
            },
        }


def noon_before(lon: float, seconds: float) -> int:
    """Return the last highest point of the sun at a longitude, right to a quarter of an hour."""
    offset = round(HALF_DAY_S - lon * SECONDS_PER_DEGREE)
    return int((seconds - offset) // DAY_S) * DAY_S + offset


def coming(lat: float, lon: float, now: float) -> Night | None:
    """Return the night that is running or comes next. None when it does not get dark."""
    noon = noon_before(lon, now)
    night = of_day(lat, lon, noon)
    over = now - noon > HALF_DAY_S if night is None else night.dark_until <= now
    return of_day(lat, lon, noon + DAY_S) if over else night


def of_day(lat: float, lon: float, noon: int) -> Night | None:
    """Return the night after a highest point of the sun. None when the sun stays too high."""
    times = tuple(noon + step * STEP_S for step in range(STEPS + 1))
    sun = tuple(astro.sun_altitude_deg(moment, lat, lon) for moment in times)

    def below(limit_deg: float) -> list[list[int]]:
        """Return the spans in which the sun stands below a height."""
        depths = [limit_deg - height for height in sun]
        return _spans(times, depths, lambda s: limit_deg - astro.sun_altitude_deg(s, lat, lon))

    for depth, limit_deg in DEPTHS:
        dark = below(limit_deg)
        if not dark:
            continue
        dark_from, dark_until = dark[0][0], dark[-1][1]
        down = below(astro.SUN_HORIZON_DEG)
        sunset = down[0][0] if down and down[0][0] > times[0] else None
        sunrise = down[-1][1] if down and down[-1][1] < times[-1] else None
        moon = tuple(astro.moon_altitude_deg(moment, lat, lon) for moment in times)
        phase_deg = astro.moon_phase_deg((dark_from + dark_until) / 2)
        lit = astro.illuminated_fraction(phase_deg)
        return Night(lat, lon, times, sun, moon, depth, dark_from, dark_until, sunset, sunrise, lit)
    return None


def _spans(times: tuple[int, ...], heights: Sequence[float], height_at: Height) -> list[list[int]]:
    """Return the spans in which a height is above zero, their ends narrowed down to seconds."""
    spans: list[list[int]] = []
    for position, height in enumerate(heights):
        above = height > 0
        was_above = position > 0 and heights[position - 1] > 0
        if above and not was_above:
            before = times[max(position - 1, 0)]
            begin = times[0] if position == 0 else _crossing(before, times[position], height_at)
            spans.append([begin, times[-1]])
        elif was_above and not above:
            spans[-1][1] = _crossing(times[position - 1], times[position], height_at)
    return spans


def _crossing(before: float, after: float, height_at: Height) -> int:
    """Narrow down when a height crosses zero between two moments."""
    above_before = height_at(before) > 0
    for _ in range(BISECTIONS):
        middle = (before + after) / 2
        if (height_at(middle) > 0) == above_before:
            before = middle
        else:
            after = middle
    return round(after)

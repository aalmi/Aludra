"""Stand-ins for the sources of the plugin `nightsky` and the places its tests look from.

`kp.json` is the answer of NOAA's forecast address, recorded on 26 November 2026 at 7:19 UTC,
`cloud_cover.json` the one of Open-Meteo for Berlin from the same morning. Other forecasts
are written into answers of the same shape.
"""

from __future__ import annotations

import calendar
import json
import time
from pathlib import Path
from typing import Any, TypeVar

from plugins.nightsky import night as nights
from plugins.nightsky import source
from tests.lib.plugin_testing import SourceCase

T = TypeVar("T")
Place = dict[str, Any]
DATA = Path(__file__).with_name("data")
KP = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"
CLOUDS = "https://api.open-meteo.com/v1/forecast"
HOUR_S = 3600
DAY_S = 86400
KP_STEP_S = 3 * HOUR_S
BERLIN: Place = {"name": "Berlin", "lat": 52.52, "lon": 13.405}
MUNICH: Place = {"name": "München", "lat": 48.14, "lon": 11.58}
STOCKHOLM: Place = {"name": "Stockholm", "lat": 59.33, "lon": 18.07}
TROMSO: Place = {"name": "Tromsø", "lat": 69.65, "lon": 18.96}
SYDNEY: Place = {"name": "Sydney", "lat": -33.87, "lon": 151.21}
HOBART: Place = {"name": "Hobart", "lat": -42.88, "lon": 147.33}
QUITO: Place = {"name": "Quito", "lat": -0.18, "lon": -78.47}
REST = {"enabled": True, "from": "23:00", "until": "07:00"}


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> int:
    """Return a moment of UTC as Unix seconds."""
    return calendar.timegm((year, month, day, hour, minute, 0))


# Afternoons before nights the tests look at (Berlin's summer time is UTC+2, winter UTC+1).
PERSEIDS_2026 = utc(2026, 8, 12, 13)  # new moon
PERSEIDS_2027 = utc(2027, 8, 12, 13)  # a bright moon that sets an hour after midnight
GEMINIDS_2026 = utc(2026, 12, 13, 14)
GEMINIDS_2027 = utc(2027, 12, 14, 14)  # full moon, up all night
ORDINARY = utc(2026, 11, 26, 14)  # no shower near its peak


def recorded(name: str) -> Any:
    """Return a recorded answer of a source."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def sure(value: T | None) -> T:
    """Return a value a test counts on. The test fails where it is missing."""
    if value is None:
        raise AssertionError("a value was expected here")
    return value


def maybe_night_at(place: Place, now: int) -> nights.Night | None:
    """Return the coming night at a place, None where it does not get dark."""
    return nights.coming(place["lat"], place["lon"], now)


def night_at(place: Place, now: int) -> nights.Night:
    """Return the coming night at a place where it gets dark."""
    return sure(maybe_night_at(place, now))


def local(seconds: float) -> str:
    """Return a moment as day and time of the device, for comparing at a glance."""
    return time.strftime("%d.%m. %H:%M", time.localtime(seconds))


def kp_answer(
    now: int, usual: float, special: dict[int, float] | None = None
) -> list[dict[str, Any]]:
    """Return an answer of NOAA from a day before `now` to three days after it.

    Every three hours hold `usual`, except the ones `special` names by their begin.
    """
    first = now - now % KP_STEP_S - DAY_S
    return [
        {
            "time_tag": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(begin)),
            "kp": (special or {}).get(begin, usual),
            "observed": "observed" if begin < now else "predicted",
            "noaa_scale": None,
        }
        for begin in range(first, first + 4 * DAY_S, KP_STEP_S)
    ]


def cloud_answer(now: int, percent: int) -> dict[str, Any]:
    """Return an answer of Open-Meteo: three days of hours with the same cloud cover."""
    first = now - now % DAY_S
    hours = list(range(first, first + 3 * DAY_S, HOUR_S))
    return {
        "hourly_units": {"time": "unixtime", "cloud_cover": "%"},
        "hourly": {"time": hours, "cloud_cover": [percent] * len(hours)},
    }


class NightCase(SourceCase):
    """Base: the frame stands in Berlin on an ordinary afternoon. Calm forecast, clear sky."""

    SOURCE = source
    SETTINGS = {"meteors": True, "aurora": True, "sensitivity": "normal", "clouds": True}  # noqa: RUF012 - read only
    CONTEXT = {"place": BERLIN, "night": REST}  # noqa: RUF012 - read only

    def setUp(self) -> None:
        """Set the clock to an ordinary afternoon and let both sources answer."""
        super().setUp()
        self.at(ORDINARY)

    def at(self, now: int, kp: float = 2.0, clouds: int = 10) -> None:
        """Move the clock and let the sources answer for that moment."""
        self.now = now
        self.kp(kp)
        self.clouds(clouds)

    def kp(self, usual: float, special: dict[int, float] | None = None) -> None:
        """Let NOAA forecast `usual` for every three hours, except those `special` names."""
        self.answer(KP, kp_answer(self.now, usual, special))

    def clouds(self, percent: int) -> None:
        """Let Open-Meteo forecast this cloud cover for every hour."""
        self.answer(CLOUDS, cloud_answer(self.now, percent))

    def answer(self, url: str, answer: Any) -> None:
        """Set what a source answers: a JSON value, or bytes, an HTTP status or an error."""
        self.network.answers[url] = self.encoded(answer)

    @staticmethod
    def encoded(answer: Any) -> Any:
        """Return an answer as the network hands it out. Status, error and bytes stay."""
        if isinstance(answer, (int, bytes, Exception)):
            return answer
        return json.dumps(answer).encode()

    def data(self, **more: Any) -> dict[str, Any]:
        """Return `data` of one fetch."""
        data: dict[str, Any] = self.fetch(**more)["data"]
        return data

    def asked(self) -> list[str]:
        """Return which sources the last fetch asked, in order."""
        names = {KP: "kp", CLOUDS: "clouds"}
        return [names[url.split("?")[0]] for url in self.network.requests]

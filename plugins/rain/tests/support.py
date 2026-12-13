"""Stand-ins for the two sources of the rain plugin: recorded answers and invented rain.

`radar.json` and `forecast.json` are answers of the real sources for Berlin, recorded on
26 November 2026 at 1:03 and 1:06 UTC on a dry night. Rain is written into answers of the
same shape.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from plugins.rain import source
from tests.lib.plugin_testing import SourceCase

DATA = Path(__file__).with_name("data")
RADAR = "https://api.brightsky.dev/radar"
FORECAST = "https://api.open-meteo.com/v1/forecast"
BERLIN = {"name": "Berlin", "lat": 52.52, "lon": 13.405}
# No radar of the Deutscher Wetterdienst reaches Vienna.
VIENNA = {"name": "Wien", "lat": 48.21, "lon": 16.37}
RECORDED_RADAR_AT = 1_795_655_031
RECORDED_FORECAST_AT = 1_795_655_166
RADAR_STEP_S = 300
FORECAST_STEP_S = 900
DRY = [0] * 12


def recorded(name: str) -> Any:
    """Return a recorded answer of a source."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def stamp(seconds: int) -> str:
    """Return a time the way Bright Sky writes it."""
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(seconds))


def radar_answer(now: int, pixels: list[Any], run_before_s: int = 300) -> dict[str, Any]:
    """Return an answer of the radar: one frame per entry of `pixels` from the hour of `now` on.

    An entry is the value of the pixel of the place or a whole grid. The frames are
    extrapolated from a measurement `run_before_s` before the five minutes of `now` began.
    """
    first_end = now - now % RADAR_STEP_S + RADAR_STEP_S
    run = first_end - RADAR_STEP_S - run_before_s
    frames = []
    for position, pixel in enumerate(pixels):
        grid = pixel if isinstance(pixel, list) else [[0, 0, 0], [0, pixel, 0], [0, 0, 0]]
        frames.append({
            "timestamp": stamp(first_end + position * RADAR_STEP_S),
            "source": "RADARCOMP::RV::" + stamp(run),
            "precipitation_5": grid,
        })  # fmt: skip
    return {"radar": frames, "bbox": [415, 783, 417, 785]}


def forecast_answer(now: int, amounts_mm: list[Any]) -> dict[str, Any]:
    """Return an answer of Open-Meteo: the step that just ended and one per entry after it."""
    first = now - now % FORECAST_STEP_S
    times = [first + position * FORECAST_STEP_S for position in range(len(amounts_mm) + 1)]
    return {
        "minutely_15_units": {"time": "unixtime", "precipitation": "mm"},
        "minutely_15": {"time": times, "precipitation": [0.0, *amounts_mm]},
    }


class RainCase(SourceCase):
    """Base: the frame stands in Berlin, both sources answer with a dry hour."""

    SOURCE = source
    SETTINGS = {"only_rain": True, "alert_min": "15"}  # noqa: RUF012 - read only
    CONTEXT = {"place": BERLIN}  # noqa: RUF012 - read only

    def setUp(self) -> None:
        """Let both sources answer for the moment the clock stands at."""
        super().setUp()
        self.radar(DRY)
        self.forecast([0.0] * 5)

    def radar(self, answer: Any, **more: Any) -> None:
        """Set what the radar answers: pixels of the frames, or an answer, status or error."""
        if isinstance(answer, list):
            answer = radar_answer(self.now, answer, **more)
        self.network.answers[RADAR] = self.encoded(answer)

    def forecast(self, answer: Any) -> None:
        """Set what Open-Meteo answers: millimetres of the steps, or an answer, status or error."""
        if isinstance(answer, list):
            answer = forecast_answer(self.now, answer)
        self.network.answers[FORECAST] = self.encoded(answer)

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
        names = {RADAR: "radar", FORECAST: "forecast"}
        return [names[url.split("?")[0]] for url in self.network.requests]

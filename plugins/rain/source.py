"""Data part of the plugin `rain`: the rain of the next hour at the place of the frame.

Within reach of the radars of the Deutscher Wetterdienst it asks Bright Sky for the radar
forecast. Everywhere else, and when the radar gives nothing usable, it asks Open-Meteo for a coarser
forecast from a weather model. How often it asks is laid down in README.md.
"""

from __future__ import annotations

import time
from typing import Any

from frame_kit import inputs, net

from . import bright_sky, coverage, open_meteo, spells

RADAR, MODEL = "dwd_radar", "open_meteo"
# While the hour is dry the source is asked half as often: rain that then turns up at the
# end of the hour is still seen 50 minutes ahead.
DRY_REFRESH_S = 600
SECONDS_PER_MINUTE = 60
# The key of the sentence in `messages` of plugin.json. The service shows it in the language of
# the frame.
SETUP_PLACE = "place"

Data = dict[str, Any]


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the bars of the next hour and its spells of rain for the place of the frame."""
    place = inputs.place(request["context"].get("place"))
    if place is None:
        return {"setup": SETUP_PLACE}
    now = int(time.time())
    data = _radar(place, now) if coverage.has_radar(place["lat"], place["lon"]) else None
    if data is None:
        data = _forecast(place["lat"], place["lon"], now)
    data = {"place": place, **data, "fetched": now}
    return {"data": data} if data["spells"] else {"data": data, "next_s": DRY_REFRESH_S}


def _radar(place: dict[str, float], now: int) -> Data | None:
    """Return the radar forecast, None when the radar gives nothing usable right now."""
    try:
        bars, measured = bright_sky.fetch_bars(place["lat"], place["lon"], now)
    except (net.FetchError, ValueError) as error:
        # Standard output ends up in the log of the service. The coarser source steps in.
        print(f"rain: no radar forecast, asking the weather model instead: {error}")
        return None
    return _described(RADAR, bright_sky.STEP_S, bars, measured)


def _forecast(lat: float, lon: float, now: int) -> Data:
    """Return the forecast of the weather model. A failure is a failed fetch."""
    return _described(MODEL, open_meteo.STEP_S, open_meteo.fetch_bars(lat, lon, now), None)


def _described(source: str, step_s: int, bars: list[Data], measured: int | None) -> Data:
    return {
        "source": source,
        "step_min": step_s // SECONDS_PER_MINUTE,
        "measured": measured,
        "bars": bars,
        "spells": spells.of_bars(bars, step_s),
    }

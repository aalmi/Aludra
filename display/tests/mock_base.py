"""The example state the mock service starts from: the moment, the device and the cast.

Part of display/tests/mock_service.py (see there). Everything is invented (place Berlin, the
network Lakeview).
"""

from __future__ import annotations

from typing import Any

from display.tests import mock_settings, mock_update

NOW = 1782288576  # Wed 24 June 2026, 10:09:36 in Berlin: the moment all reference pictures show
# Cast of the reference pictures, user's order. Others join a scenario by id.
REFERENCE_CAST = ("clock", "weather", "stocks", "news", "waste", "sky")
BASE: dict[str, Any] = {
    "device": {
        "name": "aludra", "software": "2026.11.0", "brightness": 70, "update": mock_update.BASE,
        "brightness_adjustable": True, "night": False, "screen": "on",
        "night_rest": {"enabled": True, "from": "23:00", "until": "07:00"}, "rotation": 0,
        "clock_synchronised": True, "battery": {"percent": 99, "charging": True, "warning": None},
        "last_start": {"at": NOW - 7200, "previous_end": "restart_update", "previous_end_at": None},
        "wifi": {"present": True, "connected": True, "ssid": "Lakeview", "signal": 71,
                 "address": "192.168.0.42",
                 "known": [{"ssid": "Lakeview", "secured": True, "hidden": False,
                            "last_connected": 1795590000, "current": True}]},
        "storage": {"free_mb": 5320, "card": "sd"}, "diagnosis": None, "time_zone": "Europe/Berlin",
    },
    "context": {"place": {"name": "Berlin", "lat": 52.52, "lon": 13.405}, "country": "DE",
                "language": "de"}, "language": {"ask": False, "available": mock_settings.LANGUAGES},
    "slideshow": {"interval_s": 10, "shuffle": False, "fit": "contain", "caption": True,
                  "transition": True, "fullscreen": False, "fullscreen_zoom": True,
                  "fullscreen_clock": False,
                  "fullscreen_schedule": {"enabled": False, "from": "18:00", "until": "23:00"},
                  "photos": {"count": 8, "internal": 8, "revision": 1},
                  "pinned": None, "suggestions": [],
                  "place_names": {"enabled": True, "service": "", "ask": False}},
    "layout": {"bar_side": "right", "clock": "plain", "main": "photos"},
    "pairing": {"code": None, "expires": None, "remaining_ms": None, "link": False, "devices": []},
}  # fmt: skip

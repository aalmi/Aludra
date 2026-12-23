"""Whether the photos use the whole screen right now: the switch, its schedule, the button.

`fullscreen` is the switch. With `fullscreen_schedule` it counts only from `fullscreen_from`
until `fullscreen_until`. Equal times mean the whole day. The button of the frame asks for one
or the other at once (`fullscreen_now`): with a schedule that holds until the schedule next
changes anyway (`fullscreen_held`), without one it is the switch itself. While the switch is
off no schedule counts, and the button does not bring an old one back.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from . import day_window

NOW, HELD = "fullscreen_now", "fullscreen_held"
DEFAULTS: dict[str, Any] = {
    "fullscreen": False,
    # The zoom and the time count only on the whole screen.
    "fullscreen_zoom": True,
    "fullscreen_clock": False,
    "fullscreen_schedule": False,
    "fullscreen_from": "18:00",
    "fullscreen_until": "23:00",
    HELD: None,
}
# A new choice in the settings ends what the button asked for. In another time zone the schedule
# changes at another moment.
CHOICES = (
    "fullscreen",
    "fullscreen_schedule",
    "fullscreen_from",
    "fullscreen_until",
    "time_zone",
)
# No two changes of a schedule lie further apart (a day with the hour of the summer time). What
# is held for longer comes from a clock that was wrong.
LONGEST_S = 25 * 3600


def scheduled(core: Mapping[str, Any]) -> bool:
    """Tell whether the full screen comes and goes with the time of day."""
    differ = core["fullscreen_from"] != core["fullscreen_until"]
    return bool(core["fullscreen"] and core["fullscreen_schedule"] and differ)


def shows(core: Mapping[str, Any], at: float) -> bool:
    """Tell whether the photos use the whole screen at the moment `at` (Unix time)."""
    if not scheduled(core):
        return bool(core["fullscreen"])
    held = core[HELD]
    if held and 0 < held["until"] - at <= LONGEST_S:
        return bool(held["on"])
    start, end = core["fullscreen_from"], core["fullscreen_until"]
    return day_window.inside(start, end, time.localtime(at))


def chosen(wanted: Mapping[str, Any], core: Mapping[str, Any], at: float) -> dict[str, Any]:
    """Return the core settings to store for `wanted`, which may hold what the button asks for."""
    result = dict(wanted)
    if any(key in result for key in CHOICES):
        result[HELD] = None
    if NOW not in result:
        return result
    show = result.pop(NOW)
    after = {**core, **result}
    if scheduled(after):
        edge = day_window.next_edge(after["fullscreen_from"], after["fullscreen_until"], at)
        return {**result, HELD: {"on": show, "until": int(edge)}}
    if show and not after["fullscreen"]:
        result["fullscreen_schedule"] = False
    return {**result, "fullscreen": show, HELD: None}


def view(core: Mapping[str, Any], at: float) -> dict[str, Any]:
    """Return the fields of the state: the schedule, and what holds right now."""
    schedule = {
        "enabled": core["fullscreen_schedule"],
        "from": core["fullscreen_from"],
        "until": core["fullscreen_until"],
    }
    return {"fullscreen_schedule": schedule, NOW: shows(core, at)}

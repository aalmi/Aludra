"""The full screen of the mock service: worked out by the code of the service."""

from __future__ import annotations

from typing import Any

from service.frame_service import fullscreen


def _core(show: dict[str, Any]) -> dict[str, Any]:
    schedule = show["fullscreen_schedule"]
    return {
        "fullscreen": show["fullscreen"],
        "fullscreen_schedule": schedule["enabled"],
        "fullscreen_from": schedule["from"],
        "fullscreen_until": schedule["until"],
        fullscreen.HELD: show.get(fullscreen.HELD),
    }


def chosen(show: dict[str, Any], wanted: dict[str, Any], now: int) -> dict[str, Any]:
    """Return the settings to store for `wanted`, as the service does.

    What the button asks for stays under the name it is sent with (`mock_settings.SETTINGS`).
    """
    core = fullscreen.chosen(wanted, _core(show), now)
    if fullscreen.HELD in core:
        core[fullscreen.NOW] = core.pop(fullscreen.HELD)
    return core


def completed(show: dict[str, Any], now: int) -> None:
    """Put what holds right now into the slideshow of a state, and leave out what is not in it."""
    show[fullscreen.NOW] = fullscreen.shows(_core(show), now)
    show.pop(fullscreen.HELD, None)

#!/usr/bin/env python3
"""Measures the photos on the device: with the bar, on the whole screen, with the slow zoom.

Run on the tablet as root, beside measure_views.py, whose figures and columns it uses:

    scp display/tools/measure_views.py display/tools/measure_photos.py root@aludra.local:/root/
    ssh -t root@aludra.local python3 /root/measure_photos.py [--seconds 40]

Every photo stands for a minute meanwhile, so that no change of the photo lies in a measurement of
the zoom. Afterwards the slideshow gets its old settings back, also after Ctrl-C or when the
connection breaks off. The limit for the
display with moving content is 30 percent of one core (disp%).
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
from typing import Any

import measure_views as views  # type: ignore[import-not-found] # beside this file

STAND_S = 60
# Settling and measuring together: the rest of the minute is for the restart of the display.
LONGEST_S = 52
ENDINGS = (signal.SIGINT, signal.SIGHUP, signal.SIGTERM)
PLAIN = {"fullscreen": False, "fullscreen_zoom": False, "fullscreen_clock": False}
FULL = PLAIN | {"fullscreen": True}
CASES: tuple[tuple[str, dict[str, bool]], ...] = (
    ("with bar", PLAIN),
    ("full", FULL),
    ("full zoom", FULL | {"fullscreen_zoom": True}),
    ("zoom clock", FULL | {"fullscreen_zoom": True, "fullscreen_clock": True}),
)
CHANGED = ("interval_s", *PLAIN)


def change(service: str, settings: dict[str, Any]) -> None:
    """Change settings of the frame."""
    views.request(service, "POST", "/api/v2/settings", settings)


def stop(*_: object) -> None:
    """End the measuring as Ctrl-C does."""
    raise KeyboardInterrupt


def shows_full(service: str) -> bool:
    """Whether the photos take the whole screen right now."""
    return bool(views.request(service, "GET", "/api/v2/state")["slideshow"]["fullscreen_now"])


def put_back(service: str, before: dict[str, Any], held: bool | None) -> None:
    """Restore the settings and the display. Nothing interrupts that any more.

    `held` is what the button of the frame had asked for against the schedule, None if nothing.
    It is asked for again only if the schedule still wants the opposite.
    """
    for ending in ENDINGS:
        signal.signal(ending, signal.SIG_IGN)
    try:
        change(service, before)
        if held is not None and shows_full(service) != held:
            change(service, {"fullscreen_now": held})
    finally:
        views.restart_display(measuring=False)


def measure(options: argparse.Namespace, windows: list[views.Window]) -> None:
    """Measure every case, each from the beginning of a photo."""
    for name, settings in CASES:
        change(options.service, settings)
        views.restart_display(measuring=True)
        window = views.measure(options.service, "photos", options.seconds, options.settle)
        window.view = name
        windows.append(window)
        print(views.table(windows).splitlines()[-1], flush=True)


def main() -> int:
    """Measure the photos and put everything back as it was."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--seconds", type=int, default=40, help="measured per case (default 40)")
    parser.add_argument("--settle", type=int, default=10, help="wait after opening (default 10)")
    parser.add_argument("--service", default="http://127.0.0.1", help="address of the service")
    options = parser.parse_args()
    if os.geteuid() != 0:
        print("error: run as root on the device (it restarts the display)", file=sys.stderr)
        return 1
    if options.settle + options.seconds > LONGEST_S:
        parser.error(
            f"--settle and --seconds together at most {LONGEST_S}: a photo stands a minute"
        )
    state = views.request(options.service, "GET", "/api/v2/state")
    before = {key: state["slideshow"][key] for key in CHANGED}
    before["fullscreen_schedule"] = state["slideshow"]["fullscreen_schedule"]["enabled"]
    before["main"] = state.get("layout", {}).get("main") or "photos"
    windows: list[views.Window] = []
    held = None
    for ending in ENDINGS:
        signal.signal(ending, stop)
    try:
        # The same settings once more end what the button had asked for: a difference shows it.
        change(options.service, before)
        if shows_full(options.service) != state["slideshow"]["fullscreen_now"]:
            held = bool(state["slideshow"]["fullscreen_now"])
        change(options.service, {"interval_s": STAND_S, "fullscreen_schedule": False})
        measure(options, windows)
    except KeyboardInterrupt:
        print("interrupted, putting everything back", file=sys.stderr)
    finally:
        put_back(options.service, before, held)
    print()
    print(views.table(windows))
    return 0


if __name__ == "__main__":
    sys.exit(main())

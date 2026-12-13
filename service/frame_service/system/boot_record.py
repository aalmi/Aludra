"""How the run before each start of the service ended, kept on the data area (the boot record).

The journal of the device lives in memory: after a restart nobody can tell why the tablet was
off. So at every start the service appends one line to `starts.jsonl` (the last 50 starts)
saying how the run before ended. One write per start. Nothing is written regularly:

- `end.json` (the end marker) is written once, at the moment a run ends in order: when the
  service asks for a restart or shutdown (settings, power button), and when systemd stops the
  service (SIGTERM) without such a request: a restart from outside, or the end of a crash loop.
- When the battery watch (battery.py) announces that the frame switches off for an empty
  battery, the marker says `battery_empty`, at first only as a note: a run that ends in order
  afterwards writes its own end over it. Once the service switches off for that reason, it is
  the end.
- At the next start: a marker of the run before tells its end. Without one the run ended
  unexpectedly. The kernel's boot id tells a crash of the service alone (same boot) from an
  end of the whole device.

What cannot be told apart: a power cut with a charged battery, a hang of the device and a
crash of the kernel are all `unexpected`. A battery that empties before the watch announces
the shutdown (two readings half a minute apart at 5 % or less), or while the service is not
running, is `unexpected` too. A battery that was nearly empty and then charged again before a
crash still reads `battery_empty`.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import files, journal
from ..write_window import WriteWindow
from .status import Battery

STARTS_FILE = "starts.jsonl"
END_FILE = "end.json"
KEPT_STARTS = 50
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")
# A shutdown asked this soon after holding the power button answers the question it opened
# (the surface lets the question stand for 30 s).
POWER_QUESTION_S = 60.0
LINE_MAX = 400

# How a run ended, as `device.last_start.previous_end` names it.
RESTART_SETTINGS = "restart_settings"
SHUTDOWN_SETTINGS = "shutdown_settings"
SHUTDOWN_POWER_BUTTON = "shutdown_power_button"
# The sealed system restarts into an update in the night (update_switch.py). The update from
# the card, which is gone, wrote it too: old records may name it from then.
RESTART_UPDATE = "restart_update"
STOPPED = "stopped"
BATTERY_EMPTY = "battery_empty"
CRASHED = "crashed"
UNEXPECTED = "unexpected"
FIRST = "first"
# Ends a marker may name. The others are concluded at the next start.
MARKED = (RESTART_SETTINGS, SHUTDOWN_SETTINGS, SHUTDOWN_POWER_BUTTON, RESTART_UPDATE, STOPPED)


@dataclass(frozen=True)
class Start:
    """One line of the record: a start and how the run before it ended."""

    run: str
    at: int
    boot: str
    battery: int | None
    previous_end: str
    previous_end_at: int | None

    def line(self) -> str:
        """Return the start as one line of JSON."""
        return json.dumps(self.__dict__, ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def parsed(cls, line: str) -> Start | None:
        """Return the start of a line, or None for a line that is not one (cut by a power loss)."""
        try:
            fields = json.loads(line)
            start = cls(**fields) if isinstance(fields, dict) else None
        except (ValueError, TypeError):
            return None
        usable = start is not None and isinstance(start.run, str) and isinstance(start.at, int)
        return start if usable else None


def read_starts(data: Path) -> list[Start]:
    """Return the recorded starts, oldest first. [] if there is no record yet."""
    try:
        text = (data / STARTS_FILE).read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        journal.note("boot record: read starts", error, missing_ok=True)
        return []
    found = (Start.parsed(line) for line in text.splitlines() if line.strip())
    return [start for start in found if start is not None]


def read_end(data: Path) -> dict[str, Any]:
    """Return the end marker ({} without one): `run`, `end`, `at`."""
    path = data / END_FILE
    return files.read_json_object(path) if path.exists() else {}


def write_end(data: Path, run: str, end: str, at: int) -> None:
    """Write the end marker of `run`. The caller has made the data area writable."""
    marker = json.dumps({"run": run, "end": end, "at": at}, separators=(",", ":"))
    files.write_atomic(data / END_FILE, marker + "\n")


def previous_end(last: Start | None, marker: dict[str, Any], boot: str) -> tuple[str, int | None]:
    """Conclude how the run of `last` ended from the marker and the boot id of this start."""
    if last is None:
        return FIRST, None
    marked = marker.get("run") == last.run and marker.get("end") in (*MARKED, BATTERY_EMPTY)
    if marked:
        at = marker.get("at")
        return str(marker["end"]), at if isinstance(at, int) else None
    same_boot = boot != "" and boot == last.boot
    return (CRASHED if same_boot else UNEXPECTED), None


def read_boot_id(path: Path = BOOT_ID) -> str:
    """Return the kernel's id of this boot, "" where there is none (not Linux)."""
    try:
        return path.read_text(encoding="ascii").strip()
    except OSError as error:
        journal.note("boot record: boot id", error, missing_ok=True)
        return ""


class BootRecord:
    """Records this start and, once, how this run ends."""

    def __init__(  # noqa: PLR0913 - the sources of time and of the boot id are for tests
        self,
        data: Path,
        window: WriteWindow,
        battery: Callable[[], Battery | None],
        *,
        boot_id: Callable[[], str] = read_boot_id,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the record of the data area `data`. Nothing is read or written yet."""
        self._data = data
        self._window = window
        self._battery = battery
        self._boot_id = boot_id
        self._clock = clock
        self._monotonic = monotonic
        self._question_at: float | None = None
        self._lock = threading.Lock()
        self._run = secrets.token_hex(8)
        self._ended = ""  # the end this run has written, "" while none
        self._battery_final = False  # BATTERY_EMPTY is the end, not only a note of a low battery
        self.last_start: Start | None = None

    def record_start(self) -> Start:
        """Append the line of this start (one write). Return it."""
        starts = read_starts(self._data)
        boot = self._boot_id()
        battery = self._battery()
        end, end_at = previous_end(starts[-1] if starts else None, read_end(self._data), boot)
        start = Start(
            self._run, int(self._clock()), boot, battery.percent if battery else None, end, end_at
        )
        kept = [*starts[-(KEPT_STARTS - 1) :], start]
        text = "".join(entry.line()[:LINE_MAX] + "\n" for entry in kept)
        try:
            with self._window:
                self._data.mkdir(parents=True, exist_ok=True)  # a fresh data area
                files.write_atomic(self._data / STARTS_FILE, text)
        except OSError as error:
            journal.note("boot record: write start", error)
        self.last_start = start
        journal.log(f"boot record: the run before ended: {end}")
        return start

    def note_end(self, end: str) -> None:
        """The service asks for this end (restart, shutdown): it is written now, once."""
        self._write(end, replace=True)

    def note_power_question(self) -> None:
        """Holding the power button has asked the surfaces whether to switch off."""
        self._question_at = self._monotonic()

    def note_shutdown(self) -> None:
        """A surface asks to switch off: the answer to the power button, else the settings."""
        asked = self._question_at
        answered = asked is not None and self._monotonic() - asked < POWER_QUESTION_S
        self.note_end(SHUTDOWN_POWER_BUTTON if answered else SHUTDOWN_SETTINGS)

    def note_battery_shutdown(self) -> None:
        """The service switches off because the battery is empty: that end stands.

        Unlike the note of a low battery it is not replaced when systemd then stops the
        service. Only an end the service asks for afterwards replaces it.
        """
        self._write(BATTERY_EMPTY, replace=True)
        with self._lock:
            self._battery_final = True

    def note_stopped(self) -> None:
        """The service is stopped from outside (SIGTERM): written unless this run ended already."""
        self._write(STOPPED, replace=False)

    def _write(self, end: str, replace: bool) -> None:
        with self._lock:
            provisional = self._ended == BATTERY_EMPTY and not self._battery_final
            known = self._ended != "" and not provisional
            if known and not replace:
                return
            try:
                with self._window:
                    write_end(self._data, self._run, end, int(self._clock()))
            except OSError as error:
                journal.note("boot record: write end", error)
                return
            self._ended = end

    def note_battery_low(self) -> None:
        """The frame is about to switch off for an empty battery: noted once, as a note only."""
        if self._ended == "":
            self._write(BATTERY_EMPTY, replace=False)

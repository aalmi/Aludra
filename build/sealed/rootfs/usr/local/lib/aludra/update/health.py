#!/usr/bin/python3
"""The health report of the sealed system (docs/updates.md), aludra-health.service.

GRUB counts the starts of a slot (build/grub.sh). They end when this marks the running slot good
(`rauc status mark-good booted`), and that happens only when the device is healthy:
- the data area is mounted,
- moving the data of an older version did not fail (aludra-data.service),
- the service answers on its port,
- the display runs and has drawn its first frame.
A new slot that does not get there is passed over at the next start, and the device falls back. A
slot that was healthy before (noted as <slot>_PROVEN in grubenv, done here) gets three starts.

The first start after an update (update/trial.json names the slot, aludra-update-switch wrote
it) has three minutes. If it is not healthy by then the device restarts at once, and GRUB starts
the system that ran before. A hang is ended by the watchdog of the hardware the same way. Any
other start waits as long as it takes: its slot has been good before, and only a restart passes
it over.

After marking good, the outcome of an update is noted on the data area (update/result.json):
`updated` when its slot runs, and a version of the project becomes the lowest an update may have
from now on (update/versions.py). When the other slot had its try and did not get there:
`try_again` the first time (the update waits again in pending.json, unless this report found the
start unhealthy), `fell_back` after that. The version of a failed update goes into
update/failed-versions and its slot is marked bad. The settings page tells of both, and
neither update/check.py nor update/pre-install take a failed version of the project again.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves its folder out
import versions  # beside this file

DATA = Path("/srv/aludra")
UPDATE = DATA / "update"
COMMAND_LINE = Path("/proc/cmdline")
GRUBENV = "/run/aludra/esp/EFI/BOOT/grubenv"
SERVICE = "http://127.0.0.1/"
# The time a first start after an update has, from the start of service and display. Longer only
# where the hardware is emulated (build/vm_update.py gives its systems a drop-in).
# How often a new system may start without getting healthy before its update counts as failed
TRIES = 2
TRIAL_S = float(os.environ.get("ALUDRA_HEALTH_TRIAL_S", "180"))
PAUSE_S = 10.0
MARK_PAUSE_MAX_S = 60.0
OK = 200
# What the display writes into the journal when it drew its first frame (frame_stats.cpp)
FIRST_FRAME = "first frame"
SLOTS = ("A", "B")

Run = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a program and keep what it printed."""
    return subprocess.run(command, capture_output=True, text=True, check=False)


def say(text: str) -> None:
    """Write a line for the journal."""
    print(f"aludra-health: {text}", flush=True)


def running_slot() -> str:
    """Return the slot GRUB started (rauc.slot), '' without one."""
    for word in COMMAND_LINE.read_text(encoding="utf-8").split():
        if word.startswith("rauc.slot="):
            return word.split("=", 1)[1]
    return ""


def answers(url: str = SERVICE) -> bool:
    """Tell whether the service answers on its port."""
    try:
        with urllib.request.urlopen(url, timeout=5) as answer:  # noqa: S310 # a fixed local address
            return bool(answer.status == OK)
    except (OSError, urllib.error.URLError):
        return False


def missing(command: Run = run) -> list[str]:
    """Return the first thing that keeps the device from being healthy, [] when it is.

    The cheap questions first: the device asks every ten seconds while it starts.
    """
    display = "aludra-display.service"
    if not os.path.ismount(DATA):
        return ["the data area is not mounted"]
    if command(["systemctl", "is-failed", "--quiet", "aludra-data.service"]).returncode == 0:
        return ["moving the data failed"]
    if command(["systemctl", "is-active", "--quiet", display]).returncode != 0:
        return ["the display does not run"]
    if not answers():
        return ["the service does not answer"]
    journal = command(["journalctl", "-b", "-o", "cat", "--no-pager", "-u", display]).stdout
    if FIRST_FRAME not in journal:
        return ["the display has not drawn yet"]
    return []


def read_json(path: Path) -> dict[str, Any]:
    """Return the object a file of the data area holds, {} without one."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


def write_json(path: Path, content: dict[str, Any]) -> None:
    """Write a file of the data area whole or not at all."""
    fresh = path.with_name(path.name + ".new")
    fresh.write_text(json.dumps(content) + "\n", encoding="utf-8")
    with fresh.open("rb") as file:
        os.fsync(file.fileno())
    fresh.replace(path)


def wait_until_healthy(trial: bool, check: Callable[[], list[str]] | None = None) -> bool:
    """Wait for health. Return False when a trial start is not healthy after TRIAL_S."""
    begin, told = time.monotonic(), ""
    while True:
        found = check() if check else missing()
        if not found:
            return True
        if "; ".join(found) != told:
            told = "; ".join(found)
            say(f"not yet healthy: {told}")
        if trial and time.monotonic() - begin > TRIAL_S:
            return False
        time.sleep(PAUSE_S)


def environment(command: Run = run) -> dict[str, str]:
    """Return what grubenv holds (through update/grubenv.py), {} if it cannot be read."""
    listed = command(["grub-editenv", GRUBENV, "list"])
    pairs = (line.split("=", 1) for line in listed.stdout.splitlines() if "=" in line)
    return dict(pairs) if listed.returncode == 0 else {}


def note(result: str, version: str, now: Callable[[], float]) -> None:
    """Write what became of the last update (update/result.json)."""
    write_json(UPDATE / "result.json", {"result": result, "version": version, "at": int(now())})


def failed_try(trial: dict[str, Any], running: str, command: Run, now: Callable[[], float]) -> None:
    """The new system had its try and did not get there: once more, or given up.

    A start the health report itself found unhealthy has failed for good. A start that ended
    otherwise (a hang, or the power went) cannot be told apart from a power cut: it gets a second
    try, the next night.
    """
    slot, version = trial["slot"], str(trial.get("version", ""))
    tries = int(trial.get("tries", 0)) + 1
    if not trial.get("unhealthy") and tries < TRIES:
        again = {k: v for k, v in trial.items() if k != "unhealthy"} | {"tries": tries}
        write_json(UPDATE / "pending.json", again)
        note("try_again", version, now)
        say(f"update to {version} on slot {slot} did not start, it tries again")
        return
    command(["rauc", "status", "mark-bad", "other"])
    with (UPDATE / "failed-versions").open("a", encoding="utf-8") as failed:
        failed.write(version + "\n")
    note("fell_back", version, now)
    say(f"update to {version} on slot {slot} failed, slot {running} runs again")


def note_outcome(running: str, command: Run = run, now: Callable[[], float] = time.time) -> None:
    """Note what became of an update that had its try, if one did."""
    trial = read_json(UPDATE / "trial.json")
    slot, version = trial.get("slot"), str(trial.get("version", ""))
    if slot not in SLOTS:
        return
    if slot == running:
        note("updated", version, now)
        if trial.get("project") is True:  # no step back below it (update/versions.py)
            versions.raise_noted(versions.INSTALLED, version, UPDATE)
        (UPDATE / "pending.json").unlink(missing_ok=True)  # one a power cut left behind
        say(f"update to {version} on slot {slot} is good")
    else:
        grub = environment(command)
        if grub.get(f"{slot}_OK") != "1":
            say(f"the switch to slot {slot} did not happen, the update still waits")
        elif grub.get(f"{slot}_TRY") in ("1", "2", "3"):
            failed_try(trial, running, command, now)
        else:
            return  # switched, but not tried yet: nothing to tell
    (UPDATE / "trial.json").unlink(missing_ok=True)


def proven(running: str, command: Run = run) -> None:
    """Note in grubenv that the running slot was healthy: GRUB gives it three starts from now on."""
    if environment(command).get(f"{running}_PROVEN") != "1":
        command(["grub-editenv", GRUBENV, "set", f"{running}_PROVEN=1"])


def mark_good(command: Run = run) -> None:
    """Mark the running slot good, as often as it takes.

    A healthy system that stays unmarked would be passed over at the next start. RAUC answers over
    D-Bus, and on a busy start the call can run out of time (seen in the VM): ask again, ever later.
    """
    attempt = 0
    while True:
        marked = command(["rauc", "status", "mark-good", "booted"])
        if marked.returncode == 0:
            return
        attempt += 1
        say(f"rauc status mark-good failed ({attempt}): {marked.stderr.strip()}")
        time.sleep(min(PAUSE_S * attempt, MARK_PAUSE_MAX_S))


def main(command: Run = run) -> int:
    """Wait for health, then mark the slot good. Restart a trial start that does not get there."""
    running = running_slot()
    if running not in SLOTS:
        say("GRUB named no slot (rauc.slot): nothing to mark")
        return 0
    trial = read_json(UPDATE / "trial.json").get("slot") == running
    if not wait_until_healthy(trial, lambda: missing(command)):
        unhealthy = read_json(UPDATE / "trial.json") | {"unhealthy": True}
        write_json(UPDATE / "trial.json", unhealthy)  # failed for good, no second try
        say(
            f"slot {running} is not healthy {TRIAL_S:.0f} s into its first start: back to the other"
        )
        command(["systemctl", "reboot"])
        return 1
    mark_good(command)
    say(f"slot {running} is healthy and marked good")
    proven(running, command)
    note_outcome(running, command)
    return 0


if __name__ == "__main__":
    sys.exit(main())

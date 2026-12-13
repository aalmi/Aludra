"""The files of the updates on the data area and in /run, as the sealed system writes them.

Written by the programs of the sealed system (build/sealed/rootfs/usr/local/lib/aludra/update/,
docs/updates.md), read here:
- update/pending.json: an update written into the free slot waits (post-install),
- update/check.json: what came of the last look into the channel or at a card (check.py),
- update/result.json: what became of the last update after its start (health.py),
- update/own-source, update/own-keys/: the developer option (by hand),
- /run/aludra/update-busy.json: a look or an installation runs right now (check.py),
- /run/aludra/update-card.json: the bundle on the card, as RAUC read it (check.py card-look).
Written by the service:
- update/settings.json: channel and automatic updates (check.py reads them), and whether the
  choice of the channel was revealed on the frame (`channel_shown`),
- update/choice.json: when the owner wants the waiting version: tonight, now or later. It is
  the answer to the question on the frame too: a version with a choice is not asked about again.
  "Later" holds for seven days, then it counts as tonight,
- update/hint-seen.json: the outcome of an update whose hint over the photo a touch put away.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .. import files

UPDATE = "update"
PENDING = "pending.json"
CHECK = "check.json"
RESULT = "result.json"
SETTINGS = "settings.json"
CHOICE = "choice.json"
SEEN = "hint-seen.json"
OWN_SOURCE = "own-source"
OWN_KEYS = "own-keys"
BUSY = "update-busy.json"
CARD = "update-card.json"
TONIGHT, NOW, LATER = "tonight", "now", "later"
WHEN = (TONIGHT, NOW, LATER)
CHANNELS = ("stable", "beta")
MODES = ("install", "notify", "off")
TEXT_MAX = 200
# How long "later" holds off an update: after it the device installs it the next night
LATER_S = 7 * 24 * 3600


def read(path: Path) -> dict[str, Any]:
    """Return the object a file holds, {} without one or if it is damaged."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return content if isinstance(content, dict) else {}


def text(value: object) -> str | None:
    """Return a short text of a file, None for anything else."""
    return value[:TEXT_MAX] if isinstance(value, str) and value else None


def first_line(path: Path) -> str | None:
    """Return the first line of a small text file, None without one."""
    try:
        with path.open(encoding="utf-8", errors="replace") as file:
            return text(file.read(TEXT_MAX + 1).strip().split("\n")[0].strip())
    except OSError:
        return None


def chosen(update: Path) -> tuple[str, str]:
    """Return channel and automatic updates as the owner chose them (as check.py reads them)."""
    found = read(update / SETTINGS)
    channel, mode = found.get("channel"), found.get("automatic")
    return (
        channel if channel in CHANNELS else "stable",
        mode if mode in MODES else "install",
    )


def channel_shown(update: Path) -> bool:
    """Tell whether the choice of the channel was revealed on the frame (seven taps)."""
    return read(update / SETTINGS).get("channel_shown") is True


def choose_settings(update: Path, channel: str, mode: str, shown: bool | None = None) -> None:
    """Keep channel and automatic updates for check.py. `shown` None keeps the reveal."""
    update.mkdir(parents=True, exist_ok=True)
    content: dict[str, object] = {"channel": channel, "automatic": mode}
    if channel_shown(update) if shown is None else shown:
        content["channel_shown"] = True
    files.write_atomic(update / SETTINGS, json.dumps(content) + "\n")


def _choice(update: Path, version: str | None) -> dict[str, object] | None:
    found = read(update / CHOICE)
    if version is None or found.get("version") != version or found.get("when") not in WHEN:
        return None
    return found


def later_until(update: Path, version: str | None) -> int | None:
    """Return when "later" for this version ends (Unix time), None if it was not chosen."""
    found = _choice(update, version)
    at = found.get("at") if found else None
    if found is None or found["when"] != LATER or not isinstance(at, int):
        return None
    return at + LATER_S


def when(update: Path, version: str | None, now: float | None = None) -> str | None:
    """Return when the owner wants this version, None while nobody chose for it.

    "Later" that is older than seven days counts as tonight: the version is not asked about
    again, it starts in the next night.
    """
    found = _choice(update, version)
    if found is None:
        return None
    until = later_until(update, version)
    if until is not None and (time.time() if now is None else now) >= until:
        return TONIGHT
    return str(found["when"])


def hint_seen(update: Path, at: int) -> bool:
    """Tell whether a touch put away the hint of the update that ended at `at`."""
    return read(update / SEEN).get("at") == at


def see_hint(update: Path, at: int) -> None:
    """Note that a touch put away the hint of the update that ended at `at`."""
    update.mkdir(parents=True, exist_ok=True)
    files.write_atomic(update / SEEN, json.dumps({"at": at}) + "\n")


def choose(update: Path, version: str, moment: str) -> None:
    """Keep when the owner wants this version. It answers the question about it as well."""
    update.mkdir(parents=True, exist_ok=True)
    content = {"version": version, "when": moment, "at": int(time.time())}
    files.write_atomic(update / CHOICE, json.dumps(content) + "\n")


def waiting_version(update: Path) -> str | None:
    """Return the version of the update that waits in the free slot, None without one."""
    return text(read(update / PENDING).get("version")) if (update / PENDING).is_file() else None

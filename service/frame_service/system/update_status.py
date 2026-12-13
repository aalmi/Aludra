"""What the surfaces learn of the updates: `device.update` of the state.

Only the sealed system has two slots and takes updates (docs/updates.md). The service knows
it by the program that switches to an update (`aludra-update-switch`). A device of the old
layout gets `installable: false` and nothing else: there is nothing it could do.

Everything is read from the files the sealed system writes (update_files.py), at every look:
they are a handful of small files, and what the programs of the system write shows at once.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import update_files as names
from .update_files import first_line, read, text

# How long the frame tells of an update that ran or failed, after its start, at most: the next
# touch of the screen puts the hint away
HINT_S = 24 * 3600
# A note of a running look older than this was left by a program that did not end (check.py
# gives an installation 4 hours, systemd ends it after 5)
BUSY_MAX_S = 5 * 3600
CARD_RESULTS = ("available", "up_to_date", "waiting", "too_old", "failed_before", "refused")
LAST_RESULTS = ("updated", "try_again", "fell_back")


def empty(version: str | None) -> dict[str, Any]:
    """Return `device.update` of a device that takes no updates."""
    return {
        "installable": False, "version": version, "automatic": None, "channel": None,
        "busy": None, "check": None, "waiting": None, "available": None, "last": None,
        "card": None, "own": None, "question": None, "hint": None, "channel_shown": False,
    }  # fmt: skip


class UpdateStatus:
    """Reads what the sealed system wrote about its updates and puts it together for the state."""

    def __init__(self, data: Path, run: Path, system_version: Path, switch: Path) -> None:
        """Read below `data` and `run` (/run/aludra). `switch` is there on a sealed system."""
        self.update = data / names.UPDATE
        self._run, self._system_version, self._switch = run, system_version, switch
        self.now: Callable[[], float] = time.time
        # The bundles on the card when last looked at (names), for the look of RAUC at them
        self.card_bundles: tuple[str, ...] = ()

    @property
    def installable(self) -> bool:
        """Tell whether this device takes updates: the sealed system with its two slots."""
        return self._switch.is_file()

    def version(self) -> str | None:
        """Return the version of the running system as its build named it (`SYSTEM_VERSION`)."""
        return first_line(self._system_version)

    def busy(self) -> dict[str, Any] | None:
        """Return what runs right now: a look or an installation, None while nothing does."""
        found = read(self._run / names.BUSY)
        since = found.get("since")
        if found.get("what") not in ("looking", "installing") or not isinstance(since, int):
            return None
        if self.now() - since > BUSY_MAX_S:
            return None
        source = "card" if found.get("source") == "card" else "network"
        return {"what": found["what"], "version": text(found.get("version")), "source": source}

    def check(self) -> dict[str, Any] | None:
        """Return what came of the last look (update/check.json), None before the first."""
        found = read(self.update / names.CHECK)
        result = text(found.get("result"))
        if result is None:
            return None
        at = found.get("at")
        return {
            "result": result,
            "version": text(found.get("version")),
            "security": found.get("security") is True,
            "source": "card" if found.get("source") == "card" else "network",
            "at": at if isinstance(at, int) else None,
        }

    def waiting(self) -> dict[str, Any] | None:
        """Return the update written into the free slot, None while none waits."""
        version = names.waiting_version(self.update)
        if version is None:
            return None
        tries = read(self.update / names.PENDING).get("tries")
        moment = names.when(self.update, version, self.now()) or names.TONIGHT
        until = names.later_until(self.update, version) if moment == names.LATER else None
        return {
            "version": version,
            "when": moment,
            "later_until": until,
            "tries": tries if isinstance(tries, int) else 0,
        }

    def available(self, check: dict[str, Any] | None) -> dict[str, Any] | None:
        """Return a newer version the channel offers that is not written yet ("Nur melden")."""
        if check is None or check["result"] != "available" or check["version"] is None:
            return None
        if check["version"] in (self.version(), first_line(self.update / "highest-version")):
            return None  # installed since
        return {"version": check["version"], "security": check["security"]}

    def last(self) -> dict[str, Any] | None:
        """Return what became of the last update after its start (update/result.json)."""
        found = read(self.update / names.RESULT)
        at = found.get("at")
        if found.get("result") not in LAST_RESULTS or not isinstance(at, int):
            return None
        return {"result": found["result"], "version": text(found.get("version")), "at": at}

    def card(self) -> dict[str, Any] | None:
        """Return the bundle on the card as RAUC read it, None without one."""
        if not self.card_bundles:
            return None
        found = read(self._run / names.CARD)
        name = text(found.get("file"))
        if name not in self.card_bundles:
            return {"file": self.card_bundles[0], "version": None, "result": None}
        result = found.get("result")
        return {
            "file": name,
            "version": text(found.get("version")),
            "result": result if result in CARD_RESULTS else "refused",
        }

    def own(self) -> dict[str, Any] | None:
        """Return the developer option: an own address of the channels and own certificates."""
        source = first_line(self.update / names.OWN_SOURCE)
        try:
            keys = sum(1 for _ in (self.update / names.OWN_KEYS).glob("*.pem"))
        except OSError:
            keys = 0
        if source is None and keys == 0:
            return None
        return {"source": source, "keys": keys}

    def fields(self) -> dict[str, Any]:
        """Return `device.update` of the state."""
        version = self.version()
        if not self.installable:
            return empty(version)
        channel, mode = names.chosen(self.update)
        check, waiting = self.check(), self.waiting()
        available = None if waiting else self.available(check)
        last, card, own = self.last(), self.card(), self.own()
        shown = names.channel_shown(self.update) or channel == "beta" or own is not None
        return {
            "installable": True, "version": version, "automatic": mode, "channel": channel,
            "busy": self.busy(), "check": check, "waiting": waiting, "available": available,
            "last": last, "card": card, "own": own, "channel_shown": shown,
            "question": self.question(waiting, available), "hint": self.hint(last, card),
        }  # fmt: skip

    def question(
        self, waiting: dict[str, Any] | None, available: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        """Return the new version the frame asks about, until the owner chose for it."""
        offered = waiting or available
        if offered is None or names.when(self.update, offered["version"]) is not None:
            return None
        return {"version": offered["version"], "ready": waiting is not None}

    def hint(
        self, last: dict[str, Any] | None, card: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        """Return what the frame tells in a lasting hint: a recent update or fall back, a card."""
        if last and self.recent(last):
            return {"kind": last["result"], "version": last["version"]}
        if card and card["result"] == "available":
            return {"kind": "card", "version": card["version"]}
        return None

    def recent(self, last: dict[str, Any]) -> bool:
        """Tell whether the frame still tells of this outcome: a day at most, until a touch."""
        if last["result"] == "try_again":
            return False
        return 0 <= self.now() - last["at"] < HINT_S and not names.hint_seen(
            self.update, last["at"]
        )

    def bundles_on(self, card: Path) -> tuple[str, ...]:
        """Return the names of the update bundles at the top of the card, at most four."""
        try:
            found = sorted(path.name for path in card.glob("*.raucb") if path.is_file())
        except OSError:
            return ()
        return tuple(found[:4])

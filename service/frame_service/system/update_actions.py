"""What the owner can do about updates from a surface (docs/updates.md).

- look for one now ("Jetzt suchen"),
- choose when the version that waits starts: tonight (the default), now, or later. Later means:
  not on its own. It waits until the owner chooses again, and the frame asks only about the next
  new version,
- write a version the channel offers that is not written yet (automatic updates "Nur melden"),
- write the bundle on the photo card (without Wi-Fi),
- choose the channel and the automatic updates, and reveal the choice of the channel (seven
  taps on the version on the frame),
- put away the hint over the photo after an update or falling back (a touch of the screen).
The programs of the sealed system do the work (`aludra-update@<what>.service`, check.py), in
the background: the surfaces see it in `device.update.busy`. A device of the old layout takes no
updates, and every action is refused there.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .. import journal
from . import update_files as names
from .battery import Reading
from .commands import SystemManager
from .update_status import UpdateStatus
from .update_switch import LEAST_PERCENT, power_enough

UNIT = "aludra-update@{}.service"
# How often the card is looked at for a bundle (a glob of its top folder)
CARD_LOOK_S = 15.0
UNAVAILABLE = (
    "Auf diesem Gerät gibt es noch keine Softwareupdates. Es wird per USB-Stick aktualisiert."
)
BUSY = "Aludra sucht oder lädt gerade ein Update."
NOTHING = "Es gibt gerade kein Update, das wartet."
NO_CARD = "Auf der SD-Karte liegt kein Update."
NO_POWER = (
    "Zum Installieren braucht Aludra das Netzteil und mindestens 50 % Akku. "
    "Das Update wird heute Nacht installiert."
)


class UpdateRefusedError(Exception):
    """An action that cannot be done now: `code`, a German note and the values of the sentence.

    The surfaces choose the sentence by `code` in their language and fill in `values`.
    """

    def __init__(self, code: str, message: str, **values: Any) -> None:
        """Keep the code of the answer, the note and the values."""
        super().__init__(message)
        self.code, self.message, self.values = code, message, values


class UpdateActions:
    """Starts the programs of the sealed system and keeps what the owner chose."""

    def __init__(
        self,
        status: UpdateStatus,
        manager: SystemManager,
        power: Callable[[], Reading | None],
        switch: Callable[[], bool],
    ) -> None:
        """`power` reads the battery, `switch` switches to the waiting update and restarts."""
        self._status, self._manager = status, manager
        self._power, self._switch = power, switch
        self._update: Path = status.update
        self.sleep: Callable[[float], None] = time.sleep

    def _usable(self, idle: bool = False) -> None:
        if not self._status.installable:
            raise UpdateRefusedError("update_unavailable", UNAVAILABLE)
        if idle and self._status.busy() is not None:
            raise UpdateRefusedError("update_busy", BUSY)

    def _start(self, what: str) -> None:
        journal.log(f"update: {what} asked for")
        self._manager.control("start", UNIT.format(what))

    def look(self) -> None:
        """Look into the channel now, also with automatic updates off (then only to tell)."""
        self._usable(idle=True)
        self._start("look")

    def from_card(self) -> None:
        """Write the bundle on the card. It waits for the night like any other."""
        self._usable(idle=True)
        card = self._status.card()
        if card is None or card["result"] != "available" or card["version"] is None:
            raise UpdateRefusedError("no_card_update", NO_CARD)
        names.choose(self._update, card["version"], names.TONIGHT)  # chosen here: no question
        self._start("card")

    def settings(self, channel: object, mode: object) -> None:
        """Choose channel and automatic updates. A value left out stays."""
        self._usable()
        current = names.chosen(self._update)
        channel = current[0] if channel is None else channel
        mode = current[1] if mode is None else mode
        if not isinstance(channel, str) or channel not in names.CHANNELS:
            raise ValueError("channel")
        if not isinstance(mode, str) or mode not in names.MODES:
            raise ValueError("automatic")
        names.choose_settings(self._update, channel, mode)

    def show_channel(self) -> None:
        """Reveal the choice of the channel, for the frame and the phone page alike."""
        self._usable()
        names.choose_settings(self._update, *names.chosen(self._update), shown=True)

    def hint_seen(self) -> None:
        """A touch put away the hint over the photo of the last update (or did nothing)."""
        self._usable()
        last = self._status.last()
        if last is not None and self._status.recent(last):
            names.see_hint(self._update, last["at"])

    def choose(self, moment: str) -> None:
        """Choose when the new version starts: `tonight`, `now` or `later`."""
        self._usable()
        waiting = names.waiting_version(self._update)
        offered = self._status.available(self._status.check())
        version = waiting or (offered["version"] if offered else None)
        if version is None:
            raise UpdateRefusedError("nothing_waits", NOTHING)
        if moment == names.NOW and waiting and not power_enough(self._power()):
            names.choose(self._update, version, names.TONIGHT)
            raise UpdateRefusedError("not_on_power", NO_POWER, battery_percent=LEAST_PERCENT)
        names.choose(self._update, version, moment)
        if waiting is None and moment != names.LATER:
            # Written first, then it starts as chosen (update_switch.py). One that is being
            # written already is taken as it is.
            if self._status.busy() is None:
                self._start("install")
        elif moment == names.NOW:
            threading.Thread(target=self._switch, name="update now", daemon=True).start()

    def look_at_card(self, card: Path) -> bool:
        """Let RAUC read a bundle that came onto the card. Return whether the card changed."""
        found = self._status.bundles_on(card) if self._status.installable else ()
        if found == self._status.card_bundles:
            return False
        self._status.card_bundles = found
        if found:
            self._start("card-look")
        return True

    def watch_card(self, card: Path, changed: Callable[[], None]) -> None:
        """Look at the card every few seconds, for as long as the service runs (background work)."""
        while True:
            if self.look_at_card(card):
                changed()
            self.sleep(CARD_LOOK_S)

"""Getting into a network chosen in the settings, and forgetting one, without a restart.

An attempt selects the network in wpa_supplicant (all others are paused meanwhile) and
waits until wpa_supplicant reports the connection as complete for exactly that network
(`wpa_state=COMPLETED` with its number). Only then is the network remembered, with the
moment as its last connection, and only then does it become the most preferred one. A wrong
password never completes: after `CONNECT_LIMIT_S` the attempt ends, a network added for it
is removed again and wpa_supplicant may choose among the known networks again, so the frame
returns to the one it was in. One attempt at a time: a newer one ends the older one.
"""

from __future__ import annotations

import itertools
import threading
import time
from typing import Callable

from .. import journal, known_networks
from ..known_networks import Network
from ..secret_store import SecretStore
from .supplicant import Supplicant, SupplicantError

# Whoever asked over Wi-Fi still gets the answer before the connection changes.
START_DELAY_S = 0.5
# A connection comes up within seconds. A hidden network needs a few more searches.
CONNECT_LIMIT_S = 25.0
LOOK_EVERY_S = 0.5

Control = Callable[[], "Supplicant | None"]


class Attempts:
    """Connects to and forgets networks. `control` gives the supplicant (None: no Wi-Fi)."""

    def __init__(self, secrets: SecretStore, control: Control) -> None:
        """Create the attempts. Nothing runs until `connect` or `forget`."""
        self._secrets = secrets
        self._control = control
        self._lock = threading.Lock()  # one change of wpa_supplicant at a time
        # Networks forgotten whose removal from wpa_supplicant has not ended yet: until then the
        # frame may still be in such a network, which must not count as one to remember again.
        self._removing = 0
        self._removing_lock = threading.Lock()
        self._numbers = itertools.count(1)
        self._number = 0  # of the newest attempt
        self.clock: Callable[[], float] = time.time

    def busy(self) -> bool:
        """Tell whether wpa_supplicant is being changed (an attempt or a removal runs or waits)."""
        with self._removing_lock:
            removing = self._removing > 0
        return removing or self._lock.locked()

    def restore(self) -> None:
        """Let wpa_supplicant choose among all its networks again (in the background).

        For the start of the service: a run that was stopped in the middle of an attempt had
        paused every network but the one it tried, and wpa_supplicant runs on.
        """
        self._later(self._restore)

    def _restore(self) -> None:
        with self._lock:
            supplicant = self._control()
            if supplicant is not None:
                supplicant.enable_all()

    def connect(self, network: Network) -> None:
        """Try to get into `network` (in the background, a moment later)."""
        number = next(self._numbers)
        self._number = number
        self._later(self._attempt, network, number)

    def forget(self, ssid: str, card_mark: str = "") -> None:
        """Forget a network: from the known ones at once, from wpa_supplicant a moment later.

        `card_mark`: the mark of the card's Wi-Fi file if it names this network, kept with it.
        """
        self._count_removal(1)
        try:
            self._secrets.change_wifi_networks(
                lambda networks: known_networks.forgotten(networks, ssid), card_mark
            )
            self._later(self._remove, ssid)
        except BaseException:
            self._count_removal(-1)
            raise

    def _count_removal(self, change: int) -> None:
        with self._removing_lock:
            self._removing += change

    @staticmethod
    def _later(work: Callable[..., None], *arguments: object) -> None:
        def guarded() -> None:
            try:
                work(*arguments)
            except (OSError, SupplicantError) as error:
                journal.note("Wi-Fi", error)

        timer = threading.Timer(START_DELAY_S, guarded)
        timer.daemon = True
        timer.start()

    def _remove(self, ssid: str) -> None:
        try:
            with self._lock:
                supplicant = self._control()
                if supplicant is None:
                    return
                for number in supplicant.numbers_of(ssid):
                    supplicant.remove(number)
                supplicant.enable_all()  # without it, wpa_supplicant may now look for another
        finally:
            self._count_removal(-1)

    def _attempt(self, network: Network, attempt: int) -> None:
        with self._lock:
            supplicant = self._control()
            if supplicant is None or attempt != self._number:
                return
            try:
                self._try(supplicant, network, attempt)
            finally:
                # Also after a failure on the way (a full disk, a refusal of wpa_supplicant):
                # otherwise only the network of the attempt would stay enabled.
                if attempt == self._number:  # else a newer attempt has taken over
                    supplicant.enable_all()

    def _try(self, supplicant: Supplicant, network: Network, attempt: int) -> None:
        number, added = self._entry(supplicant, network)
        connected = False
        try:
            supplicant.select(number)
            connected = self._wait(supplicant, number, attempt)
        finally:
            if added and not connected:
                supplicant.remove(number)
        if attempt != self._number:
            return
        if connected:
            self._remember(supplicant, network, number)
        else:
            journal.log(f"Wi-Fi: no connection to {network.ssid!r}")

    def _entry(self, supplicant: Supplicant, network: Network) -> tuple[int, bool]:
        """Return the number to select and whether it was added for this attempt.

        A known network with the same password is already in wpa_supplicant. New
        credentials get an entry of their own, so the known one survives a wrong password.
        """
        stored = known_networks.find(self._secrets.wifi_networks(), network.ssid)
        present = supplicant.numbers_of(network.ssid)
        if (
            stored
            and present
            and (stored.password, stored.hidden)
            == (
                network.password,
                network.hidden,
            )
        ):
            return present[0], False
        return supplicant.add(network, 0), True

    def _wait(self, supplicant: Supplicant, number: int, attempt: int) -> bool:
        deadline = time.monotonic() + CONNECT_LIMIT_S
        while time.monotonic() < deadline and attempt == self._number:
            if supplicant.connected_number() == number:
                return True
            time.sleep(LOOK_EVERY_S)
        return False

    def _remember(self, supplicant: Supplicant, network: Network, number: int) -> None:
        """Store the network as connected now and give every known network its priority."""
        now = self.clock()

        def marked(networks: list[Network]) -> list[Network]:
            # The clock may be behind (after an empty battery, before it is synchronised): the
            # network just connected is still the most recent one, never the least preferred.
            others = [known.last_connected for known in networks if known.ssid != network.ssid]
            moment = max(now, max(others, default=0) + 1)
            return known_networks.remembered(networks, network.connected_at(moment))

        self._secrets.change_wifi_networks(marked)
        priority = known_networks.priorities(self._secrets.wifi_networks())
        for other, ssid in supplicant.networks().items():
            if ssid == network.ssid and other != number:
                supplicant.remove(other)  # the entry with the old password
            elif ssid in priority:
                supplicant.set_priority(other, priority[ssid])

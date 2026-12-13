"""The pairing code: shown on the frame for a short time, typed on the phone that wants in.

A phone asks for a code. The frame shows six digits for two minutes. Five wrong tries end the
code, and a new one comes at most twelve times an hour. Guessing therefore gets at most 60
tries an hour against a million possibilities, and every code that is asked for appears on
the screen of the frame, where its owner sees it.

One device in the network can neither use up the codes nor end the code of another: an
address gets at most four of the twelve codes an hour and three of the five tries of a code.
A device that asks in a loop keeps the owner's phone from pairing only together with a second
address. This machine itself (address None) has only the limits of all.

An address that has used its three tries is told so (LOCKED) with the time the code has left,
for a try as for asking again: the code that is shown stays, so asking brings no new one until
it has ended.
"""

from __future__ import annotations

import hmac
import math
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

CODE_DIGITS = 6
CODE_LIFETIME_S = 120
TRIES_PER_CODE = 5
CODES_PER_HOUR = 12
HOUR_S = 3600
# What one address may use of the above.
CODES_PER_ADDRESS = 4
TRIES_PER_ADDRESS = 3

ACCEPTED, WRONG, NO_CODE, NO_ROOM = "accepted", "wrong", "no_code", "no_room"
LOCKED = "locked"  # this address has no tries left on the code that is still shown


@dataclass(frozen=True)
class Shown:
    """The code on the screen, when it ends (Unix time) and how long it has left.

    `remaining_ms` is taken from the clock that only goes forward: setting the clock does not
    change it, while `expires` moves with the clock.
    """

    code: str
    expires: int
    remaining_ms: int


@dataclass(frozen=True)
class Started:
    """What became of asking for a code: the seconds to wait (0: shown), and whether it is new.

    `locked_ms` above 0: a code is shown, but the address that asks has used its tries on it.
    So long the code is valid still, and no new one comes before.
    """

    wait_s: float
    new: bool = False
    locked_ms: int = 0


@dataclass(frozen=True)
class Verdict:
    """What became of a try: ACCEPTED, WRONG, NO_CODE, NO_ROOM or LOCKED, and the tries left.

    With LOCKED, `remaining_ms` says how long the code is valid still.
    """

    outcome: str
    tries_left: int = 0
    remaining_ms: int = 0


def new_code() -> str:
    """Return a code of CODE_DIGITS digits from the random source of the system."""
    return f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"


class PairingCodes:
    """The one code that may be valid, the tries left on it, and the codes of the last hour.

    Safe to use from any thread. `changed()` is called whenever a code appears or ends by a
    try or `cancel` (its expiry is seen by whoever builds the state next).
    """

    def __init__(
        self,
        changed: Callable[[], None] = lambda: None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        """Create the codes with no code shown. `clock` and `wall` are replaced in tests."""
        self.changed = changed
        self._clock, self._wall = clock, wall
        self._lock = threading.Lock()
        self._code = ""
        self._ends = 0.0
        self._tries_left = 0
        self._wrong_by: dict[str | None, int] = {}  # wrong tries on the current code by address
        self._started: deque[tuple[float, str | None]] = deque()  # codes of the last hour, by whom

    def _valid(self, now: float) -> bool:
        return bool(self._code) and now < self._ends and self._tries_left > 0

    def _remaining_ms(self, now: float) -> int:
        return math.ceil((self._ends - now) * 1000)

    def _locked(self, address: str | None) -> bool:
        return bool(address) and self._wrong_by.get(address, 0) >= TRIES_PER_ADDRESS

    def start(self, address: str | None = None) -> Started:
        """Show a code unless one is valid already, or say how long `address` has to wait.

        A phone that asks again (the page was loaded anew) gets the code that is shown, unless
        it has used its tries on it: then it learns how long that code stays (`locked_ms`).
        """
        with self._lock:
            now = self._clock()
            if self._valid(now):
                locked = self._locked(address)
                return Started(0.0, locked_ms=self._remaining_ms(now) if locked else 0)
            while self._started and now - self._started[0][0] >= HOUR_S:
                self._started.popleft()
            own = [at for at, by in self._started if address and by == address]
            if len(own) >= CODES_PER_ADDRESS:
                return Started(HOUR_S - (now - own[0]))
            if len(self._started) >= CODES_PER_HOUR:
                return Started(HOUR_S - (now - self._started[0][0]))
            self._started.append((now, address))
            self._code, self._ends, self._tries_left = (
                new_code(),
                now + CODE_LIFETIME_S,
                TRIES_PER_CODE,
            )
            self._wrong_by = {}
        self.changed()
        return Started(0.0, new=True)

    def shown(self) -> Shown | None:
        """Return the code the screen shows, None if there is none."""
        with self._lock:
            now = self._clock()
            if not self._valid(now):
                return None
            left = self._ends - now
            return Shown(self._code, int(self._wall() + left), self._remaining_ms(now))

    def cancel(self) -> None:
        """End the code at once (the owner closed it on the screen)."""
        with self._lock:
            ended, self._code = bool(self._code), ""
        if ended:
            self.changed()

    def attempt(
        self, typed: str, address: str | None = None, room: Callable[[], bool] = lambda: True
    ) -> Verdict:
        """Check a typed code in constant time. A right one ends the code, so it works once.

        An address that has used its tries on the code gets no more, not even for the right
        one (LOCKED, from its last wrong try on). The code stays for the others. A right code
        that cannot be used because there is no `room()` for another device (NO_ROOM) stays as
        it is: it works once a device was forgotten, and none of the codes of the hour is lost.
        """
        with self._lock:
            now = self._clock()
            if not self._valid(now):
                return Verdict(NO_CODE)
            if self._locked(address):
                return Verdict(LOCKED, remaining_ms=self._remaining_ms(now))
            right = hmac.compare_digest(typed.encode(), self._code.encode())
            if right and not room():
                return Verdict(NO_ROOM, self._tries_left)
            if right:
                self._tries_left = 0
                verdict = Verdict(ACCEPTED)
            else:
                verdict = self._count_wrong(address, now)
            ended = self._tries_left == 0
            if ended:
                self._code = ""
        if ended:
            self.changed()
        return verdict

    def _count_wrong(self, address: str | None, now: float) -> Verdict:
        """Count a wrong try of `address` and return what it is told (called under the lock)."""
        self._tries_left -= 1
        wrong = self._wrong_by[address] = self._wrong_by.get(address, 0) + 1
        if self._tries_left and self._locked(address):
            return Verdict(LOCKED, remaining_ms=self._remaining_ms(now))
        own_left = TRIES_PER_ADDRESS - wrong if address else TRIES_PER_CODE
        return Verdict(WRONG, min(own_left, self._tries_left))

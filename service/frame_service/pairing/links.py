"""The pairing link: a token the frame shows as a QR code, for the phone that scans it.

The owner opens it in the settings on the screen of the frame. The code holds the address of
the frame and a random token. The phone that scans it sends the token back and is paired
without typing anything. Whoever can scan the screen stands in front of the frame, which is
the proof the typed code asks for as well.

One token is valid at a time, for LINK_LIFETIME_S at most, and for one phone: a right token
ends it. Closing the view on the screen ends it at once. A token has 144 bits of chance, so
wrong tries are not counted: guessing is out of reach, and counting them would let any
device in the network end the link of the owner.
"""

from __future__ import annotations

import hmac
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable

from .codes import ACCEPTED, NO_ROOM

TOKEN_BYTES = 18
LINK_LIFETIME_S = 300
NO_LINK = "no_link"  # no link is open, or the token is not the one of the link


@dataclass(frozen=True)
class Opened:
    """A link the screen may show: its token and how long it is valid."""

    token: str
    remaining_ms: int


class PairingLinks:
    """The one link that may be open.

    Safe to use from any thread. `changed()` is called whenever a link opens or ends by a
    phone or `close` (its expiry is seen by whoever asks `is_open` next).
    """

    def __init__(
        self,
        changed: Callable[[], None] = lambda: None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create the links with none open. `clock` is replaced in tests."""
        self.changed = changed
        self._clock = clock
        self._lock = threading.Lock()
        self._token = ""
        self._ends = 0.0

    def _valid(self, now: float) -> bool:
        return bool(self._token) and now < self._ends

    def open(self) -> Opened:
        """Open a link with a new token. One that was open before ends with it."""
        with self._lock:
            now = self._clock()
            self._token = secrets.token_urlsafe(TOKEN_BYTES)
            self._ends = now + LINK_LIFETIME_S
            # not computed from the clock: the difference of two large floats can come out a
            # little above the lifetime and round up to a millisecond more than it
            opened = Opened(self._token, LINK_LIFETIME_S * 1000)
        self.changed()
        return opened

    def is_open(self) -> bool:
        """Tell whether a link is valid now."""
        with self._lock:
            return self._valid(self._clock())

    def close(self, token: str | None = None) -> None:
        """End the link at once (the owner left the view on the screen).

        With `token` only the link of that token ends: a view that was left and opened again
        sends its goodbye and its new question side by side, and the goodbye may arrive last.
        """
        with self._lock:
            ours = token is None or hmac.compare_digest(token.encode(), self._token.encode())
            ended = bool(self._token) and ours
            if ended:
                self._token = ""
        if ended:
            self.changed()

    def redeem(self, offered: str, room: Callable[[], bool] = lambda: True) -> str:
        """Check a token in constant time: ACCEPTED, NO_LINK or NO_ROOM.

        A right token ends the link, so it works once. One that cannot be used because there
        is no `room()` for another device (NO_ROOM) leaves the link as it is: it works once a
        device was forgotten.
        """
        with self._lock:
            if not self._valid(self._clock()):
                return NO_LINK
            if not hmac.compare_digest(offered.encode(), self._token.encode()):
                return NO_LINK
            if not room():
                return NO_ROOM
            self._token = ""
        self.changed()
        return ACCEPTED

"""What a press on the power button means: short, long, or the bounce of its contact.

Like on a phone: a short press switches the screen off or on, holding the button asks whether
to switch off, as soon as it has been held long enough, not only when it is let go. The
Winpad X9 (driver `axp20x-pek`) reports pressing and letting go as events of their own.

A driver that reports only the pressing gives no way to tell how long the button was held:
there every press is short, and a second press soon after the first asks instead. The first
press has switched the screen then already. The question switches it on again.
"""

from __future__ import annotations

from typing import Callable

# A contact that bounces reports letting go and pressing again within a few milliseconds. That
# is one press. The short press is told only this long after letting go.
BOUNCE_S = 0.05
# Without reports of letting go: a second press within this time after the first asks.
DOUBLE_PRESS_S = 0.6


class PressJudge:
    """Turns the events of the power key into short and long presses.

    Not thread-safe: one thread feeds it the events (`key`) and asks it on time (`tick`).
    """

    def __init__(
        self,
        long_press_s: float,
        reports_release: bool,
        on_short: Callable[[], None],
        on_long: Callable[[], None],
    ) -> None:
        """Create the judge. It calls `on_short()` and `on_long()` from `key` and `tick`."""
        self._long_press_s = long_press_s
        self._reports_release = reports_release
        self._on_short = on_short
        self._on_long = on_long
        self._pressed_at: float | None = None  # start of the press being held
        self._released_at: float | None = None  # let go, unless the contact bounces
        self._long_told = False
        self._last_press: float | None = None  # without reports of letting go

    def key(self, down: bool, now: float) -> None:
        """Take one event of the power key: pressed (`down`) or let go, at monotonic `now`."""
        if not self._reports_release:
            if down:
                self._press_without_release(now)
            return
        if down:
            self._press(now)
        else:
            self._release(now)

    def _press(self, now: float) -> None:
        if self._pressed_at is not None and self._released_at is None:
            return  # pressed while held: a repeated report
        if self._released_at is not None:
            if now - self._released_at < BOUNCE_S:
                self._released_at = None  # the contact bounced: the same press goes on
                return
            self._finish()  # the press before has not been told yet
        self._pressed_at, self._long_told = now, False

    def _release(self, now: float) -> None:
        if self._pressed_at is not None and self._released_at is None:
            self._released_at = now

    def _finish(self) -> None:
        """The press is over: short, unless holding it has asked the question already."""
        asked = self._long_told
        self._pressed_at = self._released_at = None
        self._long_told = False
        if not asked:
            self._on_short()

    def _press_without_release(self, now: float) -> None:
        since = None if self._last_press is None else now - self._last_press
        if since is not None and since < BOUNCE_S:
            return
        if since is not None and since < DOUBLE_PRESS_S:
            self._last_press = None  # a third press is a short one again
            self._on_long()
            return
        self._last_press = now
        self._on_short()

    def tick(self, now: float) -> None:
        """Tell what has become clear by monotonic `now`: held long enough, or let go for good."""
        if self._pressed_at is None:
            return
        if self._released_at is not None:
            if now - self._released_at >= BOUNCE_S:
                self._finish()
        elif not self._long_told and now - self._pressed_at >= self._long_press_s:
            self._long_told = True
            self._on_long()

    def wait_s(self, now: float) -> float | None:
        """Return the seconds until `tick` has something to tell, None if it has nothing."""
        if self._pressed_at is None:
            return None
        if self._released_at is not None:
            return max(0.0, self._released_at + BOUNCE_S - now)
        if self._long_told:
            return None
        return max(0.0, self._pressed_at + self._long_press_s - now)

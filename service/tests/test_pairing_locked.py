"""An address in the network that used its tries on a code: told so, by the code and the routes.

The tests of the running service ask from this machine, which is left out of the limits of
one address. Here the routes are called with a request from another address.
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

from service.frame_service.api_v2 import pairing_routes
from service.frame_service.pairing.codes import (
    ACCEPTED,
    CODE_LIFETIME_S,
    LOCKED,
    TRIES_PER_ADDRESS,
    WRONG,
    PairingCodes,
    Started,
    Verdict,
)
from service.frame_service.system.screen import ON

PHONE, OTHER = "10.0.0.5", "10.0.0.6"


class LockedTest(unittest.TestCase):
    """Three wrong codes from one address: no dead end, the code stays for the others."""

    def setUp(self) -> None:
        self.now = 1000.0
        self.codes = PairingCodes(clock=lambda: self.now)
        self.codes.start(PHONE)
        shown = self.codes.shown()
        if shown is None:
            self.fail("no code is shown")
        self.code = shown.code
        self.wrong = f"{(int(self.code) + 1) % 1_000_000:06d}"

    def ask(self, handler: Any, body: dict[str, Any], address: str = PHONE) -> tuple[Any, ...]:
        """Call a route as `address` and return what it sent: the error, or the answer."""
        request = mock.Mock(client_address=(address, 50000), headers={})
        request.app.pairing.codes = self.codes
        request.app.pairing.devices.full.return_value = False
        request.app.pairing.devices.add.return_value = "token"
        request.app.screen.mode.return_value = ON
        handler(request, body)
        if request.send_error_json.called:
            call = request.send_error_json.call_args
            return (*call.args, call.kwargs)
        return (200, request.send_json.call_args.args[0])

    def use_up_the_tries(self) -> None:
        for _ in range(TRIES_PER_ADDRESS):
            self.now += 10
            self.last = self.ask(pairing_routes.post_pairing, {"code": self.wrong})

    def test_the_last_wrong_try_says_that_this_address_is_locked(self) -> None:
        first = self.ask(pairing_routes.post_pairing, {"code": self.wrong})
        self.assertEqual(first, (403, "wrong_code", None, {"tries_left": 2}))
        second = self.codes.attempt(self.wrong, PHONE)
        self.assertEqual(second, Verdict(WRONG, 1))
        self.now += 20.5
        third = self.codes.attempt(self.wrong, PHONE)
        self.assertEqual(third, Verdict(LOCKED, remaining_ms=99_500))

    def test_a_locked_address_is_told_so_with_the_time_the_code_has_left(self) -> None:
        self.use_up_the_tries()
        left = (CODE_LIFETIME_S - 30) * 1000
        self.assertEqual(self.last, (429, "too_many_tries", None, {"remaining_ms": left}))
        self.now += 15
        right = self.ask(pairing_routes.post_pairing, {"code": self.code})
        self.assertEqual(right, (429, "too_many_tries", None, {"remaining_ms": left - 15_000}))
        shown = self.codes.shown()
        self.assertEqual(shown and shown.code, self.code, "the code stays on the screen")

    def test_asking_again_brings_no_code_before_the_shown_one_has_ended(self) -> None:
        self.use_up_the_tries()
        again = self.ask(pairing_routes.post_pairing_start, {})
        self.assertEqual(again, (429, "too_many_tries", None, {"remaining_ms": 90_000}))
        self.assertEqual(self.codes.start(OTHER), Started(0.0), "others see the code as before")
        self.now += 90
        self.assertEqual(self.codes.start(PHONE), Started(0.0, new=True), "ended: a new code")
        shown = self.codes.shown()
        if shown is None:
            self.fail("no code is shown")
        self.assertEqual(self.codes.attempt(shown.code, PHONE).outcome, ACCEPTED, "new tries")

    def test_the_code_stays_for_the_others(self) -> None:
        self.use_up_the_tries()
        status, answer = self.ask(pairing_routes.post_pairing, {"code": self.code}, OTHER)
        self.assertEqual((status, answer), (200, {"paired": True}))

    def test_the_try_that_ends_the_code_for_all_is_a_wrong_one(self) -> None:
        for _ in range(2):
            self.codes.attempt(self.wrong, OTHER)
        verdicts = [self.codes.attempt(self.wrong, PHONE) for _ in range(TRIES_PER_ADDRESS)]
        self.assertEqual(verdicts[-1], Verdict(WRONG, 0), "gone: a new code can be asked for")
        self.assertEqual(self.codes.start(PHONE), Started(0.0, new=True))

    def test_this_machine_is_never_locked(self) -> None:
        for _ in range(TRIES_PER_ADDRESS):
            self.ask(pairing_routes.post_pairing, {"code": self.wrong}, "127.0.0.1")
        status, answer = self.ask(pairing_routes.post_pairing_start, {}, "127.0.0.1")
        self.assertEqual((status, answer["ok"]), (200, True))
        right = self.ask(pairing_routes.post_pairing, {"code": self.code}, "127.0.0.1")
        self.assertEqual(right, (200, {"paired": True}))

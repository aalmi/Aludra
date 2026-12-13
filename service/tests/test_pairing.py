"""Pairing without a running service: codes, paired devices, the token of the display, callers."""

from __future__ import annotations

import json
import stat
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest import mock

from service.frame_service.api_v2 import pairing_routes
from service.frame_service.pairing import display_token
from service.frame_service.pairing.callers import (
    COOKIE,
    DEVICE,
    DISPLAY,
    STRANGER,
    Pairing,
    cookie_header,
    cookie_token,
    from_this_machine,
)
from service.frame_service.pairing.codes import (
    ACCEPTED,
    CODE_LIFETIME_S,
    CODES_PER_ADDRESS,
    CODES_PER_HOUR,
    HOUR_S,
    LOCKED,
    NO_CODE,
    NO_ROOM,
    TRIES_PER_ADDRESS,
    TRIES_PER_CODE,
    WRONG,
    PairingCodes,
    Started,
    Verdict,
)
from service.frame_service.pairing.devices import MAX_DEVICES, TooManyDevicesError, kind_of
from service.frame_service.write_window import WriteWindow


class Clock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class CodesTest(unittest.TestCase):
    """The code: six digits, two minutes, five tries, twelve codes an hour, less for one address."""

    def setUp(self) -> None:
        self.clock = Clock()
        self.changes = 0
        self.codes = PairingCodes(self.changed, self.clock, lambda: 1_800_000_000 + self.clock.now)

    def changed(self) -> None:
        self.changes += 1

    def code(self) -> str:
        shown = self.codes.shown()
        if shown is None:
            self.fail("no code is shown")
        return shown.code

    def wrong(self) -> str:
        return f"{(int(self.code()) + 1) % 1_000_000:06d}"

    def test_a_code_is_shown_only_after_it_is_asked_for(self) -> None:
        self.assertIsNone(self.codes.shown())
        self.assertEqual(self.codes.attempt("123456").outcome, NO_CODE)
        self.assertEqual(self.codes.start(), Started(0.0, new=True))
        shown = self.codes.shown()
        if shown is None:
            self.fail("no code is shown")
        self.assertRegex(shown.code, r"^[0-9]{6}$")
        self.assertEqual(shown.expires, int(1_800_000_000 + self.clock.now + CODE_LIFETIME_S))
        self.assertEqual(self.changes, 1)

    def test_the_time_left_follows_the_clock_that_only_goes_forward(self) -> None:
        wall = [1_800_000_000.0]
        codes = PairingCodes(clock=self.clock, wall=lambda: wall[0])
        codes.start()
        self.clock.now += 15.25
        wall[0] -= 3600  # the clock of the device is set back an hour
        shown = codes.shown()
        if shown is None:
            self.fail("no code is shown")
        self.assertEqual(shown.remaining_ms, 104_750)
        self.assertEqual(shown.expires, int(1_800_000_000 - 3600 + 104.75))

    def test_asking_again_keeps_the_code(self) -> None:
        self.codes.start()
        first = self.code()
        self.clock.now += 60
        self.assertEqual(self.codes.start(), Started(0.0, new=False))
        self.assertEqual(self.code(), first, "a page loaded anew must not change the code")
        self.assertEqual(self.changes, 1)

    def test_the_right_code_works_once(self) -> None:
        self.codes.start()
        code = self.code()
        self.assertEqual(self.codes.attempt(code).outcome, ACCEPTED)
        self.assertIsNone(self.codes.shown(), "the screen no longer shows it")
        self.assertEqual(self.codes.attempt(code).outcome, NO_CODE)
        self.assertEqual(self.changes, 2)

    def test_a_right_code_without_room_for_a_device_stays_valid(self) -> None:
        self.codes.start()
        code = self.code()
        refused = self.codes.attempt(code, "192.168.1.20", room=lambda: False)
        self.assertEqual((refused.outcome, refused.tries_left), (NO_ROOM, TRIES_PER_CODE))
        self.assertEqual(self.code(), code)
        self.assertEqual(self.codes.attempt(code, "192.168.1.20").outcome, ACCEPTED)

    def test_the_code_ends_after_two_minutes(self) -> None:
        self.codes.start()
        code = self.code()
        self.clock.now += CODE_LIFETIME_S
        self.assertIsNone(self.codes.shown())
        self.assertEqual(self.codes.attempt(code).outcome, NO_CODE)

    def test_five_wrong_tries_end_the_code(self) -> None:
        self.codes.start()
        code, wrong = self.code(), self.wrong()
        lefts = [self.codes.attempt(wrong, "10.0.0.5") for _ in range(TRIES_PER_ADDRESS)]
        lefts += [self.codes.attempt(wrong, "10.0.0.6") for _ in range(2)]
        outcomes = [verdict.outcome for verdict in lefts]
        self.assertEqual(outcomes, [WRONG, WRONG, LOCKED, WRONG, WRONG])
        self.assertEqual([verdict.tries_left for verdict in lefts], [2, 1, 0, 1, 0])
        self.assertEqual(
            self.codes.attempt(code, "10.0.0.7").outcome, NO_CODE, "not even the right one"
        )
        self.assertIsNone(self.codes.shown())

    def test_one_address_cannot_end_the_code_of_another(self) -> None:
        self.codes.start("10.0.0.9")
        code, wrong = self.code(), self.wrong()
        for _ in range(TRIES_PER_ADDRESS):
            self.codes.attempt(wrong, "10.0.0.5")
        locked = Verdict(LOCKED, remaining_ms=CODE_LIFETIME_S * 1000)
        self.assertEqual(self.codes.attempt(code, "10.0.0.5"), locked, "no more tries")
        self.assertEqual(self.code(), code, "the code stays on the screen")
        self.assertEqual(self.codes.attempt(code, "10.0.0.9").outcome, ACCEPTED)

    def test_twelve_codes_an_hour(self) -> None:
        addresses = [f"10.0.0.{n // CODES_PER_ADDRESS}" for n in range(CODES_PER_HOUR)]
        for address in addresses:
            self.assertEqual(self.codes.start(address).wait_s, 0)
            self.codes.cancel()
            self.clock.now += 10
        wait = self.codes.start("10.0.0.99").wait_s
        self.assertAlmostEqual(wait, HOUR_S - 10 * CODES_PER_HOUR)
        self.assertIsNone(self.codes.shown())
        self.clock.now += wait
        self.assertEqual(self.codes.start("10.0.0.99").wait_s, 0, "the oldest is an hour old")

    def test_this_machine_has_only_the_limits_of_all(self) -> None:
        for _ in range(CODES_PER_HOUR - 1):
            self.assertEqual(self.codes.start().wait_s, 0)
            self.codes.cancel()
        self.codes.start()
        lefts = [self.codes.attempt(self.wrong()).tries_left for _ in range(TRIES_PER_CODE)]
        self.assertEqual(lefts, [4, 3, 2, 1, 0])
        self.assertGreater(self.codes.start().wait_s, 0)

    def test_the_routes_count_network_addresses_not_this_machine(self) -> None:
        def asked_from(address: str) -> str | None:
            return pairing_routes._network_address(mock.Mock(client_address=(address, 50000)))

        self.assertEqual(asked_from("192.168.1.20"), "192.168.1.20")
        self.assertIsNone(asked_from("127.0.0.1"))
        self.assertIsNone(asked_from("::1"))
        # one definition of "this machine" for whatever arrives (`callers.from_this_machine`):
        # an address that cannot be the display is not left out of the count either
        self.assertEqual(asked_from("127.0.0.2"), "127.0.0.2")
        self.assertFalse(from_this_machine("127.0.0.2"))

    def test_one_address_gets_a_third_of_the_codes(self) -> None:
        for _ in range(CODES_PER_ADDRESS):
            self.assertEqual(self.codes.start("10.0.0.5").wait_s, 0)
            self.codes.cancel()
            self.clock.now += 10
        self.assertAlmostEqual(self.codes.start("10.0.0.5").wait_s, HOUR_S - 10 * CODES_PER_ADDRESS)
        self.assertEqual(self.codes.start("10.0.0.6"), Started(0.0, new=True), "others still can")

    def test_cancel(self) -> None:
        self.codes.cancel()
        self.assertEqual(self.changes, 0, "nothing to cancel")
        self.codes.start()
        code = self.code()
        self.codes.cancel()
        self.assertEqual(self.codes.attempt(code).outcome, NO_CODE)
        self.assertEqual(self.changes, 2)

    def test_other_input(self) -> None:
        self.codes.start()
        self.assertEqual(self.codes.attempt("").outcome, WRONG)
        self.assertEqual(self.codes.attempt("ä" * 6).outcome, WRONG)


class StoreCase(unittest.TestCase):
    """A temporary directory as the data area."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pairing = Pairing(
            self.root / "run/display-token",
            None,
            self.root / "data/paired.json",
            WriteWindow(False),
        )


class DevicesTest(StoreCase):
    """The paired devices: tokens hashed, forgotten on the screen, at most 32."""

    def test_a_token_belongs_to_its_device_and_is_not_stored(self) -> None:
        devices = self.pairing.devices
        token = devices.add("iphone", 1_800_000_000)
        other = devices.add("mac", 1_800_000_001)
        listed = devices.listed()
        self.assertEqual([entry["kind"] for entry in listed], ["iphone", "mac"])
        self.assertEqual(set(listed[0]), {"id", "kind", "paired_at"})
        self.assertEqual(devices.find(token), listed[0]["id"])
        self.assertEqual(devices.find(other), listed[1]["id"])
        self.assertIsNone(devices.find(token[:-1] + "x"))
        self.assertIsNone(devices.find(""))
        text = (self.root / "data/paired.json").read_text(encoding="utf-8")
        self.assertNotIn(token, text)
        self.assertNotIn(other, text)
        mode = stat.S_IMODE((self.root / "data/paired.json").stat().st_mode)
        self.assertEqual(mode, 0o600)

    def test_forget(self) -> None:
        devices = self.pairing.devices
        token = devices.add("android", 1)
        identifier = devices.listed()[0]["id"]
        self.assertFalse(devices.forget("nobody"))
        self.assertTrue(devices.forget(identifier))
        self.assertIsNone(devices.find(token))
        self.assertEqual(devices.listed(), [])

    def test_at_most_32(self) -> None:
        devices = self.pairing.devices
        for number in range(MAX_DEVICES):
            devices.add("other", number)
        with self.assertRaises(TooManyDevicesError):
            devices.add("other", 99)
        self.assertEqual(len(devices.listed()), MAX_DEVICES)

    def test_a_damaged_file_holds_no_devices(self) -> None:
        path = self.root / "data/paired.json"
        path.parent.mkdir(parents=True)
        entries = [{"id": "a", "kind": "x", "paired_at": 1, "token_sha256": "short"}, "nonsense"]
        path.write_text(json.dumps({"devices": entries}), encoding="utf-8")
        self.assertEqual(self.pairing.devices.listed(), [])

    def test_kind_of(self) -> None:
        agents = {
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)": "iphone",
            "Mozilla/5.0 (iPad; CPU OS 12_0 like Mac OS X)": "ipad",
            "Mozilla/5.0 (Linux; Android 15; Pixel 9)": "android",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)": "mac",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64)": "windows",
            "Mozilla/5.0 (X11; Linux x86_64)": "linux",
            "": "other",
        }
        for agent, kind in agents.items():
            self.assertEqual(kind_of(agent), kind, agent)


def headers(**values: str) -> Message:
    """Return request headers with these values (`_` in a name stands for `-`)."""
    message = Message()
    for name, value in values.items():
        message[name.replace("_", "-")] = value
    return message


class CallersTest(StoreCase):
    """Who asks: the display only with its token and from the device, a device by its cookie."""

    def display_token(self) -> str:
        return (self.root / "run/display-token").read_text(encoding="ascii").strip()

    def test_the_display(self) -> None:
        token = self.display_token()
        self.assertRegex(token, r"^[A-Za-z0-9_-]{43}$")
        bearer = headers(Authorization=f"Bearer {token}")
        self.assertEqual(self.pairing.identify("127.0.0.1", bearer).kind, DISPLAY)
        self.assertEqual(self.pairing.identify("::1", bearer).kind, DISPLAY)
        other = self.pairing.identify("127.0.0.2", bearer).kind
        self.assertEqual(other, STRANGER, "only the addresses the display asks from")
        self.assertEqual(
            self.pairing.identify("192.168.1.20", bearer).kind,
            STRANGER,
            "the token alone is not enough: the display is on the device",
        )
        other_end = (
            "B" if token.endswith("A") else "A"
        )  # always another token, also one ending in A
        wrong = headers(Authorization=f"Bearer {token[:-1]}{other_end}")
        self.assertEqual(self.pairing.identify("127.0.0.1", wrong).kind, STRANGER)
        self.assertEqual(self.pairing.identify("127.0.0.1", headers()).kind, STRANGER)

    def test_the_token_of_the_display_outlives_a_restart_of_the_service(self) -> None:
        token = self.display_token()
        again = Pairing(
            self.root / "run/display-token",
            None,
            self.root / "d.json",
            WriteWindow(False),
        )
        bearer = headers(Authorization=f"Bearer {token}")
        self.assertEqual(again.identify("127.0.0.1", bearer).kind, DISPLAY)
        mode = stat.S_IMODE((self.root / "run/display-token").stat().st_mode)
        self.assertEqual(mode, 0o640, "root and the group of the display")

    def test_a_damaged_token_file_is_replaced(self) -> None:
        path = self.root / "run/display-token"
        path.write_text("short\n", encoding="ascii")
        token = display_token.prepare(path, None)
        self.assertRegex(token, r"^[A-Za-z0-9_-]{43}$")
        self.assertEqual(path.read_text(encoding="ascii").strip(), token)

    def test_a_paired_device(self) -> None:
        token = self.pairing.devices.add("iphone", 1)
        identifier = self.pairing.devices.listed()[0]["id"]
        caller = self.pairing.identify("192.168.1.20", headers(Cookie=f"a=b; {COOKIE}={token}"))
        self.assertEqual((caller.kind, caller.device), (DEVICE, identifier))
        self.assertTrue(caller.is_paired)
        self.assertFalse(caller.is_display)
        unknown = headers(Cookie=f"{COOKIE}=forged")
        self.assertEqual(self.pairing.identify("192.168.1.20", unknown).kind, STRANGER)
        garbled = headers(Cookie='frame_device="unterminated')
        self.assertEqual(self.pairing.identify("192.168.1.20", garbled).kind, STRANGER)

    def test_the_cookie(self) -> None:
        name, value = cookie_header("abc")
        self.assertEqual(name, "Set-Cookie")
        parts = value.split("; ")
        self.assertEqual(parts[0], f"{COOKIE}=abc")
        for wanted in ("HttpOnly", "SameSite=Strict", "Path=/", "Max-Age=34560000"):
            self.assertIn(wanted, parts)
        self.assertEqual(cookie_token(f"{COOKIE}=abc"), "abc")
        self.assertEqual(cookie_token(None), "")
        self.assertEqual(cookie_token("other=1"), "")

    def test_foreign_cookies_of_the_same_address_do_not_hide_the_token(self) -> None:
        token = self.pairing.devices.add("iphone", 1)
        # what other programs on the same address leave in the browser's jar
        foreign = ('prefs={"a":1}', "a[b]=1", "täst=1", "flag", 'quoted="x y"', "")
        for other in foreign:
            for header in (f"{other}; {COOKIE}={token}", f"{COOKIE}={token}; {other}"):
                caller = self.pairing.identify("192.168.1.20", headers(Cookie=header))
                self.assertEqual(caller.kind, DEVICE, header)
        self.assertEqual(cookie_token(f"a=1;{COOKIE}=abc ;b=2"), "abc")
        for no_token in (f"x{COOKIE}=abc", f"a={COOKIE}=abc", f'{COOKIE}="abc"', f"{COOKIE}="):
            self.assertEqual(cookie_token(no_token), "", no_token)


if __name__ == "__main__":
    unittest.main()

"""Pairing in a running service: who may do what, the code on the screen, the cookie.

The rules are in `server/http.py` and `frame_service/pairing`.
"""

from __future__ import annotations

import json
import socket
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.api_v2 import pairing_routes
from service.frame_service.api_v2.pairing_routes import _screen_answer
from service.frame_service.pairing.codes import CODES_PER_HOUR, HOUR_S
from service.frame_service.pairing.devices import MAX_DEVICES
from service.frame_service.system.screen import NIGHT, OFF, ON
from service.tests.api_support import ApiCase
from tests.lib.client import JSON_HEADERS, Client

# Every way of the API an unpaired browser must not take, with a harmless body for POST.
GUARDED: tuple[tuple[str, str, Any], ...] = (
    ("GET", "/api/v2/state", None),
    ("GET", "/api/v2/events", None),
    ("GET", "/api/v2/photos", None),
    ("GET", "/api/v2/about", None),
    ("GET", "/api/v2/wifi/networks", None),
    ("GET", "/api/v2/places?q=Berlin", None),
    ("GET", "/api/v2/countries", None),
    ("GET", "/api/v2/countries/FR/effect", None),
    ("GET", "/api/v2/plugins/clock/describe", None),
    ("POST", "/api/v2/settings", {"interval_s": 9}),
    ("POST", "/api/v2/device", {"action": "shutdown"}),
    ("POST", "/api/v2/photos/delete", {"all": True}),
    ("POST", "/api/v2/wifi", {"ssid": "Fremd", "password": "12345678"}),
    ("POST", "/api/v2/wifi/forget", {"ssid": "Zuhause"}),
    ("POST", "/api/v2/clock", {"local": "2030-01-01T12:00"}),
    ("POST", "/api/v2/slideshow", {"pinned": None}),
    ("POST", "/api/v2/plugins/clock", {"enabled": False}),
)
DISPLAY_ONLY: tuple[tuple[str, Any], ...] = (
    ("/api/v2/display", {"detail": None}),
    ("/api/v2/pairing/cancel", {}),
    ("/api/v2/pairing/forget", {"id": "nobody"}),
    ("/api/v2/pairing/link", {}),
    ("/api/v2/pairing/link/close", {"token": "A" * 24}),
)


def send(client: Client, method: str, path: str, body: Any = None) -> tuple[int, Any]:
    """Send a request the way a browser of the page would. Return status and parsed answer."""
    data = None if body is None else json.dumps(body).encode()
    headers = JSON_HEADERS if body is not None else {}
    status, answer_headers, raw = client.request(method, path, data, headers)
    is_json = answer_headers.get("Content-Type", "").startswith("application/json")
    return status, json.loads(raw) if is_json else raw


class GuardTest(ApiCase):
    """Without pairing the page is there, the API is not."""

    def test_a_stranger_gets_the_page_and_nothing_else(self) -> None:
        stranger = self.client.stranger()
        self.assertEqual(send(stranger, "GET", "/")[0], 200)
        for method, path, body in GUARDED:
            status, answer = send(stranger, method, path, body)
            self.assertEqual(status, 401, path)
            self.assertEqual(answer["error"], {"code": "not_paired", "message": None}, path)
        self.assertEqual(self.state()["slideshow"]["interval_s"], 10, "nothing was changed")
        self.assertEqual(self.state()["device"]["screen"], "on")

    def test_a_stranger_learns_that_it_is_not_paired(self) -> None:
        stranger = self.client.stranger()
        status, headers, raw = stranger.request("GET", "/api/v2/pairing")
        self.assertEqual((status, json.loads(raw)), (200, {"paired": False, "language": "de"}))
        self.assertNotIn("Set-Cookie", headers)

    def test_a_stranger_learns_the_language_of_the_frame(self) -> None:
        self.client.post("/api/v2/settings", {"language": "fr"})
        self.addCleanup(self.client.post, "/api/v2/settings", {"language": "de"})
        _status, _headers, raw = self.client.stranger().request("GET", "/api/v2/pairing")
        self.assertEqual(json.loads(raw), {"paired": False, "language": "fr"})

    def test_what_only_the_display_may_do(self) -> None:
        phone = self.client.paired()
        for path, body in DISPLAY_ONLY:
            status, answer = send(phone, "POST", path, body)
            self.assertEqual((status, answer["error"]["code"]), (403, "local_only"), path)
        self.assertEqual(send(self.client, "POST", "/api/v2/display", {"detail": None})[0], 200)

    def test_the_token_of_the_display_counts_only_on_the_device(self) -> None:
        token = self.client.identity()["Authorization"]
        forged = Client(self.client.port)
        status, _ = send(forged, "GET", "/api/v2/state")
        self.assertEqual(status, 401)
        headers = {"Authorization": token + "x"}
        self.assertEqual(forged.request("GET", "/api/v2/state", None, headers)[0], 401)


class PairTest(ApiCase):
    """A phone asks, the frame shows a code, the phone types it and stays paired."""

    def test_pairing_from_start_to_end(self) -> None:
        stranger = self.client.stranger()
        self.assertIsNone(self.state()["pairing"]["code"], "no code before one is asked for")
        status, answer = send(stranger, "POST", "/api/v2/pairing/start", {})
        self.assertEqual((status, answer["ok"]), (200, True))
        self.assertTrue(0 < answer["remaining_ms"] <= 120_000, "the page may count down with it")
        pairing = self.state()["pairing"]
        self.assertRegex(pairing["code"], r"^[0-9]{6}$")
        self.assertGreater(pairing["expires"], self.state()["time"]["now"])
        self.assertTrue(0 < pairing["remaining_ms"] <= 120_000)
        body = json.dumps({"code": pairing["code"]}).encode()
        agent = {**JSON_HEADERS, "User-Agent": "Mozilla/5.0 (Linux; Android 15)"}
        status, headers, raw = stranger.request("POST", "/api/v2/pairing", body, agent)
        self.assertEqual((status, json.loads(raw)), (200, {"paired": True}))
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        phone = Client(self.client.port, cookie=cookie.split(";")[0])
        self.assertEqual(send(phone, "GET", "/api/v2/state")[0], 200)
        self.assertEqual(send(phone, "POST", "/api/v2/device", {"action": "wake"})[0], 200)
        state = self.state()
        self.assertIsNone(state["pairing"]["code"], "the code is gone from the screen")
        devices = state["pairing"]["devices"]
        self.assertEqual([device["kind"] for device in devices], ["android"])
        self.assertEqual(set(devices[0]), {"id", "kind", "paired_at"})
        stored = (self.stack.data_dir / "data/paired-devices.json").read_text(encoding="utf-8")
        self.assertNotIn(cookie.split(";")[0].split("=", 1)[1], stored, "only the hash is kept")
        self.client.post("/api/v2/pairing/forget", {"id": devices[0]["id"]})

    def test_the_running_countdown_does_not_raise_the_revision(self) -> None:
        send(self.client.stranger(), "POST", "/api/v2/pairing/start", {})
        first, second = self.two_states()
        self.assertEqual(second["revision"], first["revision"])
        self.assertLess(second["pairing"]["remaining_ms"], first["pairing"]["remaining_ms"])
        self.client.post("/api/v2/pairing/cancel", {})
        self.assertIsNone(self.state()["pairing"]["remaining_ms"])

    def test_a_paired_browser_sees_no_code_and_gets_its_cookie_renewed(self) -> None:
        phone = self.client.paired()
        self.addCleanup(self.forget_all)
        status, state = send(phone, "GET", "/api/v2/state")
        self.assertEqual((status, state["pairing"]), (200, None))
        status, headers, raw = phone.request("GET", "/api/v2/pairing")
        self.assertEqual((status, json.loads(raw)), (200, {"paired": True, "language": "de"}))
        self.assertEqual(headers["Set-Cookie"].split(";")[0], phone.cookie)

    def test_wrong_codes(self) -> None:
        stranger = self.client.stranger()
        self.assertEqual(
            send(stranger, "POST", "/api/v2/pairing", {"code": "123456"})[1]["error"]["code"],
            "no_code",
        )
        send(stranger, "POST", "/api/v2/pairing/start", {})
        code = self.state()["pairing"]["code"]
        wrong = f"{(int(code) + 1) % 1_000_000:06d}"
        status, answer = send(stranger, "POST", "/api/v2/pairing", {"code": wrong})
        self.assertEqual(status, 403)
        self.assertEqual(answer["error"], {"code": "wrong_code", "message": None, "tries_left": 4})
        for unusable in ("12345", "abcdef", 123456, None):
            status, answer = send(stranger, "POST", "/api/v2/pairing", {"code": unusable})
            self.assertEqual((status, answer["error"]["code"]), (400, "bad_request"), unusable)
        for _ in range(4):  # this machine itself: only the limits of all (codes.py)
            send(stranger, "POST", "/api/v2/pairing", {"code": wrong})
        status, answer = send(stranger, "POST", "/api/v2/pairing", {"code": code})
        self.assertEqual(
            (status, answer["error"]["code"]), (403, "no_code"), "five tries, then gone"
        )
        self.assertIsNone(self.state()["pairing"]["code"])

    def test_asking_again_for_the_shown_code_does_not_wake_the_screen(self) -> None:
        stranger = self.client.stranger()
        self.addCleanup(self.client.post, "/api/v2/pairing/cancel", {})
        self.client.post("/api/v2/device", {"action": "sleep"})
        answer = send(stranger, "POST", "/api/v2/pairing/start", {})[1]
        self.assertEqual(self.state()["device"]["screen"], "on", "woken for a new code by day")
        self.assertEqual((answer["screen_woken"], answer["screen_reason"]), (True, None))
        self.client.post("/api/v2/device", {"action": "sleep"})
        self.addCleanup(self.client.post, "/api/v2/device", {"action": "wake"})
        status, answer = send(stranger, "POST", "/api/v2/pairing/start", {})
        self.assertEqual(status, 200)
        self.assertNotEqual(self.state()["device"]["screen"], "on", "a loop keeps it dark")
        self.assertEqual((answer["screen_woken"], answer["screen_reason"]), (False, "resting"))

    def test_the_display_closes_the_code(self) -> None:
        stranger = self.client.stranger()
        send(stranger, "POST", "/api/v2/pairing/start", {})
        code = self.state()["pairing"]["code"]
        self.assertEqual(self.client.post("/api/v2/pairing/cancel", {}), (200, {"ok": True}))
        self.assertIsNone(self.state()["pairing"]["code"])
        status, answer = send(stranger, "POST", "/api/v2/pairing", {"code": code})
        self.assertEqual((status, answer["error"]["code"]), (403, "no_code"))

    def test_a_forgotten_device_must_pair_again(self) -> None:
        phone = self.client.paired()
        identifier = self.state()["pairing"]["devices"][-1]["id"]
        self.assertEqual(
            self.client.post("/api/v2/pairing/forget", {"id": identifier}), (200, {"ok": True})
        )
        self.assertEqual(send(phone, "GET", "/api/v2/state")[0], 401)
        status, answer = self.client.post("/api/v2/pairing/forget", {"id": identifier})
        self.assertEqual((status, answer["error"]["code"]), (404, "unknown_device"))

    def test_a_forgotten_device_loses_its_open_event_stream(self) -> None:
        phone = self.client.paired()
        identifier = self.state()["pairing"]["devices"][-1]["id"]
        other = self.client.paired()
        streams = [self.event_stream(client) for client in (phone, other)]
        self.client.post("/api/v2/pairing/forget", {"id": identifier})
        self.assertTrue(self.ended(streams[0]), "the stream of the forgotten phone is over")
        self.assertFalse(self.ended(streams[1]), "the one of another phone stays")

    def event_stream(self, client: Client) -> socket.socket:
        """Open the event stream as `client` and wait until its answer has begun."""
        stream = socket.create_connection(("127.0.0.1", client.port))
        self.addCleanup(stream.close)
        head = b"GET /api/v2/events HTTP/1.1\r\nHost: " + client.authority.encode() + b"\r\n"
        stream.sendall(head + client.identity_line() + b"\r\n")
        stream.settimeout(5)
        self.assertIn(b"text/event-stream", stream.recv(4096))
        return stream

    @staticmethod
    def ended(stream: socket.socket) -> bool:
        """Tell whether the service ends the stream within two seconds."""
        stream.settimeout(2)
        try:
            while stream.recv(65536):
                continue
        except socket.timeout:
            return False
        except ConnectionError:
            return True
        return True

    def forget_all(self) -> None:
        for device in self.state()["pairing"]["devices"]:
            self.client.post("/api/v2/pairing/forget", {"id": device["id"]})


class PausedTest(ApiCase):
    """After twelve codes in an hour the frame shows no further one and says for how long."""

    def test_the_thirteenth_code_of_an_hour_is_refused_with_the_time_to_wait(self) -> None:
        stranger = self.client.stranger()
        for number in range(CODES_PER_HOUR):
            status, _ = send(stranger, "POST", "/api/v2/pairing/start", {})
            self.assertEqual(status, 200, number)
            self.client.post("/api/v2/pairing/cancel", {})  # otherwise the same code is kept
        status, answer = send(stranger, "POST", "/api/v2/pairing/start", {})
        self.assertEqual(status, 429)
        error = answer["error"]
        self.assertEqual((error["code"], error["message"]), ("pairing_paused", None))
        self.assertIsInstance(error["retry_after_s"], int)
        self.assertTrue(HOUR_S - 120 < error["retry_after_s"] <= HOUR_S, error)
        self.assertIsNone(self.state()["pairing"]["code"], "no code is shown")


class FullTest(ApiCase):
    """With 32 devices paired the right code pairs nobody and is not used up."""

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        """Pair as many devices as there may be, before the service starts."""
        devices = [
            {"id": f"{n:08x}", "kind": "other", "paired_at": 1, "token_sha256": f"{n:064x}"}
            for n in range(MAX_DEVICES)
        ]
        (data_dir / "data").mkdir(exist_ok=True)
        (data_dir / "data/paired-devices.json").write_text(json.dumps({"devices": devices}))

    def test_the_code_stays_valid_until_a_device_was_forgotten(self) -> None:
        stranger = self.client.stranger()
        send(stranger, "POST", "/api/v2/pairing/start", {})
        code = self.state()["pairing"]["code"]
        for _ in range(2):
            status, answer = send(stranger, "POST", "/api/v2/pairing", {"code": code})
            self.assertEqual((status, answer["error"]["code"]), (403, "too_many_devices"))
        self.assertEqual(self.state()["pairing"]["code"], code, "still shown")
        self.client.post("/api/v2/pairing/forget", {"id": f"{0:08x}"})
        status, answer = send(stranger, "POST", "/api/v2/pairing", {"code": code})
        self.assertEqual((status, answer), (200, {"paired": True}))


class QuietTimeTest(ApiCase):
    """In the night rest a new code leaves a dark screen dark until a tap."""

    def night_rest_now(self) -> None:
        """Put the night rest around the time of the service, the screen resting in it."""
        clock = self.state()["time"]
        minute = (clock["now"] + clock["offset_s"]) // 60

        def at(minutes: int) -> str:
            return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"

        night = {
            "night_enabled": True,
            "night_from": at(minute - 60),
            "night_until": at(minute + 60),
        }
        self.assertEqual(self.post("/api/v2/settings", night)[0], 200)
        self.addCleanup(self.post, "/api/v2/settings", {"night_enabled": False})
        self.client.post("/api/v2/device", {"action": "sleep"})
        self.addCleanup(self.client.post, "/api/v2/device", {"action": "wake"})
        self.addCleanup(self.client.post, "/api/v2/pairing/cancel", {})

    def test_a_new_code_leaves_the_screen_dark_and_says_why(self) -> None:
        self.night_rest_now()
        stranger = self.client.stranger()
        status, answer = send(stranger, "POST", "/api/v2/pairing/start", {})
        self.assertEqual((status, answer["ok"]), (200, True))
        self.assertTrue(0 < answer["remaining_ms"] <= 120_000)
        self.assertEqual((answer["screen_woken"], answer["screen_reason"]), (False, "quiet_time"))
        state = self.state()
        self.assertEqual(state["device"]["screen"], "night", "the screen stays dark")
        self.assertRegex(state["pairing"]["code"], r"^[0-9]{6}$", "waiting for the tap")
        answer = send(stranger, "POST", "/api/v2/pairing/start", {})[1]
        self.assertEqual(answer["screen_reason"], "quiet_time", "asked again: the same")
        self.client.post("/api/v2/device", {"action": "wake"})  # the tap on the screen
        answer = send(stranger, "POST", "/api/v2/pairing/start", {})[1]
        self.assertEqual((answer["screen_woken"], answer["screen_reason"]), (True, None))

    def test_a_screen_lit_by_a_tap_shows_a_new_code(self) -> None:
        self.night_rest_now()
        self.client.post("/api/v2/device", {"action": "wake"})
        answer = send(self.client.stranger(), "POST", "/api/v2/pairing/start", {})[1]
        self.assertEqual((answer["screen_woken"], answer["screen_reason"]), (True, None))
        self.assertEqual(self.state()["device"]["screen"], "on")


class ScreenAnswerTest(unittest.TestCase):
    """What the answer of `pairing/start` says of the screen in each of its modes."""

    def test_each_mode(self) -> None:
        night = {"night_enabled": True, "night_from": "00:00", "night_until": "00:00"}
        cases = (
            (ON, night, (True, None)),
            (OFF, night, (False, "switched_off")),
            (NIGHT, night, (False, "resting")),
        )
        for mode, core, expected in cases:
            answer = _screen_answer(mode, core)
            self.assertEqual((answer["screen_woken"], answer["screen_reason"]), expected, mode)
        with mock.patch.object(pairing_routes, "is_night", return_value=True):
            self.assertEqual(_screen_answer(NIGHT, night)["screen_reason"], "quiet_time")
            self.assertEqual(_screen_answer(OFF, night)["screen_reason"], "switched_off")


class ForeignPageTest(ApiCase):
    """The cookie does not open the door to a foreign page: Origin and Host are still checked."""

    def test_a_paired_browser_on_a_foreign_page(self) -> None:
        phone = self.client.paired()
        headers = {**JSON_HEADERS, "Origin": "http://boese.example"}
        body = json.dumps({"action": "shutdown"}).encode()
        self.assertEqual(phone.request("POST", "/api/v2/device", body, headers)[0], 403)
        status = phone.request("GET", "/api/v2/state", host="boese.example")[0]
        self.assertEqual(status, 403)

"""Pairing by the QR code of the frame in a running service.

The rules: only the display opens a link, the token of the
link pairs one browser without a code, and the way with the code stays as it is.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from service.frame_service.pairing.devices import MAX_DEVICES
from service.frame_service.pairing.links import LINK_LIFETIME_S
from service.tests import qr_reading
from service.tests.api_support import ApiCase
from service.tests.test_api_v2_pairing import send
from tests.lib.client import JSON_HEADERS, Client

LINK = "/api/v2/pairing/link"
CLOSE = "/api/v2/pairing/link/close"
PAIR = "/api/v2/pairing"


class LinkCase(ApiCase):
    """A running service whose display opens links."""

    def open_link(self) -> dict[str, Any]:
        """Open a link as the display does and return the answer."""
        status, answer = self.client.post(LINK, {})
        self.assertEqual(status, 200)
        opened: dict[str, Any] = answer
        return opened

    def devices(self) -> list[dict[str, Any]]:
        """Return the paired devices of the state."""
        listed: list[dict[str, Any]] = self.state()["pairing"]["devices"]
        return listed

    def forget_all(self) -> None:
        """Forget every paired device."""
        for device in self.devices():
            self.client.post("/api/v2/pairing/forget", {"id": device["id"]})


class LinkTest(LinkCase):
    """The owner opens the code on the frame, a phone scans it and is paired."""

    def test_only_the_display_opens_and_closes_a_link(self) -> None:
        self.addCleanup(self.forget_all)
        for path, body in ((LINK, {}), (CLOSE, {"token": "A" * 24})):
            for asker in (self.client.stranger(), self.client.paired()):
                status, answer = send(asker, "POST", path, body)
                self.assertEqual((status, answer["error"]["code"]), (403, "local_only"), path)
        self.assertIs(self.state()["pairing"]["link"], False, "none of them opened one")

    def test_the_answer_holds_the_code_for_the_screen(self) -> None:
        self.assertIs(self.state()["pairing"]["link"], False)
        opened = self.open_link()
        self.addCleanup(self.client.post, CLOSE, {"token": opened["token"]})
        self.assertEqual(set(opened), {"url", "token", "qr", "remaining_ms"})
        self.assertRegex(opened["url"], r"^http://[0-9.]+(:[0-9]+)?/#pair=[A-Za-z0-9_-]{24}$")
        self.assertTrue(opened["url"].endswith("#pair=" + opened["token"]))
        self.assertTrue(0 < opened["remaining_ms"] <= LINK_LIFETIME_S * 1000)
        rows = opened["qr"]["rows"]
        self.assertEqual(opened["qr"]["size"], len(rows))
        self.assertEqual(qr_reading.read(rows).content.decode("ascii"), opened["url"])
        self.assertIs(self.state()["pairing"]["link"], True)

    def test_nobody_but_the_display_learns_of_the_link(self) -> None:
        self.addCleanup(self.forget_all)
        phone = self.client.paired()
        opened = self.open_link()
        self.addCleanup(self.client.post, CLOSE, {"token": opened["token"]})
        status, state = send(phone, "GET", "/api/v2/state")
        self.assertEqual((status, state["pairing"]), (200, None))
        self.assertNotIn(opened["token"], json.dumps(self.state()), "nor is it in the state")

    def test_the_token_pairs_one_browser_without_a_code(self) -> None:
        self.addCleanup(self.forget_all)
        opened = self.open_link()
        stranger = self.client.stranger()
        body = json.dumps({"token": opened["token"]}).encode()
        agent = {**JSON_HEADERS, "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0)"}
        status, headers, raw = stranger.request("POST", PAIR, body, agent)
        self.assertEqual((status, json.loads(raw)), (200, {"paired": True}))
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        phone = Client(self.client.port, cookie=cookie.split(";")[0])
        self.assertEqual(send(phone, "GET", "/api/v2/state")[0], 200)
        state = self.state()
        self.assertIs(state["pairing"]["link"], False, "the screen closes its code")
        self.assertIsNone(state["pairing"]["code"], "and no code was shown for it")
        self.assertEqual([device["kind"] for device in state["pairing"]["devices"]], ["iphone"])
        status, answer = send(self.client.stranger(), "POST", PAIR, {"token": opened["token"]})
        self.assertEqual((status, answer["error"]), (403, {"code": "no_link", "message": None}))
        self.assertEqual(len(self.devices()), 1, "a second phone needs a code of its own")

    def test_a_wrong_token_pairs_nobody_and_leaves_the_link(self) -> None:
        stranger = self.client.stranger()
        status, answer = send(stranger, "POST", PAIR, {"token": "A" * 24})
        self.assertEqual((status, answer["error"]["code"]), (403, "no_link"), "none is open")
        opened = self.open_link()
        self.addCleanup(self.client.post, CLOSE, {"token": opened["token"]})
        wrong = ("B" if opened["token"][0] == "A" else "A") + opened["token"][1:]
        for _ in range(10):
            status, answer = send(stranger, "POST", PAIR, {"token": wrong})
            self.assertEqual((status, answer["error"]["code"]), (403, "no_link"))
        for unusable in ("", "short", "A" * 65, "with space " * 3, 12345678, None, ["A" * 24]):
            status, answer = send(stranger, "POST", PAIR, {"token": unusable})
            self.assertEqual((status, answer["error"]["code"]), (400, "bad_request"), unusable)
        both = {"token": opened["token"], "code": "123456"}
        self.assertEqual(send(stranger, "POST", PAIR, both)[0], 400, "one proof, not two")
        self.assertIs(self.state()["pairing"]["link"], True)
        self.assertEqual(self.devices(), [])

    def test_leaving_the_view_ends_the_link_at_once(self) -> None:
        opened = self.open_link()
        for unusable in ({}, {"token": 7}, {"token": "?"}):
            self.assertEqual(self.client.post(CLOSE, unusable)[0], 400)
        self.assertIs(self.state()["pairing"]["link"], True)
        self.assertEqual(self.client.post(CLOSE, {"token": opened["token"]}), (200, {"ok": True}))
        self.assertIs(self.state()["pairing"]["link"], False)
        status, answer = send(self.client.stranger(), "POST", PAIR, {"token": opened["token"]})
        self.assertEqual((status, answer["error"]["code"]), (403, "no_link"))

    def test_a_view_opened_again_keeps_its_link_when_the_old_goodbye_comes_late(self) -> None:
        first = self.open_link()
        second = self.open_link()
        self.assertEqual(self.client.post(CLOSE, {"token": first["token"]})[0], 200)
        status, answer = send(self.client.stranger(), "POST", PAIR, {"token": first["token"]})
        self.assertEqual((status, answer["error"]["code"]), (403, "no_link"))
        self.addCleanup(self.forget_all)
        status, answer = send(self.client.stranger(), "POST", PAIR, {"token": second["token"]})
        self.assertEqual((status, answer), (200, {"paired": True}))

    def test_a_paired_browser_that_scans_stays_the_device_it_is(self) -> None:
        self.addCleanup(self.forget_all)
        phone = self.client.paired()
        before = self.devices()
        opened = self.open_link()
        body = json.dumps({"token": opened["token"]}).encode()
        status, answered, raw = phone.request("POST", PAIR, body, JSON_HEADERS)
        self.assertEqual((status, json.loads(raw)), (200, {"paired": True}))
        self.assertEqual(answered["Set-Cookie"].split(";")[0], phone.cookie, "its cookie anew")
        self.assertEqual(self.devices(), before, "no second entry")
        self.assertIs(self.state()["pairing"]["link"], False, "the screen closes its code")

    def test_the_way_with_the_code_is_untouched_by_an_open_link(self) -> None:
        self.addCleanup(self.forget_all)
        opened = self.open_link()
        self.addCleanup(self.client.post, CLOSE, {"token": opened["token"]})
        self.client.paired("Mozilla/5.0 (Linux; Android 15)")
        state = self.state()["pairing"]
        self.assertEqual([device["kind"] for device in state["devices"]], ["android"])
        self.assertIs(state["link"], True, "a typed code does not use up the link")
        self.client.post("/api/v2/pairing/cancel", {})
        self.assertIs(self.state()["pairing"]["link"], True, "nor does closing a code")


class FullLinkTest(LinkCase):
    """With 32 devices paired the token pairs nobody and is not used up."""

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        """Pair as many devices as there may be, before the service starts."""
        devices = [
            {"id": f"{n:08x}", "kind": "other", "paired_at": 1, "token_sha256": f"{n:064x}"}
            for n in range(MAX_DEVICES)
        ]
        (data_dir / "data").mkdir(exist_ok=True)
        (data_dir / "data/paired-devices.json").write_text(json.dumps({"devices": devices}))

    def test_the_link_stays_valid_until_a_device_was_forgotten(self) -> None:
        opened = self.open_link()
        stranger = self.client.stranger()
        for _ in range(2):
            status, answer = send(stranger, "POST", PAIR, {"token": opened["token"]})
            self.assertEqual((status, answer["error"]["code"]), (403, "too_many_devices"))
        self.assertIs(self.state()["pairing"]["link"], True, "still shown")
        self.client.post("/api/v2/pairing/forget", {"id": f"{0:08x}"})
        status, answer = send(stranger, "POST", PAIR, {"token": opened["token"]})
        self.assertEqual((status, answer), (200, {"paired": True}))
        self.assertEqual(len(self.devices()), MAX_DEVICES)

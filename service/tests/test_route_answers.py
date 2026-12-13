"""Answers a running test service never gives: a long photo list, a clock that fails."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest import mock

from service.frame_service.api_v2 import photo_routes, system_routes
from service.frame_service.server.http import Request
from service.frame_service.system.clock import ClockNotSetError


class StubRequest:
    """Just what the routes use: the app, the query and the answer."""

    def __init__(self, app: object, query: dict[str, str] | None = None) -> None:
        self.app = app
        self._query = query or {}
        self.sent: Any = None

    def query(self, name: str, longest: int) -> str:
        return self._query.get(name, "")[:longest]

    def send_json(self, value: Any) -> None:
        self.sent = value

    def send_error_json(self, status: int, code: str, message: str | None) -> None:
        self.sent = (status, code, message)


class PhotoPageTest(unittest.TestCase):
    """One page of the photo list holds 100 photos unless asked otherwise, and never over 500."""

    def page(self, **query: str) -> dict[str, Any]:
        photos = [("card", f"/card/{number:04d}.jpg") for number in range(1200)]
        library = SimpleNamespace(state=lambda: SimpleNamespace(photos=photos))
        request = StubRequest(SimpleNamespace(photos=SimpleNamespace(library=library)), query)
        entry = mock.patch.object(photo_routes, "_photo_entry", lambda _request, photo: photo[1])
        with entry:
            photo_routes.get_photos(cast("Request", request))
        sent: dict[str, Any] = request.sent
        return sent

    def test_the_page_is_capped(self) -> None:
        self.assertEqual(len(self.page()["photos"]), photo_routes.PAGE_DEFAULT)
        for limit in ("500", "501", "9999", "999999999"):
            page = self.page(limit=limit, offset="100")
            self.assertEqual(len(page["photos"]), photo_routes.PAGE_MAX, limit)
            self.assertEqual((page["total"], page["offset"]), (1200, 100))
            self.assertEqual(page["photos"][0], "/card/0100.jpg")
        self.assertEqual(len(self.page(limit="7")["photos"]), 7)

    def test_what_is_no_number_counts_as_not_given(self) -> None:
        for limit in ("-1", "abc", "1e3", "٣", ""):
            self.assertEqual(len(self.page(limit=limit)["photos"]), photo_routes.PAGE_DEFAULT)
        self.assertEqual(self.page(offset="5000")["photos"], [], "behind the end: an empty page")
        self.assertEqual(self.page(offset="x")["offset"], 0)


class ClockRouteTest(unittest.TestCase):
    """Setting the clock by hand: what the route answers when the system does not take the time."""

    def post(self, set_local_time: mock.Mock, local: object) -> tuple[StubRequest, mock.Mock]:
        app = mock.Mock()
        app.clock.set_local_time = set_local_time
        request = StubRequest(app)
        system_routes.post_clock(cast("Request", request), {"local": local})
        return request, app

    def test_a_clock_that_could_not_be_set_is_an_error_of_the_frame(self) -> None:
        failing = mock.Mock(side_effect=ClockNotSetError("timedatectl failed"))
        request, app = self.post(failing, "2030-01-01T12:00")
        self.assertEqual(request.sent, (500, "clock_not_set", None))
        app.state.clock_was_set.assert_not_called()
        app.status.forget.assert_not_called()

    def test_a_time_that_is_none_is_the_fault_of_the_asker(self) -> None:
        request, app = self.post(mock.Mock(return_value=False), "gestern")
        self.assertEqual(request.sent[:2], (400, "invalid_time"))
        for no_text in (None, 5, ["2030-01-01T12:00"]):
            request, app = self.post(mock.Mock(return_value=True), no_text)
            self.assertEqual(request.sent[:2], (400, "invalid_time"), no_text)
            app.clock.set_local_time.assert_not_called()

    def test_a_set_clock_is_told_to_the_state(self) -> None:
        request, app = self.post(mock.Mock(return_value=True), "2030-01-01T12:00")
        self.assertEqual(request.sent, {"ok": True})
        app.state.clock_was_set.assert_called_once_with()

"""The event hub: every stream gets every event, also when it was busy for a moment.

And what the power button sends through it.
"""

from __future__ import annotations

import os
import socket
import threading
import time
import unittest
from typing import Any, cast
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.server.events import (
    BACKLOG,
    DISPLAY_LISTENERS,
    KEEP_ALIVE_S,
    MAX_LISTENERS,
    PEER_SILENT_MS,
    EventHub,
)
from service.frame_service.server.http import Request
from service.frame_service.system import display_unit
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until


class SlowPeer:
    """Stands in for the connection of a listener: `gate` holds back its first read."""

    def __init__(self, writes_before_it_leaves: int) -> None:
        """Create a peer that takes this many messages and then hangs up."""
        self.gate = threading.Event()
        self.written: list[bytes] = []
        self._left = writes_before_it_leaves
        self.close_connection = False
        self.answered = False
        self.wfile = self
        # A real connection whose other end stays open: the hub looks whether a peer hung up.
        self.connection, self.far_end = socket.socketpair()
        self.refused: list[int] = []
        self.codes: list[str] = []

    def close(self) -> None:
        """Close both ends of the connection."""
        self.connection.close()
        self.far_end.close()

    def write(self, text: bytes) -> None:
        """Take a message, the first one only once the gate is open."""
        if self._left == 0:
            raise ConnectionResetError
        self._left -= 1
        self.written.append(text)
        self.gate.wait(10)

    def flush(self) -> None:
        """Nothing is buffered."""

    def hang_up(self) -> None:
        """Take no further message: the next one ends the stream."""
        self._left = 0

    def send_response(self, *_arguments: Any) -> None:
        """The head of the answer is of no interest here."""

    send_header = end_headers = send_response

    def send_error_json(self, status: int, code: str, *_details: Any) -> None:
        """Note a refusal."""
        self.refused.append(status)
        self.codes.append(code)


class EventHubTest(unittest.TestCase):
    """Events reach a listener completely and in order."""

    def listen(self, hub: EventHub, messages: int) -> tuple[SlowPeer, threading.Thread]:
        peer = SlowPeer(messages)
        self.addCleanup(peer.close)
        thread = threading.Thread(target=hub.stream, args=(cast("Request", peer),), daemon=True)
        thread.start()
        self.assertTrue(wait_until(lambda: hub.listeners == 1, timeout=5))
        return peer, thread

    def leave(self, hub: EventHub, peer: SlowPeer, thread: threading.Thread) -> None:
        """Let the peer read on. It hangs up at the message after the ones it takes."""
        peer.gate.set()
        self.assertTrue(wait_until(lambda: len(peer.written) > 1, timeout=5))
        hub.publish("event: one too many\n\n")
        thread.join(5)
        self.assertFalse(thread.is_alive())

    def test_events_while_the_listener_is_busy_are_not_lost(self) -> None:
        hub = EventHub(b": ready\n\n", keep_alive_s=30)
        peer, thread = self.listen(hub, messages=2)
        hub.publish("event: one\n\n")
        self.assertTrue(wait_until(lambda: peer.written == [b"event: one\n\n"], timeout=5))
        hub.publish("event: shutdown\ndata: {}\n\n")  # the listener still writes the first
        hub.publish('event: state\ndata: {"revision": 7}\n\n')
        self.leave(hub, peer, thread)
        self.assertEqual(
            peer.written[1], b'event: shutdown\ndata: {}\n\nevent: state\ndata: {"revision": 7}\n\n'
        )
        self.assertEqual(hub.listeners, 0, "the peer has gone: its place is free again")

    def test_a_peer_that_confirms_nothing_is_given_up_by_the_system(self) -> None:
        """Otherwise a phone that left the Wi-Fi holds a place for a quarter of an hour."""
        hub = EventHub(b": ready\n\n")
        with mock.patch.object(EventHub, "_bound_silence") as bound:
            peer, thread = self.listen(hub, 1)
            peer.gate.set()
            hub.publish("event: one\n\n")
            self.assertTrue(wait_until(lambda: len(peer.written) == 1, timeout=5))
            hub.publish("event: one too many\n\n")
            thread.join(5)
        bound.assert_called_once_with(peer.connection)
        option = getattr(socket, "TCP_USER_TIMEOUT", None)
        with socket.socket() as connection:
            EventHub._bound_silence(connection)
            if option is not None:  # Linux, as on the device
                limit = connection.getsockopt(socket.IPPROTO_TCP, option)
                self.assertEqual(limit, PEER_SILENT_MS)
        self.assertGreater(PEER_SILENT_MS, 2 * 1000 * KEEP_ALIVE_S)

    def test_earlier_events_are_not_delivered(self) -> None:
        hub = EventHub(b": ready\n\n", keep_alive_s=0.05)
        hub.publish("event: before\n\n")
        peer, thread = self.listen(hub, messages=1)
        peer.gate.set()
        thread.join(5)
        self.assertEqual(peer.written, [b": ready\n\n"], "only the sign of life")

    def test_backlog_is_limited(self) -> None:
        hub = EventHub(b": ready\n\n", keep_alive_s=30)
        peer, thread = self.listen(hub, messages=2)
        hub.publish("first\n\n")
        self.assertTrue(wait_until(lambda: len(peer.written) == 1, timeout=5))
        for number in range(BACKLOG + 5):
            hub.publish(f"{number}\n\n")
        self.leave(hub, peer, thread)
        kept = peer.written[1].decode().split()
        self.assertEqual(kept, [str(number) for number in range(5, BACKLOG + 5)])


class SlotTest(unittest.TestCase):
    """Browsers share eight streams. The display has two of its own that they cannot take."""

    def open(self, hub: EventHub, display: bool) -> SlowPeer:
        peer = SlowPeer(writes_before_it_leaves=1)
        stream = threading.Thread(
            target=hub.stream, args=(cast("Request", peer),), kwargs={"display": display}
        )
        stream.daemon = True
        stream.start()
        self.addCleanup(peer.close)
        self.addCleanup(peer.gate.set)
        return peer

    def test_open_browsers_leave_the_display_its_stream(self) -> None:
        hub = EventHub(b": ready\n\n", keep_alive_s=30)
        browsers = [self.open(hub, display=False) for _ in range(MAX_LISTENERS)]
        self.assertTrue(wait_until(lambda: hub.listeners == MAX_LISTENERS, timeout=5))
        one_too_many = self.open(hub, display=False)
        self.assertTrue(wait_until(lambda: one_too_many.refused == [503], timeout=5))
        self.assertEqual(one_too_many.codes, ["too_many_streams"])
        displays = [self.open(hub, display=True) for _ in range(DISPLAY_LISTENERS)]
        total = MAX_LISTENERS + DISPLAY_LISTENERS
        self.assertTrue(wait_until(lambda: hub.listeners == total, timeout=5))
        self.assertEqual([peer.refused for peer in browsers + displays], [[]] * total)
        third = self.open(hub, display=True)
        self.assertTrue(wait_until(lambda: third.refused == [503], timeout=5))

    def test_a_stream_whose_peer_closed_gives_up_its_place_at_once(self) -> None:
        """A page loaded nine times in a row: each time its old stream is closed properly."""
        hub = EventHub(b": ready\n\n", keep_alive_s=30)
        for _ in range(MAX_LISTENERS + 1):
            before = self.open(hub, display=False)
            self.assertTrue(wait_until(lambda: hub.listeners == 1, timeout=5))
            before.far_end.close()  # nothing was written since: the hub would not notice
        after = self.open(hub, display=False)
        self.assertTrue(wait_until(lambda: hub.listeners == 1, timeout=5))
        self.assertEqual(after.refused, [])

    def test_a_closed_stream_ends_when_another_one_is_opened(self) -> None:
        hub = EventHub(b": ready\n\n", keep_alive_s=30)
        peer = SlowPeer(writes_before_it_leaves=5)
        self.addCleanup(peer.close)
        peer.gate.set()
        thread = threading.Thread(target=hub.stream, args=(cast("Request", peer),), daemon=True)
        thread.start()
        self.assertTrue(wait_until(lambda: hub.listeners == 1, timeout=5))
        peer.far_end.close()
        peer.hang_up()  # as the system does once the connection is shut down
        self.open(hub, display=False)
        thread.join(5)
        self.assertFalse(thread.is_alive(), "its thread does not wait for the next sign of life")


class PowerButtonTest(unittest.TestCase):
    """A short press switches the screen. Holding the button asks the surface.

    Only without a living display holding it switches off directly.
    """

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(self.folder)}):
            self.app = App(Paths.from_environment())
        self.peer = SlowPeer(writes_before_it_leaves=1)
        self.addCleanup(self.peer.close)
        self.peer.gate.set()
        listener = threading.Thread(
            target=self.app.events.stream, args=(cast("Request", self.peer),), daemon=True
        )
        listener.start()
        self.assertTrue(wait_until(lambda: self.app.events.listeners == 1, timeout=5))
        self.addCleanup(listener.join, 5)
        self.addCleanup(self.app.events.publish, "event: end of the test\n\n")
        self.addCleanup(self.peer.hang_up)

    def screen(self) -> tuple[str, bool]:
        device = self.app.state.current()["device"]
        return device["screen"], device["night"]

    def test_living_display_is_asked(self) -> None:
        self.app.display.pulse()
        with (
            mock.patch.object(self.app.screen, "switch_on") as switch_on,
            mock.patch.object(self.app.power, "shutdown_now") as off,
        ):
            self.app._long_press()
        self.assertTrue(wait_until(lambda: self.peer.written, timeout=5))
        self.assertEqual(self.peer.written, [b"event: shutdown\ndata: {}\n\n"])
        switch_on.assert_called_once_with()  # dark or switched off: on for the question
        off.assert_not_called()

    def test_question_switches_the_screen_on(self) -> None:
        self.app.display.pulse()
        self.app._short_press()
        self.assertEqual(self.screen(), ("off", True))
        self.app._long_press()
        self.assertEqual(self.screen(), ("on", False))

    def test_without_a_living_display_holding_switches_off(self) -> None:
        self.app.display._last_pulse = time.monotonic() - display_unit.UNRESPONSIVE_S - 1
        with mock.patch.object(self.app.power, "shutdown_now") as off:
            self.app._short_press()
            off.assert_not_called()
            self.assertEqual(self.screen(), ("off", True), "the service switches the screen itself")
            self.app._long_press()
        off.assert_called_once_with()
        self.assertEqual(self.peer.written, [])

    def test_short_press_switches_the_screen_and_tells_at_once(self) -> None:
        self.app.display.pulse()
        self.assertEqual(self.screen(), ("on", False))
        with mock.patch.object(self.app.state, "touch") as touch:
            self.app._short_press()
            touch.assert_called_once_with()  # the state goes out now, not within 5 s
        self.assertEqual(self.screen(), ("off", True))
        self.app._short_press()
        self.assertEqual(self.screen(), ("on", False))
        self.assertEqual(self.peer.written, [], "no question")

    def test_restarted_service_starts_with_the_screen_on(self) -> None:
        self.app._short_press()
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(self.folder)}):
            restarted = App(Paths.from_environment())
        self.assertEqual(restarted.state.current()["device"]["screen"], "on")

"""Places for connections: strangers in the network crowd out neither the display nor each other."""

from __future__ import annotations

import contextlib
import socket
import threading
import unittest
from unittest import mock

from service.frame_service.pairing.callers import STRANGER as STRANGER_CALLER
from service.frame_service.pairing.callers import Caller
from service.frame_service.server.http import Server
from service.frame_service.server.slots import Slots

STRANGER, NEIGHBOUR, DISPLAY = "192.0.2.7", "192.0.2.8", "127.0.0.1"


class SlotsCase(unittest.TestCase):
    """Places of a small server (10 in all, 4 kept for the display, 3 per address)."""

    def setUp(self) -> None:
        self.now = 0.0
        self.slots = Slots(total=10, local_only=4, per_address=3, head_s=0.2, stranger_s=0.5)
        self.slots.clock = lambda: self.now

    def later(self, seconds: float) -> None:
        """Let time pass for the places, then sweep them."""
        self.now += seconds
        self.slots.sweep_once()

    def connection(self) -> tuple[socket.socket, socket.socket]:
        """Return (the side of the service, the side of the asker) of a new connection."""
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        return ours, theirs

    def take(self, address: str, answering: bool = True) -> tuple[bool, socket.socket]:
        """Open a connection from `address`. Return whether it got a place and the asker's side."""
        ours, theirs = self.connection()
        taken = self.slots.take(ours, address)
        if taken and answering:
            self.slots.answering(ours)
        return taken, theirs

    @staticmethod
    def shut_down(theirs: socket.socket) -> bool:
        """Tell whether the service shut the connection down."""
        theirs.settimeout(0.1)
        try:
            return theirs.recv(10) == b""
        except socket.timeout:
            return False


class PlacesTest(SlotsCase):
    """Who gets a place while requests are being answered."""

    def test_places_are_kept_for_the_display(self) -> None:
        for number in range(6):
            self.assertTrue(self.take(f"192.0.2.{number}")[0], number)
        self.assertFalse(self.take(STRANGER)[0], "the network has used up its places")
        for number in range(4):
            self.assertTrue(self.take(DISPLAY)[0], f"the display gets place {number}")
        self.assertFalse(self.take(DISPLAY)[0], "all places are used")

    def test_one_address_holds_a_few_places_only(self) -> None:
        for _ in range(3):
            self.assertTrue(self.take(STRANGER)[0])
        self.assertFalse(self.take(STRANGER)[0])
        self.assertTrue(self.take(NEIGHBOUR)[0], "another device is not kept out")

    def test_the_display_has_no_limit_per_address(self) -> None:
        for number in range(10):
            self.assertTrue(self.take(DISPLAY)[0], number)

    def test_a_place_given_back_is_free_again(self) -> None:
        ours, _ = self.connection()
        for _ in range(3):
            self.take(STRANGER)
        self.assertFalse(self.slots.take(ours, STRANGER))
        self.slots.give_back(next(iter(self.slots._held)))
        self.assertTrue(self.slots.take(ours, STRANGER))


class WaitingTest(SlotsCase):
    """Connections that send nothing give up their places to those that do."""

    def test_the_longest_waiting_connection_of_an_address_gives_way(self) -> None:
        first = self.take(STRANGER, answering=False)[1]
        others = [self.take(STRANGER, answering=False)[1] for _ in range(2)]
        taken, newest = self.take(STRANGER, answering=False)
        self.assertTrue(taken)
        self.assertTrue(self.shut_down(first), "the one that waited longest is pushed out")
        for theirs in [*others, newest]:
            self.assertFalse(self.shut_down(theirs))

    def test_strangers_that_send_nothing_do_not_keep_a_paired_phone_out(self) -> None:
        silent = [self.take(f"192.0.2.{number}", answering=False)[1] for number in range(6)]
        self.assertTrue(self.take(NEIGHBOUR)[0], "the phone gets a place")
        self.assertTrue(self.shut_down(silent[0]))
        self.assertTrue(self.take(DISPLAY)[0])
        self.assertEqual(
            sum(self.shut_down(theirs) for theirs in silent), 1, "kept for the display"
        )

    def test_a_request_being_answered_is_never_pushed_out(self) -> None:
        uploads = [self.take(f"192.0.2.{number}")[1] for number in range(6)]
        self.assertFalse(self.take(NEIGHBOUR)[0])
        self.assertEqual([self.shut_down(theirs) for theirs in uploads], [False] * 6)

    def test_waiting_too_long_for_the_head_ends_the_connection(self) -> None:
        late = self.take(STRANGER, answering=False)[1]
        answered = self.take(STRANGER)[1]
        idle_display = self.take(DISPLAY, answering=False)[1]
        self.later(0.3)
        self.assertTrue(self.shut_down(late))
        self.assertTrue(self.shut_down(idle_display), "the display, too, sends its head at once")
        self.assertFalse(self.shut_down(answered))
        self.assertEqual(len(self.slots._held), 1)

    def test_a_stranger_being_answered_gives_way(self) -> None:
        """A stranger that asks for a file and never reads it holds no place against others."""
        idle = []
        for number in range(6):
            ours, theirs = self.connection()
            self.slots.take(ours, f"192.0.2.{number}")
            self.slots.answering_stranger(ours)
            idle.append(theirs)
        self.assertTrue(self.take(NEIGHBOUR)[0], "the phone gets a place")
        self.assertEqual([self.shut_down(theirs) for theirs in idle], [True] + [False] * 5)

    def test_the_answer_to_a_stranger_has_a_limit_of_its_own(self) -> None:
        ours, theirs = self.connection()
        self.slots.take(ours, STRANGER)
        self.slots.answering_stranger(ours)
        self.later(0.3)
        self.assertFalse(self.shut_down(theirs), "longer than a head may take")
        self.later(0.3)
        self.assertTrue(self.shut_down(theirs))

    def test_waiting_again_for_the_next_request(self) -> None:
        ours, theirs = self.connection()
        self.slots.take(ours, STRANGER)
        self.slots.answering(ours)
        self.later(0.3)
        self.assertFalse(self.shut_down(theirs), "a long answer is no waiting")
        self.slots.waiting(ours)  # idle, kept alive for the next request
        self.later(0.3)
        self.assertTrue(self.shut_down(theirs))


class RefusedStrangerTest(unittest.TestCase):
    """A stranger refused for a foreign origin can be pushed out while its rest is taken in."""

    def setUp(self) -> None:
        app = mock.Mock()
        app.pairing.identify.return_value = Caller(STRANGER_CALLER)
        self.server = server = Server(("127.0.0.1", 0), app, [])
        self.addCleanup(server.server_close)
        self.now = 0.0
        server.slots = Slots(head_s=5, stranger_s=0.2)
        server.slots.clock = lambda: self.now
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

    def trickle(self, connection: socket.socket, stop: threading.Event) -> None:
        """Send one byte of the announced body every 0.1 s, as a slow sender does."""
        with contextlib.suppress(OSError):  # closed by the server: what the test waits for
            while not stop.wait(0.1):
                connection.sendall(b"x")

    def test_a_refused_stranger_gives_way_while_its_body_is_taken_in(self) -> None:
        connection = socket.create_connection(("127.0.0.1", self.server.server_address[1]))
        self.addCleanup(connection.close)
        connection.sendall(
            b"POST /api/v2/photos HTTP/1.1\r\nHost: 127.0.0.1\r\n"
            b"Origin: http://boese.example\r\nContent-Length: 100000\r\n\r\n"
        )
        stop = threading.Event()
        self.addCleanup(stop.set)
        threading.Thread(target=self.trickle, args=(connection, stop), daemon=True).start()
        connection.settimeout(2)
        self.assertTrue(connection.recv(200).startswith(b"HTTP/1.1 403"))
        self.now += 0.4  # longer than a stranger may take, shorter than the rest is taken in
        self.server.slots.sweep_once()
        self.assertEqual(self.server.slots._held, {}, "it gave up its place")


if __name__ == "__main__":
    unittest.main()

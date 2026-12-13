"""Limits of an upload while it arrives: a lowest speed, and room kept for those still running.

The speed is tried with a clock of the test (the real limits are a minute and more). The
running service with real uploads is in `test_api_v2_upload.py` and `test_http_slow_clients.py`.
"""

from __future__ import annotations

import socket
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.api_v2 import photo_upload
from service.frame_service.api_v2.photo_upload import GRACE_S, MIN_BYTES_PER_S
from service.frame_service.photos.upload_room import NoRoomError, UploadRoom

MEBIBYTE = 1024 * 1024


class Sender:
    """Stands in for an uploading connection: every read brings `piece` bytes after `pause_s`."""

    def __init__(self, piece: int, pause_s: float, stall_s: float = 0.0) -> None:
        self.now = 0.0
        self._piece, self._pause_s, self._stall_s = piece, pause_s, stall_s
        self.rfile = self

    def read1(self, wanted: int) -> bytes:
        self.now += self._pause_s + self._stall_s
        self._stall_s = 0.0  # only before the first piece
        return b"x" * min(wanted, self._piece)

    def clock(self) -> float:
        return self.now


class SpeedTest(unittest.TestCase):
    """An upload has to keep to a lowest average speed. A slow Wi-Fi is far above it."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.target = Path(directory.name) / "upload.jpg"

    def copy(self, sender: Sender, length: int) -> None:
        request: Any = sender
        photo_upload._copy(request, self.target, length, sender.clock)

    def test_the_lowest_speed_is_generous(self) -> None:
        self.assertLessEqual(MIN_BYTES_PER_S, 64 * 1024, "a weak Wi-Fi brings a multiple")
        self.assertGreaterEqual(GRACE_S, 60, "a pause at the start costs nothing")
        self.assertFalse(photo_upload.too_slow(0, GRACE_S))
        self.assertFalse(photo_upload.too_slow(10 * MIN_BYTES_PER_S, GRACE_S + 10))
        self.assertTrue(photo_upload.too_slow(10 * MIN_BYTES_PER_S - 1, GRACE_S + 10))

    def test_a_phone_on_a_weak_network_gets_its_photo_through(self) -> None:
        length = 8 * MEBIBYTE
        weak = Sender(piece=100_000, pause_s=1.0)  # 100 kB/s (0.8 Mbit/s): 84 s for the photo
        self.copy(weak, length)
        self.assertEqual(self.target.stat().st_size, length)
        self.assertGreater(weak.now, 80)

    def test_a_phone_below_the_lowest_speed_is_given_up(self) -> None:
        slow = Sender(piece=30_000, pause_s=1.0)  # 30 kB/s, below 64 KiB/s
        with self.assertRaises(socket.timeout):
            self.copy(slow, 8 * MEBIBYTE)

    def test_a_body_that_trickles_in_is_given_up(self) -> None:
        trickle = Sender(piece=1, pause_s=29.0)  # below the limit per read, for days
        with self.assertRaises(socket.timeout):
            self.copy(trickle, 80 * MEBIBYTE)
        self.assertLess(trickle.now, GRACE_S + 30, "given up at the first look after the grace")

    def test_a_stall_within_the_grace_is_no_fault(self) -> None:
        stalled = Sender(piece=200_000, pause_s=1.0, stall_s=55.0)  # a network that wakes up
        self.copy(stalled, 6 * MEBIBYTE)
        self.assertEqual(self.target.stat().st_size, 6 * MEBIBYTE)

    def test_the_end_of_the_connection_is_told_from_slowness(self) -> None:
        gone = Sender(piece=0, pause_s=0.1)
        with self.assertRaises(ConnectionError):
            self.copy(gone, 1000)


class RoomTest(unittest.TestCase):
    """Uploads at the same time do not each count the same free space."""

    def setUp(self) -> None:
        self.free = 1000
        self.room = UploadRoom(lambda: self.free, free_min_bytes=500)

    def fits(self, length: int) -> bool:
        try:
            with self.room.reserved(length):
                return True
        except NoRoomError:
            return False

    def test_one_upload_is_checked_against_the_free_space(self) -> None:
        self.assertTrue(self.fits(500))
        self.assertFalse(self.fits(501), "the reserve stays free")

    def test_running_uploads_keep_their_room(self) -> None:
        with self.room.reserved(200), self.room.reserved(200):
            self.assertTrue(self.fits(100))
            self.assertFalse(self.fits(101), "each fits alone, together they would not")
        self.assertTrue(self.fits(500), "the room is free again when they are done")

    def test_the_room_told_is_what_the_next_upload_gets(self) -> None:
        self.assertEqual(self.room.available_bytes(), 500)
        with self.room.reserved(200):
            self.assertEqual(self.room.available_bytes(), 300)
            self.assertTrue(self.fits(300))
            self.assertFalse(self.fits(301))
            self.assertEqual(self.room.available_bytes(free_bytes=600), 0, "never below nothing")
        self.free = 400
        self.assertEqual(self.room.available_bytes(), 0)
        self.assertEqual(self.room.available_bytes(free_bytes=900), 400, "a free space given")

    def test_room_is_given_back_after_a_failure(self) -> None:
        with self.assertRaises(ConnectionError), self.room.reserved(500):
            raise ConnectionError
        self.assertTrue(self.fits(500))

    def test_many_at_once_never_take_the_reserve(self) -> None:
        inside, most = [0], [0]
        count = threading.Lock()

        def upload() -> None:
            try:
                with self.room.reserved(100):
                    with count:
                        inside[0] += 1
                        most[0] = max(most[0], inside[0])
                    started.wait(2)
                    with count:
                        inside[0] -= 1
            except NoRoomError:
                return

        started = threading.Event()
        threads = [threading.Thread(target=upload) for _ in range(10)]
        for thread in threads:
            thread.start()
        started.set()
        for thread in threads:
            thread.join()
        self.assertLessEqual(most[0], 5)


class ReceiveTest(unittest.TestCase):
    """`receive` answers 507 when the uploads still arriving have taken the room."""

    def test_an_upload_beside_a_running_one_is_refused_before_it_is_read(self) -> None:
        room = UploadRoom(lambda: 1000, free_min_bytes=500)
        request = mock.Mock()
        request.app.paths.limits.upload_max_bytes = 10_000
        request.app.photos.upload_room = room
        request.content_length.return_value = 300
        request.reject.side_effect = AssertionError("refused")
        with room.reserved(300), self.assertRaises(AssertionError):
            photo_upload.receive(request, "a.jpg")
        request.reject.assert_called_once_with(507, "storage_full", photo_upload.DISK_FULL)
        request.rfile.read1.assert_not_called()


if __name__ == "__main__":
    unittest.main()

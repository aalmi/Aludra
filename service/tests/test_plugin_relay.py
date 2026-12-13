"""The relay: a data part holds a Unix socket, the service carries its bytes to the source."""

from __future__ import annotations

import hashlib
import os
import socket
import threading
import time
import unittest

from frame_runner import wire

from service.frame_service.plugins.broker import Broker
from service.frame_service.plugins.relay import CHUNK_BYTES, Relay
from service.tests.runner_support import RunnerCase
from service.tests.test_plugin_network import serve

WAIT_S = 5.0
MUCH = 3 * 2**20
# Sets what `http.client` sets on its connections, and one option of the socket itself.
OPTIONS = """
    import socket

    def fetch(request):
        connection = socket.create_connection(("127.0.0.1", request["port"]), timeout=5)
        connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        connection.sendall(b"GET / HTTP/1.0\\r\\n\\r\\n")
        return {"data": {"answer": connection.recv(1000).decode()[:15]}}
"""


class Carrying(unittest.TestCase):
    """Bytes and endings pass between the end of the data part and the source."""

    def setUp(self) -> None:
        """Join one connection: `source` is the far side, `part` the end of the data part."""
        self.relay = Relay()
        self.addCleanup(self.relay.close)
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        outer = socket.create_connection(server.getsockname())
        self.source, _address = server.accept()
        self.part = self.relay.join(outer)
        for end in (self.source, self.part):
            end.settimeout(WAIT_S)
            self.addCleanup(end.close)

    def test_bytes_pass_both_ways(self) -> None:
        self.part.sendall(b"question")
        self.assertEqual(self.source.recv(100), b"question")
        self.source.sendall(b"answer")
        self.assertEqual(self.part.recv(100), b"answer")

    def test_much_data_arrives_whole_although_the_reader_starts_late(self) -> None:
        sent = os.urandom(MUCH)
        sender = threading.Thread(target=self.source.sendall, args=(sent,))
        sender.start()
        self.addCleanup(sender.join)
        time.sleep(0.3)  # the relay cannot pass anything on yet: nobody reads
        got = hashlib.sha256()
        left = MUCH
        while left:
            part = self.part.recv(CHUNK_BYTES)
            self.assertTrue(part, "ended early")
            got.update(part)
            left -= len(part)
        self.assertEqual(got.digest(), hashlib.sha256(sent).digest())

    def test_the_end_of_the_source_reaches_the_data_part_after_its_last_bytes(self) -> None:
        self.source.sendall(b"last words")
        self.source.close()
        self.assertEqual(self.part.recv(100), b"last words")
        self.assertEqual(self.part.recv(100), b"")

    def test_a_data_part_that_ends_its_side_still_gets_the_answer(self) -> None:
        self.part.sendall(b"all I ask")
        self.part.shutdown(socket.SHUT_WR)
        self.assertEqual(self.source.recv(100), b"all I ask")
        self.assertEqual(self.source.recv(100), b"", "the source sees the end")
        self.source.sendall(b"answer")
        self.assertEqual(self.part.recv(100), b"answer")

    def test_a_connection_the_source_resets_ends_for_the_data_part(self) -> None:
        linger = b"\x01\x00\x00\x00\x00\x00\x00\x00"  # on, zero seconds: close resets
        self.source.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
        self.source.close()
        try:
            self.assertEqual(self.part.recv(100), b"")
        except ConnectionError:
            return  # as good an end

    def test_closing_the_relay_delivers_what_was_sent_last_and_ends_the_connection(self) -> None:
        self.part.sendall(b"report nobody answers")
        self.part.close()
        self.relay.close()
        self.assertEqual(self.source.recv(100), b"report nobody answers")
        self.assertEqual(self.source.recv(100), b"", "no connection outlasts the run")


class HandedOver(unittest.TestCase):
    """What the broker hands to a data part."""

    def test_a_data_part_gets_a_unix_socket_and_the_service_keeps_the_connection(self) -> None:
        server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(server.close)
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        with Broker((), True, time.monotonic() + 10) as broker:
            port = server.getsockname()[1]
            wire.send(theirs, {"host": "127.0.0.1", "port": port, "family": socket.AF_INET})
            self.assertTrue(broker.answer(ours))
            answer, fds = wire.receive(theirs)
            self.assertEqual((answer, len(fds)), ({"ok": True}, 1))
            handed = socket.socket(fileno=fds[0])
            self.addCleanup(handed.close)
            self.assertEqual(handed.family, socket.AF_UNIX, "a socket of the network was handed")
            accepted, _address = server.accept()
            self.addCleanup(accepted.close)
            accepted.settimeout(WAIT_S)
            handed.sendall(b"through the relay")
            self.assertEqual(accepted.recv(100), b"through the relay")
        self.assertEqual(accepted.recv(100), b"", "closed when the run ends")


class OptionsOfTheConnection(RunnerCase):
    """Code written for TCP sockets works on the end a data part gets."""

    def test_options_of_tcp_are_accepted_on_a_granted_connection(self) -> None:
        outcome = self.run_plugin(OPTIONS, {"port": serve(self)})
        self.assertEqual(outcome.result, {"data": {"answer": "HTTP/1.0 200 OK"}}, outcome.error)

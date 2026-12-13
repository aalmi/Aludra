"""The network of a data part: its guard, the broker of the service and both together."""

from __future__ import annotations

import http.server
import ipaddress
import socket
import threading
import time
import unittest
from typing import Any
from unittest import mock

from frame_runner import wire
from frame_runner.guard import NetworkGuard

from service.frame_service.plugins.broker import (
    DENIED_MAX,
    MAX_CONNECTIONS,
    Broker,
    on_the_internet,
)
from service.frame_service.plugins.executor import Outcome
from service.frame_service.plugins.worker import REPORTED_MAX
from service.tests.plugin_support import JournalCase, WorkerRig
from service.tests.runner_support import OPEN_URL, RunnerCase

# Asks the broker directly for a host, past the guard: the broker decides by itself.
PAST_THE_GUARD = """
    import socket
    from frame_runner import wire

    def fetch(request):
        for fd in range(3, 30):
            try:
                channel = socket.socket(fileno=fd)
            except OSError:
                continue
            if channel.family == socket.AF_UNIX:
                wire.send(channel, {"host": request["host"], "port": 80, "family": 2})
                return {"data": {"answer": wire.receive(channel)[0]}}
            channel.detach()
        return {"data": {}}
"""


def serve(case: unittest.TestCase) -> int:
    """Start a web server on this machine for the test. Return its port."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"hello from the test")

        def log_message(self, format: str, *arguments: Any) -> None:  # noqa: A002 - base class
            del format, arguments

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    case.addCleanup(thread.join)
    case.addCleanup(server.server_close)
    case.addCleanup(server.shutdown)
    return int(server.server_address[1])


class NetworkOfThePlugin(RunnerCase):
    """A data part reaches only hosts of its description. Tests stay on this machine."""

    def test_undeclared_host_is_refused_and_named(self) -> None:
        outcome = self.failure(OPEN_URL, {"url": "http://example.invalid/"})
        self.assertIn("host not named in plugin.json: example.invalid", outcome.error)
        self.assertEqual(outcome.denied, ["example.invalid"])
        declared = self.failure(
            OPEN_URL, {"url": "http://example.invalid/"}, network=("api.example.org",)
        )
        self.assertEqual(declared.denied, ["example.invalid"])

    def test_address_that_is_not_declared_is_refused(self) -> None:
        outcome = self.failure(OPEN_URL, {"address": "192.0.2.1"}, network=("api.example.org",))
        self.assertIn("PermissionError", outcome.error)
        self.assertEqual(outcome.denied, ["192.0.2.1"])

    def test_loopback_is_open_in_test_mode(self) -> None:
        url = f"http://127.0.0.1:{serve(self)}/"
        outcome = self.run_plugin(OPEN_URL, {"url": url})
        self.assertEqual(outcome, Outcome(result={"data": {"body": "hello from the test"}}))

    def test_broker_refuses_what_the_guard_was_not_asked_about(self) -> None:
        outcome = self.run_plugin(PAST_THE_GUARD, {"host": "example.invalid"})
        self.assertEqual((outcome.result or {})["data"]["answer"], {"ok": False, "denied": True})
        self.assertEqual(outcome.denied, ["example.invalid"])


class GuardRules(unittest.TestCase):
    """The rules of the guard, without installing it in the test process."""

    def guard(self, *hosts: str, loopback: bool = False) -> NetworkGuard:
        return NetworkGuard(list(hosts), loopback, None)

    def test_declared_names_and_names_below_a_wildcard(self) -> None:
        guard = self.guard("api.example.org", "*.example.net")
        for allowed in ("api.example.org", "API.Example.ORG.", "a.example.net", "a.b.example.net"):
            self.assertTrue(guard.allows(allowed), allowed)
        others = ("example.org", "x.api.example.org", "api.example.org.evil.test", "example.net")
        for refused in (*others, "evilexample.net", "a.example.net.evil.test", "", "203.0.113.7"):
            self.assertFalse(guard.allows(refused), refused)

    def test_names_whose_first_part_ends_like_the_pattern(self) -> None:
        guard = self.guard("*-api.example.org")
        for allowed in ("north-api.example.org", "a-b-api.example.org", "North-API.example.org."):
            self.assertTrue(guard.allows(allowed), allowed)
        others = ("example.org", "www.example.org", "api.example.org", "-api.example.org")
        below = ("a.north-api.example.org", "evil.test.x-api.example.org")
        for refused in (*others, *below, "north-api.example.org.evil.test", "northapi.example.org"):
            self.assertFalse(guard.allows(refused), refused)

    def test_only_a_host_name_fits_an_entry(self) -> None:
        # The resolver cuts a name at a NUL byte: what is left here is the address 1.1.1.1.
        guard = self.guard("*-api.example.org", "*.example.net", "api.example.org")
        cut = ("16843009\x00-api.example.org", "1.1.1.1\x00.example.net", "api.example.org\x00")
        odd = ("a b.example.net", "a/b.example.net", "a..example.net", ".example.net")
        long = ("x" * 64 + ".example.net", ".".join(["x" * 60] * 4) + ".example.net")
        for refused in (*cut, *odd, *long, "\u00fc.example.net", "a_b.example.net"):
            self.assertFalse(guard.allows(refused), repr(refused))
        for allowed in ("x" * 63 + ".example.net", "0-9.example.net", "xn--bcher-kva.example.net"):
            self.assertTrue(guard.allows(allowed), allowed)

    def test_loopback_only_where_it_is_allowed(self) -> None:
        names = ("localhost", "LOCALHOST", "127.0.0.1", "127.8.9.10", "::1")
        closed, opened = self.guard("127.0.0.1"), self.guard(loopback=True)
        self.assertEqual([closed.allows(name) for name in names], [False] * 5)
        self.assertEqual([opened.allows(name) for name in names], [True] * 5)

    def test_names_are_not_resolved_but_handed_on(self) -> None:
        guard = self.guard("api.example.org")
        with mock.patch.object(socket, "getaddrinfo") as resolve:
            found = guard._getaddrinfo("api.example.org", "https")
            resolve.assert_not_called()
        self.assertEqual(
            [(entry[0], entry[4]) for entry in found],
            [
                (socket.AF_INET, ("api.example.org", 443)),
                (socket.AF_INET6, ("api.example.org", 443, 0, 0)),
            ],
        )
        only_six = guard._getaddrinfo(b"api.example.org", 80, socket.AF_INET6)
        self.assertEqual([entry[0] for entry in only_six], [socket.AF_INET6])
        with self.assertRaises(socket.gaierror):
            guard._getaddrinfo("api.example.org", 53, 0, socket.SOCK_DGRAM)

    def test_undeclared_name_is_refused_and_noted_once(self) -> None:
        guard = self.guard("api.example.org")
        for name in ("tracker.example.com", b"tracker.example.com", "tracker.example.com"):
            with self.assertRaisesRegex(PermissionError, "not named in plugin.json: tracker"):
                guard._getaddrinfo(name, 443)
        self.assertEqual(guard.denied, ["tracker.example.com"])

    def test_only_internet_sockets_and_declared_hosts_are_connected(self) -> None:
        guard = self.guard("api.example.org")
        for family, kind, address in (
            (socket.AF_INET, socket.SOCK_STREAM, ("198.51.100.9", 443)),
            (socket.AF_INET, socket.SOCK_DGRAM, ("api.example.org", 53)),
            (socket.AF_UNIX, socket.SOCK_STREAM, "/run/x"),
        ):
            connection = socket.socket(family, kind)
            self.addCleanup(connection.close)
            with self.assertRaises(PermissionError):
                guard._guarded_connect(connection, address)
        self.assertEqual(guard.denied, ["198.51.100.9", "('api.example.org', 53)", "/run/x"])

    def test_without_a_broker_there_is_no_connection(self) -> None:
        connection = socket.socket()
        self.addCleanup(connection.close)
        with self.assertRaises(ConnectionRefusedError):
            self.guard("api.example.org")._guarded_connect(connection, ("api.example.org", 443))


class BrokerAndGuard(unittest.TestCase):
    """The broker of the service answers the guard over a channel, as in a run."""

    def connect(self, guard_hosts: tuple[str, ...], broker: Broker, address: Any) -> socket.socket:
        """Connect through a guard whose broker answers in a thread. Return the socket."""
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        answering = threading.Thread(target=broker.answer, args=(ours,))
        answering.start()
        self.addCleanup(answering.join)
        connection = socket.socket()
        self.addCleanup(connection.close)
        connection.settimeout(5)
        NetworkGuard(list(guard_hosts), True, theirs)._guarded_connect(connection, address)
        return connection

    def test_connected_socket_takes_the_place_of_the_plugins_own(self) -> None:
        broker = Broker((), True, time.monotonic() + 10)
        connection = self.connect((), broker, ("127.0.0.1", serve(self)))
        connection.sendall(b"GET / HTTP/1.0\r\n\r\n")
        self.assertIn(b"hello from the test", connection.recv(1000) + connection.recv(1000))
        self.assertEqual(connection.gettimeout(), 5)

    def test_broker_keeps_its_copy_of_a_handed_socket_until_the_run_ends(self) -> None:
        with socket.create_server(("127.0.0.1", 0)) as server:
            with Broker((), True, time.monotonic() + 10) as broker:
                connection = self.connect((), broker, server.getsockname())
                accepted, _ = server.accept()
                self.addCleanup(accepted.close)
                accepted.settimeout(0.2)
                connection.close()  # the data part is done with it
                with self.assertRaises(socket.timeout, msg="still open in the broker"):
                    accepted.recv(1)
            accepted.settimeout(5)
            self.assertEqual(accepted.recv(1), b"", "closed for good when the run ends")

    def test_broker_refuses_although_the_guard_lets_through(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        with self.assertRaises(PermissionError):
            self.connect((), broker, ("127.0.0.1", 80))
        self.assertEqual(broker.denied, ["127.0.0.1"])


class BrokerRules(unittest.TestCase):
    """What the broker grants, without a data part."""

    def ask(self, broker: Broker, **request: Any) -> tuple[dict[str, Any], list[int]]:
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        wire.send(theirs, {"port": 443, "family": socket.AF_INET, **request})
        self.assertTrue(broker.answer(ours))
        answer, fds = wire.receive(theirs)
        for fd in fds:
            self.addCleanup(socket.close, fd)
        return answer, fds

    def test_declared_name_leading_into_the_home_network_is_refused(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        for address in ("127.0.0.1", "192.168.1.1", "10.0.0.8", "169.254.1.1", "100.64.0.1"):
            found = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))]
            with mock.patch.object(socket, "getaddrinfo", return_value=found):
                answer, fds = self.ask(broker, host="api.example.org")
            self.assertEqual((answer, fds), ({"ok": False, "denied": True}, []), address)
        self.assertEqual(broker.denied, ["api.example.org (not on the internet)"])

    def test_an_address_that_carries_one_of_the_home_network_is_refused(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        # NAT64 (well-known and local prefix), 6to4, IPv4 compatible and IPv4 mapped (both forms)
        # around 192.168.1.1. DNS64 makes such. Multicast is no source either.
        carrying = (
            "64:ff9b::c0a8:101", "64:ff9b:1::c0a8:101", "2002:c0a8:101::1", "::c0a8:101",
            "::ffff:192.168.1.1", "::ffff:0:192.168.1.1", "ff02::1",
        )  # fmt: skip
        for address in carrying:
            found = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", (address, 443, 0, 0))]
            with mock.patch.object(socket, "getaddrinfo", return_value=found):
                answer, fds = self.ask(broker, host="api.example.org", family=socket.AF_INET6)
            self.assertEqual((answer, fds), ({"ok": False, "denied": True}, []), address)
        multicast = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("224.0.0.1", 443))]
        with mock.patch.object(socket, "getaddrinfo", return_value=multicast):
            answer, fds = self.ask(broker, host="api.example.org")
        self.assertEqual((answer, fds), ({"ok": False, "denied": True}, []))
        self.assertTrue(on_the_internet(ipaddress.ip_address("64:ff9b::808:808")))
        # 6to4 is refused also around a public address (broker.REFUSED_IPV6).
        self.assertFalse(on_the_internet(ipaddress.ip_address("2002:808:808::1")))
        self.assertTrue(on_the_internet(ipaddress.ip_address("2606:4700::1111")))

    def test_a_name_cut_short_by_a_nul_byte_is_refused_before_it_is_looked_up(self) -> None:
        broker = Broker(("*-api.example.org",), False, time.monotonic() + 10)
        with mock.patch.object(socket, "getaddrinfo") as lookup:
            answer, fds = self.ask(broker, host="16843009\x00-api.example.org")
            lookup.assert_not_called()
        self.assertEqual((answer, fds), ({"ok": False, "denied": True}, []))

    def test_a_name_the_resolver_does_not_take_is_an_ordinary_refusal(self) -> None:
        broker = Broker((), True, time.monotonic() + 10)
        answer, fds = self.ask(broker, host="::1%\x00")
        self.assertEqual((answer, fds), ({"ok": False, "error": "name not found"}, []))

    def test_only_so_many_refused_hosts_are_remembered_per_run(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        for number in range(DENIED_MAX + 30):
            answer, _fds = self.ask(broker, host=f"made-up-{number}.example.com")
            self.assertEqual(answer, {"ok": False, "denied": True})
        self.assertEqual(len(broker.denied), DENIED_MAX, "the list grew with every name")
        self.assertEqual(broker.denied[0], "made-up-0.example.com")

    def test_unusable_requests_are_answered_without_a_connection(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        for request in ({"host": 5}, {"port": 0}, {"port": True}, {"family": socket.AF_UNIX}):
            answer, fds = self.ask(broker, **{"host": "api.example.org", **request})
            self.assertEqual((answer["error"], fds), ("unusable request", []), request)

    def test_no_time_left_means_no_connection(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() - 1)
        self.assertEqual(
            self.ask(broker, host="api.example.org")[0], {"ok": False, "timeout": True}
        )

    def test_a_hanging_name_lookup_ends_within_the_time_limit(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        released = threading.Event()
        self.addCleanup(released.set)
        with mock.patch.object(socket, "getaddrinfo", side_effect=lambda *_: released.wait(5)):
            started = time.monotonic()
            answer = self.ask(broker, host="api.example.org", timeout_s=0.3)[0]
        self.assertEqual(answer, {"ok": False, "timeout": True})
        self.assertLess(time.monotonic() - started, 4, "not the 5 s of the lookup")

    def test_all_addresses_of_a_name_share_one_time_limit(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        found = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))
            for address in ("93.184.215.14", "93.184.215.15", "93.184.215.16")
        ]
        given: list[float] = []

        def silent(connection: socket.socket, _address: object) -> None:
            """A connection that never answers uses all the time it gets."""
            given.append(connection.gettimeout() or 0.0)
            time.sleep(given[-1])
            raise socket.timeout

        with (
            mock.patch.object(socket, "getaddrinfo", return_value=found),
            mock.patch.object(socket.socket, "connect", silent),
        ):
            answer = self.ask(broker, host="api.example.org", timeout_s=0.4)[0]
        self.assertEqual(answer, {"ok": False, "timeout": True})
        self.assertLessEqual(sum(given), 0.45, "the later addresses get what is left")

    def test_number_of_connections_is_limited(self) -> None:
        broker = Broker(("api.example.org",), False, time.monotonic() + 10)
        with mock.patch.object(socket, "getaddrinfo", side_effect=OSError):
            for _ in range(MAX_CONNECTIONS):
                self.ask(broker, host="api.example.org")
        self.assertEqual(
            self.ask(broker, host="api.example.org")[0]["error"], "too many connections"
        )

    def test_garbage_ends_the_conversation(self) -> None:
        broker = Broker((), False, time.monotonic() + 10)
        for garbage in (b"[1]\n", b"x" * 2000, b"not json\n", b""):
            ours, theirs = socket.socketpair()
            with ours, theirs:
                theirs.sendall(garbage)
                theirs.shutdown(socket.SHUT_WR)
                self.assertFalse(broker.answer(ours), garbage)


class ReportedHosts(JournalCase):
    """The journal names an undeclared host once, and not without end."""

    def test_only_so_many_hosts_of_a_plugin_are_named_and_remembered(self) -> None:
        rig = WorkerRig(self)
        runs = REPORTED_MAX // DENIED_MAX + 3
        answers = [
            Outcome(result={"data": {}}, denied=[f"run{run}-{n}.example.com" for n in range(20)])
            for run in range(runs)
        ]
        with mock.patch.object(rig.executor, "run", side_effect=answers):
            for _ in range(runs):
                rig.step(due=True)
        said = self.journal.getvalue()
        self.assertEqual(said.count("tried to reach undeclared host"), REPORTED_MAX)
        self.assertEqual(said.count("further undeclared hosts are not named"), 1)
        self.assertEqual(len(rig.worker._reported), REPORTED_MAX, "it grew with every run")

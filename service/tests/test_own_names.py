"""The names the frame answers to (`server/access.py`), with a second frame in the same network.

systemd-resolved is stood in for.
"""

from __future__ import annotations

import threading
import time
import unittest
from typing import Any
from unittest import mock

from service.frame_service.server import access
from service.frame_service.server.access import OwnNames, published_name, verdict


def resolved(answer: str) -> Any:
    """Return a stand-in for asking systemd-resolved that prints `answer`."""

    def ask(*command: str, timeout_s: float) -> str:
        if command[0] != "busctl" or timeout_s > 5:  # a request waits for the answer
            raise ValueError(f"not how resolved is asked: {command}, {timeout_s} s")
        return answer

    return ask


class PublishedNameTest(unittest.TestCase):
    """Only the host name with another number at its end is taken from resolved."""

    def test_the_name_after_a_conflict(self) -> None:
        self.assertEqual(published_name("aludra", resolved('s "aludra2"\n')), "aludra2")
        self.assertEqual(published_name("aludra", resolved('s "Aludra11"\n')), "aludra11")
        self.assertEqual(published_name("frame3", resolved('s "frame7"\n')), "frame7")
        self.assertEqual(published_name("aludra.lan", resolved('s "aludra2"\n')), "aludra2")

    def test_without_a_conflict_there_is_nothing_to_add(self) -> None:
        self.assertEqual(published_name("aludra", resolved('s "aludra"\n')), "")

    def test_anything_else_is_not_a_name_of_the_frame(self) -> None:
        answers = (
            "",  # resolved does not answer, busctl is missing
            's "boese"\n',
            's "aludra2.boese.example"\n',
            's "boese.example"\n',
            's "xaludra2"\n',
            's "aludra-2"\n',
            's "aludra2" "boese"\n',
            'as 2 "aludra2" "boese"\n',
            's ""\n',
        )
        for answer in answers:
            self.assertEqual(published_name("aludra", resolved(answer)), "", answer)
        self.assertEqual(published_name("2", resolved('s "3"\n')), "", "no stem, no name")


class OwnNamesTest(unittest.TestCase):
    """The list of own names follows what resolved publishes, and nothing foreign enters it."""

    def setUp(self) -> None:
        patch = mock.patch("socket.gethostname", return_value="aludra")
        patch.start()
        self.addCleanup(patch.stop)
        resolver = mock.patch.object(access, "RESOLVER_FILE", mock.Mock())
        resolver.start().read_text.return_value = "search fritz.box\n"
        self.addCleanup(resolver.stop)
        self.answer = 's "aludra"\n'
        self.names = OwnNames(lambda host: published_name(host, resolved(self.answer)))

    def allowed(self, host: str) -> bool:
        return verdict("GET", host, None, self.names.get()) == ""

    def test_only_a_port_may_follow_a_name_or_an_address(self) -> None:
        for host in ("[::1]", "[::1]:8080", "::1", "127.0.0.1:80", "aludra.local.:80", "[::1]:"):
            self.assertTrue(self.allowed(host), host)
        bent = ("[::1]evil.example", "[::1].evil.example:80", "[::1]:80evil", "[::1][::1]")
        for host in (*bent, "127.0.0.1:evil.example", "aludra.local:80:80", "[aludra.local"):
            self.assertFalse(self.allowed(host), host)

    def test_a_second_frame_is_reached_under_its_numbered_name(self) -> None:
        self.answer = 's "aludra2"\n'
        for host in ("aludra2.local", "aludra2.local:8080", "aludra2", "aludra2.fritz.box"):
            self.assertTrue(self.allowed(host), host)
        self.assertTrue(self.allowed("aludra.local"), "the fixed name stays")

    def test_a_numbered_name_nobody_published_is_foreign(self) -> None:
        for host in ("aludra2.local", "aludra3", "aludra2.local.boese.example"):
            self.assertFalse(self.allowed(host), host)

    def test_a_bent_name_stays_out_whatever_resolved_says(self) -> None:
        self.answer = 's "boese"\n'
        for host in ("boese", "boese.local", "boese.example", "boese.fritz.box"):
            self.assertFalse(self.allowed(host), host)

    def test_the_list_follows_a_conflict_within_a_minute(self) -> None:
        self.assertFalse(self.allowed("aludra2.local"))
        self.answer = 's "aludra2"\n'
        self.assertFalse(self.allowed("aludra2.local"), "the list is still fresh")
        with mock.patch.object(access, "MAX_AGE_S", 0):
            time.sleep(0.01)
            self.assertTrue(self.allowed("aludra2.local"))

    def test_without_resolved_the_names_are_those_of_the_host(self) -> None:
        names = OwnNames(None).get()
        self.assertLessEqual({"aludra", "aludra.local", "aludra.fritz.box"}, names)
        self.assertNotIn("aludra2.local", names)


class RenewalTest(unittest.TestCase):
    """While one request renews the list, the others go on with the one they have."""

    def test_requests_do_not_wait_for_a_slow_answer(self) -> None:
        asking, answered = threading.Event(), threading.Event()
        slow = [False]

        def published(_host: str) -> str:
            if slow[0]:
                asking.set()
                answered.wait(5)
            return ""

        names = OwnNames(published)
        first = names.get()
        slow[0] = True
        with mock.patch.object(access, "MAX_AGE_S", 0):
            time.sleep(0.01)
            renewing = threading.Thread(target=names.get)
            renewing.start()
            self.assertTrue(asking.wait(5))
            started = time.monotonic()
            self.assertEqual(names.get(), first)
            self.assertLess(time.monotonic() - started, 4, "not the 5 s of the slow answer")
            answered.set()
            renewing.join()


if __name__ == "__main__":
    unittest.main()

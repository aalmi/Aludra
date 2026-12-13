"""The broker channel cannot hold the executor past the time limit of a data part.

A data part that sends half a message and then sleeps, or one that asks and asks but never
reads the answers, used to keep the executor waiting until the data part ended by itself: the
30 s of the time limit no longer counted. And threads of a data part that connected at the same
moment mixed up their questions on the channel, which then broke.
"""

from __future__ import annotations

import time

from service.frame_service.plugins.executor import Executor
from service.tests.runner_support import RunnerCase
from service.tests.test_plugin_network import serve

# Finds the channel among the open descriptors, as a data part could, past the guard.
FIND_CHANNEL = """
    import os, socket, stat, threading, time

    def channel():
        for fd in range(3, 64):
            try:
                if stat.S_ISSOCK(os.fstat(fd).st_mode):
                    return fd
            except OSError:
                continue
        raise RuntimeError("no channel")
"""
HALF_A_MESSAGE = (
    FIND_CHANNEL
    + """
    def fetch(request):
        os.write(channel(), b'{"host": "exa')
        time.sleep(request["sleep"])
        return {"data": {"slept": True}}
"""
)
NEVER_READS = (
    FIND_CHANNEL
    + """
    def ask(fd):
        line = b'{"host": "undeclared.example.org", "port": 443, "family": 2}\\n'
        try:
            while True:
                os.write(fd, line)
                time.sleep(0.002)  # one question per read of the executor: no garbled message
        except OSError:
            return  # the executor gave up the channel

    def fetch(request):
        threading.Thread(target=ask, args=(channel(),), daemon=True).start()
        time.sleep(request["sleep"])
        return {"data": {"slept": True}}
"""
)
LIMIT_S = 2
SLEEP_S = 8


class SlowChannel(RunnerCase):
    """The time limit holds whatever the data part does with its channel."""

    def setUp(self) -> None:
        super().setUp()
        self.executor = Executor(test=True, scratch=self.root / "scratch", time_limit_s=LIMIT_S)

    def assert_stopped_in_time(self, source: str) -> None:
        started = time.monotonic()
        outcome = self.run_plugin(source, {"sleep": SLEEP_S})
        took = time.monotonic() - started
        self.assertIsNone(outcome.result, "the data part was waited for until it ended")
        self.assertIn(f"no answer within {LIMIT_S} s", outcome.error)
        self.assertLess(took, SLEEP_S - 2, "the executor waited for the data part")

    def test_half_a_message_and_then_silence(self) -> None:
        self.assert_stopped_in_time(HALF_A_MESSAGE)

    def test_questions_whose_answers_are_never_read(self) -> None:
        self.assert_stopped_in_time(NEVER_READS)


# Threads of one data part that connect at the same moment, each through the guard.
AT_ONCE = """
    import threading, urllib.request

    def fetch(request):
        bodies, errors = [], []

        def get():
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                with opener.open(request["url"], timeout=10) as answer:
                    bodies.append(answer.read().decode())
            except OSError as error:
                errors.append(repr(error))

        threads = [threading.Thread(target=get) for _ in range(request["threads"])]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return {"data": {"bodies": len(bodies), "errors": errors[:2]}}
"""
AT_ONCE_THREADS = 12


class SharedChannel(RunnerCase):
    """Threads of a data part share the one channel without mixing up their questions."""

    def test_threads_connecting_at_once_all_get_their_connection(self) -> None:
        url = f"http://127.0.0.1:{serve(self)}/"
        outcome = self.run_plugin(AT_ONCE, {"url": url, "threads": AT_ONCE_THREADS})
        self.assertEqual(outcome.result, {"data": {"bodies": AT_ONCE_THREADS, "errors": []}})

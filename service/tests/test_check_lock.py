"""`./check` runs take turns on one machine (tests/static/run_lock.py)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.static import run_lock

REPO = Path(__file__).resolve().parents[2]

HOLDER = textwrap.dedent(
    """
    import sys
    sys.path.insert(0, sys.argv[1])
    from tests.static import run_lock
    with run_lock.one_at_a_time(lambda _text: None):
        print("held", flush=True)
        sys.stdin.readline()  # held until the test lets go
    """
)


class CheckLockTest(unittest.TestCase):
    """A second run waits for the first and says so. A single run does not wait."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lock = Path(folder.name) / "check.lock"
        patcher = mock.patch.dict(os.environ, {"ALUDRA_CHECK_LOCK": str(self.lock)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def hold(self) -> subprocess.Popen[str]:
        holder = subprocess.Popen(
            [sys.executable, "-c", HOLDER, str(REPO)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env=os.environ.copy(),
        )
        self.addCleanup(holder.wait)
        self.addCleanup(self.let_go, holder)
        self.assertIsNotNone(holder.stdout)
        self.assertEqual(holder.stdout.readline().strip(), "held")  # type: ignore[union-attr]
        return holder

    @staticmethod
    def let_go(holder: subprocess.Popen[str]) -> None:
        if holder.stdin and not holder.stdin.closed:
            holder.stdin.close()

    def test_a_single_run_goes_ahead_at_once(self) -> None:
        said: list[str] = []
        started = time.monotonic()
        with run_lock.one_at_a_time(said.append):
            pass
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(said, [])

    def test_a_second_run_waits_for_the_first(self) -> None:
        holder = self.hold()
        said: list[str] = []
        done = threading.Event()

        def second_run() -> None:
            with run_lock.one_at_a_time(said.append):
                pass
            done.set()

        worker = threading.Thread(target=second_run, daemon=True)
        worker.start()
        deadline = time.monotonic() + 30
        while not said and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(said), 1)
        self.assertIn("waiting for another ./check", said[0])
        self.assertFalse(done.wait(0.3), "still waiting while the first run holds the lock")
        self.let_go(holder)
        self.assertTrue(done.wait(30), "goes ahead once the first run is over")
        worker.join(5)
        self.assertEqual(len(said), 2)

    def test_the_lock_is_free_again_after_a_run(self) -> None:
        with run_lock.one_at_a_time(lambda _text: None):
            pass
        started = time.monotonic()
        with run_lock.one_at_a_time(lambda _text: None):
            pass
        self.assertLess(time.monotonic() - started, 10)

    def test_check_waits_while_another_run_holds_the_lock(self) -> None:
        # A heavy part (unit) takes the lock. --only picks one small module, so the run is quick.
        holder = self.hold()
        check = subprocess.Popen(
            [str(REPO / "check"), "unit", "--only", "test_manifest_notice"],
            cwd=REPO,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        self.addCleanup(check.wait)
        self.addCleanup(check.kill)
        self.addCleanup(check.stdout.close)  # type: ignore[union-attr]
        lines: list[str] = []
        waiting = threading.Event()

        def read_output() -> None:
            for line in check.stdout or []:
                lines.append(line)
                if "waiting for another ./check" in line:
                    waiting.set()

        reader = threading.Thread(target=read_output, daemon=True)
        reader.start()
        self.assertTrue(waiting.wait(60), "says it waits: " + "".join(lines))
        self.assertIsNone(check.poll(), "still waiting while the lock is held")
        self.assertFalse([line for line in lines if line.startswith("== ")], "nothing ran yet")
        self.let_go(holder)
        self.assertEqual(check.wait(120), 0, "".join(lines))
        reader.join(5)
        self.assertTrue(
            [line for line in lines if line.startswith("== unit")], "ran after the wait"
        )


if __name__ == "__main__":
    unittest.main()

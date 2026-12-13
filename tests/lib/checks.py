"""Test case base class that counts single check points.

The suite was grown as lists of small yes/no checks. `check()` keeps that shape inside
unittest: every check is reported on its own (as a sub-test), a failing check does not
hide the ones after it, and the runner can say how many check points ran.
"""

from __future__ import annotations

import unittest


class Tally:
    """Number of passed check points of this process."""

    passed = 0


class CheckCase(unittest.TestCase):
    """A test case made of named check points."""

    def check(self, name: str, passed: object, detail: object = "") -> None:
        """Record one check point. `detail` is shown when it fails."""
        if passed:
            Tally.passed += 1
            return
        with self.subTest(check=name):
            self.fail(f"{name} -> {str(detail)[:600]}")

    def check_text(self, name: str, passed: object, detail: object = "", *, why: str) -> None:
        """Record a check point that reads a file as text instead of running it.

        Most checks run what they check. `why` says why this one cannot: a file nobody runs
        here (a workflow of GitHub), or a word that must not stand anywhere in a script.
        """
        CheckCase.check(self, f"{name} [text check: {why}]", passed, detail)

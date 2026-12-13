"""The `pattern` of a text setting cannot make the service hang (`plugins/patterns.py`).

The service checks every value against its pattern as root, in the thread of the request. A
pattern like `(a+)+$` used to be accepted as it is, and one value of 40 characters then held
the service for good.
"""

from __future__ import annotations

import json
import re
import time
import unittest
from typing import Any

from service.frame_service.plugins import patterns, values
from service.frame_service.plugins.manifest import ManifestError
from service.frame_service.plugins.patterns import PatternError, check
from service.tests.plugin_support import spec
from tests.lib.paths import REPO

# Each takes far longer than a second on a value of 40 characters or less.
CATASTROPHIC = ["(a+)+$", "(a|a)*b", "(a*)*b", "(?:a+)+b", "(.*a){12}", "a*a*a*a*a*b"]
OTHER_REFUSED = {
    "a|b": "the sign | is not allowed",
    "^a$": "the sign ^ is not allowed",
    "(a)\\1": "the escape \\1 is not allowed",
    "(?=a)a": "only groups",
    "(?P<name>a)": "only groups",
    "((a))": "a group inside a group",
    "a*?": "lazy and possessive",
    "a{2,}+": "lazy and possessive",
    "[a-": "a class [ is not closed",
    "(": "a group ( is not closed",
    "a)": "the sign ) is not allowed",
    "a{3,1}": "the wrong way round",
    "a{x}": "is malformed",
    "\\": "ends with a backslash",
    "a" * 201: "longer than 200",
}
# Accepted, and still quick on the worst value of 200 characters.
ACCEPTED = ["[a-z]*[a-z]*", ".{0,200}.{0,200}", "([ -~]{8,63})?", "(?:[0-9]{2}:)?[0-9]{2}"]
ACCEPTED += ["\\d{1,5}\\.\\d?", "[]a-]{0,3}", "[\\]\\\\]+", "[^<>]{1,30}"]
WORST_VALUES = ["a" * 200, "a" * 199 + "!", "!" + "a" * 199]
QUICK_S = 1.0


def shipped_patterns() -> list[str]:
    """Return the patterns of every bundled plugin, also those of the fields of lists."""
    found: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("pattern"), str):
                found.append(node["pattern"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for path in sorted((REPO / "plugins").glob("*/plugin.json")):
        walk(json.loads(path.read_text(encoding="utf-8")).get("settings"))
    return found


class Patterns(unittest.TestCase):
    """What a plugin may give as `pattern`."""

    def test_catastrophic_patterns_are_refused(self) -> None:
        for pattern in CATASTROPHIC:
            with self.subTest(pattern=pattern), self.assertRaises(PatternError):
                check(pattern)

    def test_other_forms_outside_the_allowed_part_are_refused(self) -> None:
        for pattern, reason in OTHER_REFUSED.items():
            with self.subTest(pattern=pattern):
                with self.assertRaises(PatternError) as raised:
                    check(pattern)
                self.assertIn(reason, str(raised.exception))

    def test_accepted_patterns_check_the_worst_value_quickly(self) -> None:
        for pattern in ACCEPTED:
            check(pattern)
            for value in WORST_VALUES:
                with self.subTest(pattern=pattern, value=value[:3]):
                    started = time.perf_counter()
                    re.fullmatch(pattern, value)
                    self.assertLess(time.perf_counter() - started, QUICK_S)

    def test_every_bundled_pattern_is_allowed(self) -> None:
        found = shipped_patterns()
        self.assertGreater(len(found), 10)
        for pattern in found:
            with self.subTest(pattern=pattern):
                check(pattern)

    def test_no_value_is_longer_than_the_longest_text(self) -> None:
        setting = spec("text", pattern=".*")
        self.assertEqual(values.checked(setting, "a" * patterns.TEXT_MAX), "a" * patterns.TEXT_MAX)
        with self.assertRaises(values.InvalidValueError):
            values.checked(setting, "a" * (patterns.TEXT_MAX + 1))


class InTheDescription(unittest.TestCase):
    """A description with such a pattern is not loaded. Good patterns still check values."""

    def test_description_with_a_catastrophic_pattern_is_refused(self) -> None:
        for pattern in CATASTROPHIC:
            with self.subTest(pattern=pattern), self.assertRaises(ManifestError) as raised:
                spec("text", pattern=pattern)
            message = str(raised.exception)
            self.assertIn("pattern is not a regular expression a plugin may use", message)

    def test_pattern_that_is_no_text_is_refused(self) -> None:
        with self.assertRaises(ManifestError):
            spec("text", pattern=5)

    def test_allowed_pattern_still_checks_values(self) -> None:
        setting = spec("text", pattern="([ -~]{8,63})?")
        self.assertEqual(values.checked(setting, "long enough"), "long enough")
        self.assertEqual(values.checked(setting, ""), "")
        with self.assertRaises(values.InvalidValueError):
            values.checked(setting, "short")

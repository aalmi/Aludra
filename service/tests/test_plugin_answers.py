"""Whatever stands in the answer file of a run, the service gets an outcome, never an error.

The data part can write the answer itself: the file is open in its process. An answer the
executor did not expect once ended the thread of the plugin: nested too
deeply for Python, `denied` no list, or a number no surface can read.
"""

from __future__ import annotations

import io
import json
import unittest
from typing import Any

from service.frame_service.plugins import broker, results
from service.frame_service.plugins import executor as executor_module
from service.frame_service.plugins.executor import ERROR_MAX, Outcome
from service.tests.runner_support import RunnerCase

# Writes the given text as the whole answer and ends before the runner writes its own.
OWN_ANSWER = """
    import os

    def fetch(request):
        for descriptor in range(3, 30):
            try:
                os.ftruncate(descriptor, 0)
                os.lseek(descriptor, 0, os.SEEK_SET)
                os.write(descriptor, request["answer"].encode())
            except OSError:
                pass  # not open, or not a file
        os._exit(0)
"""
DEEP = 50_000


def outcome_of(raw: bytes) -> Outcome:
    """Return what the executor makes of an answer file with this content."""
    return executor_module._outcome(0, raw, io.BytesIO(b"last line of the errors\n"))


def nested(levels: int, kind: str = "list") -> str:
    """Return JSON nested `levels` deep inside `data` (which is two levels itself)."""
    opened, closed = ("[", "]") if kind == "list" else ('{"a":', "}")
    return '{"ok": true, "result": {"data": ' + opened * levels + "1" + closed * levels + "}}"


class AnswerTest(unittest.TestCase):
    """The answer of a run, read by the executor."""

    def test_nesting_deeper_than_python_reads_is_a_failed_run(self) -> None:
        for kind in ("list", "object"):
            outcome = outcome_of(nested(DEEP, kind).encode())
            self.assertEqual((outcome.result, outcome.error[:17]), (None, "ended with status"))

    def test_nesting_python_reads_but_cannot_copy_is_a_failed_run(self) -> None:
        limit = results.MAX_DEPTH
        fitting = outcome_of(nested(limit - 2).encode())
        self.assertIsNotNone(fitting.result, "as deep as allowed")
        for levels in (limit - 1, 200, 900):
            outcome = outcome_of(nested(levels).encode())
            self.assertEqual(outcome.error, f"the answer is nested deeper than {limit} levels")
        wide = {"ok": True, "result": {"data": {"rows": [[index] for index in range(5000)]}}}
        self.assertIsNotNone(outcome_of(json.dumps(wide).encode()).result, "wide is not deep")

    def test_denied_that_is_no_list_is_ignored(self) -> None:
        for denied in (5, True, "example.org", {"a": 1}, None, 1.5):
            answer = {"ok": True, "result": {"data": {}}, "denied": denied}
            outcome = outcome_of(json.dumps(answer).encode())
            self.assertEqual((outcome.result, outcome.denied), ({"data": {}}, []), denied)
        mixed: list[Any] = ["a.example", 7, None, {"x": 1}, "b" * 500]
        outcome = outcome_of(json.dumps({"ok": False, "denied": mixed * 50}).encode())
        self.assertEqual(len(outcome.denied), broker.DENIED_MAX)
        self.assertTrue(all(len(host) <= 100 for host in outcome.denied))

    def test_numbers_no_surface_can_read_are_a_failed_run(self) -> None:
        for number in ("NaN", "Infinity", "-Infinity", "1e999", "-1e999"):
            raw = '{"ok": true, "result": {"data": {"value": %s}}}' % number  # noqa: UP031
            outcome = outcome_of(raw.encode())
            self.assertIsNone(outcome.result, number)
            self.assertIn("which JSON does not know", outcome.error, number)
        fine = outcome_of(b'{"ok": true, "result": {"data": {"value": [1.5, -2e10, 1e-400]}}}')
        self.assertEqual(fine.result, {"data": {"value": [1.5, -2e10, 0.0]}})

    def test_any_other_content_is_a_failed_run(self) -> None:
        hostile: tuple[bytes, ...] = (
            b"",
            b"\xff\xfe",
            b"[",
            b"7",
            b'"text"',
            b"null",
            b"[1]",
            b'{"ok": true}',
        )
        hostile += (b'{"ok": true, "result": 5}', b'{"usage": [1], "error": {"a": 1}}', b"{" * 500)
        hostile += (b'{"ok": true, "result": {"data": 1e', b'{"error": "' + b"x" * 5000 + b'"}')
        for raw in hostile:
            outcome = outcome_of(raw)
            self.assertIsNone(outcome.result, raw[:40])
            self.assertTrue(0 < len(outcome.error) <= ERROR_MAX, raw[:40])


class OwnAnswerTest(RunnerCase):
    """A data part that writes the answer file itself."""

    def test_the_run_ends_with_an_outcome(self) -> None:
        forged = self.run_plugin(OWN_ANSWER, {"answer": '{"ok": true, "result": {"data": {}}}'})
        self.assertEqual(forged.result, {"data": {}}, "the data part can write its own answer")
        for answer in (nested(20_000), '{"ok": true, "denied": 5}', nested(1).replace("1", "NaN")):
            outcome = self.failure(OWN_ANSWER, {"answer": answer})
            self.assertFalse(outcome.not_loadable, answer[:40])


if __name__ == "__main__":
    unittest.main()

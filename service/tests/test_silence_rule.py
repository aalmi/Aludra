"""No error is swallowed (CONTRIBUTING.md).

The service and the data parts either handle an error, write it to the journal or pass it
on. Where silence is right (the peer of a connection is gone) the code says why.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from tests.lib.paths import REPO

FOLDERS = ("service/frame_service", "plugins")
MOST_PLACES = 4


def _is_suppress(node: ast.With) -> bool:
    calls = [item.context_expr for item in node.items if isinstance(item.context_expr, ast.Call)]
    return any(ast.unparse(call.func) == "contextlib.suppress" for call in calls)


def silent_places(source: str) -> list[tuple[int, bool]]:
    """Return (line number, whether a reason is given) of every place that ignores an exception.

    That is an `except` block holding nothing but `pass`, or `with contextlib.suppress`.
    The reason is a comment on that line or on the line before it.
    """
    lines = source.splitlines()
    places = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ExceptHandler) and all(isinstance(x, ast.Pass) for x in node.body):
            number = node.body[0].lineno
        elif isinstance(node, ast.With) and _is_suppress(node):
            number = node.lineno
        else:
            continue
        explained = "#" in lines[number - 1] or lines[number - 2].lstrip().startswith("#")
        places.append((number, explained))
    return sorted(places)


def code_files() -> list[Path]:
    """Return the Python files of the service and of the plugins, without their tests."""
    found = [path for folder in FOLDERS for path in sorted((REPO / folder).rglob("*.py"))]
    return [path for path in found if "tests" not in path.relative_to(REPO).parts]


class FinderTest(unittest.TestCase):
    """The search finds both ways of ignoring an exception and reads the reason."""

    def test_both_shapes_with_and_without_a_reason(self) -> None:
        source = (
            "import contextlib\n"
            "try:\n    x = 1\nexcept OSError:\n    pass\n"
            "try:\n    x = 1\nexcept OSError:\n    pass  # gone already\n"
            "# the peer is gone\nwith contextlib.suppress(OSError):\n    x = 1\n"
            "with contextlib.suppress(OSError):\n    x = 1\n"
            "try:\n    x = 1\nexcept OSError:\n    x = 2\n"
        )
        self.assertEqual(silent_places(source), [(5, False), (9, True), (11, True), (13, False)])


class SilenceRuleTest(unittest.TestCase):
    """Every place that ignores an exception says why, and there are few of them."""

    def test_reason_given(self) -> None:
        self.assertGreater(len(code_files()), 60)
        found = {
            str(path.relative_to(REPO)): silent_places(path.read_text(encoding="utf-8"))
            for path in code_files()
        }
        unexplained = [
            f"{name}:{number}"
            for name, places in found.items()
            for number, explained in places
            if not explained
        ]
        self.assertEqual(unexplained, [])
        # The number may shrink. A new place needs a reason that holds up in review.
        self.assertLessEqual(sum(len(places) for places in found.values()), MOST_PLACES, found)

"""Rules for QML files that no tool of Qt checks.

Usage: python3 -m tests.static.qml_rules [directory]         (from the project directory)

Without a directory all QML files of the display and of the plugins are checked.

Called by display/tools/check.sh before qmlformat and by the display part of ./check-plugin.

1. No optional access with brackets or parentheses. `qmlformat` of Qt 6.8 drops the `?.` in front
   of `[` and `(` without a word: `table?.[key]` becomes `table[key]` and `call?.(x)` becomes
   `call(x)`, which fail at run time as soon as the left side is null. The file is then
   "formatted" and wrong.
2. No test function whose name ends in `_data` without its test. Qt Quick Test takes
   `test_x_data` as the rows of `test_x` and never runs it as a test of its own, so a test named
   `test_model_maps_the_data` passes without ever having run. `test_x_data` is only allowed
   where `test_x` exists in the same file.
3. No `Date.now()` and no `new Date()` without a moment in the frame (`display/qml`). The time of
   day comes from `Device.now()`, which the checks can stop, a duration from `Device.elapsedMs()`,
   a clock that does not jump when the clock of the device is set (by hand, or by the network
   after a start without it). A duration taken from the time of day came out negative or an hour
   long, and movements stood still for that hour.
"""

from __future__ import annotations

import re
import sys

from tests.static.files import REPO

ROOTS = ("display", "plugins")
GENERATED = {"build", "dist"}
OPTIONAL_INDEX = re.compile(r"\?\.\s*[\[(]")
FUNCTION = re.compile(r"^[ \t]*function[ \t]+(test_\w+)[ \t]*\(", re.MULTILINE)
DATA_ADVICE = (
    "a test function named like the rows of a test (`_data`) without that test. Qt Quick Test "
    "never runs it. Rename it so that its name does not end in `_data`"
)
FRAME = "display/qml/"
WALL_CLOCK = re.compile(r"\bDate\.now\s*\(|\bnew\s+Date\s*\(\s*\)")
# The one place that reads the time of day.
WALL_CLOCK_READER = "display/qml/Frame/Device.qml"
CLOCK_ADVICE = (
    "the time of day read directly. Use `Device.now()` for the time of day and "
    "`Device.elapsedMs()` for a duration"
)
ADVICE = (
    "optional access with `?.[` or `?.(`: qmlformat 6.8 silently removes the `?.`, so "
    "write the check out (`a ? a[b] : undefined`, `(a ?? {})[b]`)"
)


def findings_in(text: str) -> list[int]:
    """Return the numbers of the lines that use optional access with brackets or parentheses."""
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if OPTIONAL_INDEX.search(line.split("//", maxsplit=1)[0])
    ]


def wall_clock_reads_in(text: str) -> list[int]:
    """Return the numbers of the lines that read the time of day with `Date.now()`/`new Date()`."""
    return [
        number
        for number, line in enumerate(text.splitlines(), start=1)
        if WALL_CLOCK.search(line.split("//", maxsplit=1)[0])
    ]


def unrun_tests_in(text: str) -> list[int]:
    """Return the numbers of the lines that define `test_x_data` where no `test_x` exists."""
    found = {match.group(1): match.start() for match in FUNCTION.finditer(text)}
    return [
        text.count("\n", 0, start) + 1
        for name, start in found.items()
        if name.endswith("_data") and name.removesuffix("_data") not in found
    ]


def check_qml(files: list[str]) -> list[str]:
    """Return one message per offending line of the QML files among `files`."""
    messages = []
    for path in files:
        if not path.endswith(".qml"):
            continue
        text = (REPO / path).read_text(encoding="utf-8", errors="replace")
        messages += [f"{path}:{number}: {ADVICE}" for number in findings_in(text)]
        messages += [f"{path}:{number}: {DATA_ADVICE}" for number in unrun_tests_in(text)]
        if path.startswith(FRAME) and path != WALL_CLOCK_READER:
            messages += [f"{path}:{number}: {CLOCK_ADVICE}" for number in wall_clock_reads_in(text)]
    return messages


def qml_files() -> list[str]:
    """Return the QML files of the display and of the plugins.

    Found by walking the directories: the tools container has no git to ask.
    """
    found = (path.relative_to(REPO) for root in ROOTS for path in (REPO / root).rglob("*.qml"))
    return sorted(str(path) for path in found if not GENERATED & set(path.parts))


def main() -> int:
    """Check the QML files (below the directory given, else all). Return 1 if one is wrong."""
    below = sys.argv[1].rstrip("/") + "/" if len(sys.argv) > 1 else ""
    messages = check_qml([path for path in qml_files() if path.startswith(below)])
    print("\n".join(messages), end="\n" if messages else "")
    return 1 if messages else 0


if __name__ == "__main__":
    sys.exit(main())

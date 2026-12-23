"""Reads the text of a calendar file (iCalendar, RFC 5545) into its components.

Only the form is read here: lines are joined where they were folded, a line is taken apart into
name, parameters and value, and `BEGIN`/`END` become a tree. What the values mean is the matter
of the other modules. A broken line is left out, a broken file raises `NotACalendarError`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import NamedTuple

from .effort import Effort, TooMuchError

FOLD = re.compile(rb"\r?\n[ \t]")
# Not `splitlines`: it also cuts at signs that may stand inside a text (U+2028).
LINE_END = re.compile(r"\r?\n|\r")
BOM = b"\xef\xbb\xbf"
NAME = re.compile(r"[A-Za-z0-9-]+")
# A parameter: `;NAME=value`, the value in quotes where it holds `:`, `;` or `,`.
PARAMETER = re.compile(r';([A-Za-z0-9-]+)=("[^"]*"|[^;:"]*)')
ESCAPES = re.compile(r"\\([\\;,nN])")
MAX_DEPTH = 8
ROOT = "VCALENDAR"
# Only these lines and parameters are kept: notes, guests and pictures are most of a file.
KEPT = {
    "NAME", "X-WR-CALNAME", "UID", "SUMMARY", "LOCATION", "STATUS", "SEQUENCE", "DTSTART", "DTEND",
    "DURATION", "RRULE", "RDATE", "EXDATE", "EXRULE", "RECURRENCE-ID", "TZID", "TZOFFSETFROM",
    "TZOFFSETTO",
}  # fmt: skip
KEPT_PARAMETERS = {"TZID", "RANGE"}
# Lines and parts of one file. The largest real calendars have half of it.
KEPT_MAX = 300_000


class NotACalendarError(ValueError):
    """The text is no calendar file."""


class CutOffError(ValueError):
    """The file ends in the middle. The next time it may be whole."""


class Property(NamedTuple):
    """One line: `DTSTART;TZID=Europe/Berlin:20261224T180000`."""

    name: str
    parameters: dict[str, str]
    value: str

    def text(self) -> str:
        """Return the value of a text property without its escapes."""
        return ESCAPES.sub(lambda match: "\n" if match[1] in "nN" else match[1], self.value)


class Component:
    """A part between `BEGIN` and `END` with its lines and the parts inside it."""

    __slots__ = ("components", "name", "properties")

    def __init__(self, name: str) -> None:
        """Start an empty part."""
        self.name = name
        self.properties: list[Property] = []
        self.components: list[Component] = []

    def first(self, name: str) -> Property | None:
        """Return the first line of this name."""
        return next((line for line in self.properties if line.name == name), None)

    def every(self, name: str) -> list[Property]:
        """Return all lines of this name."""
        return [line for line in self.properties if line.name == name]

    def parts(self, name: str) -> list[Component]:
        """Return all parts of this name directly inside."""
        return [part for part in self.components if part.name == name]


def _property(line: str) -> Property | None:
    named = NAME.match(line)
    if named is None:
        return None
    position, parameters = named.end(), {}
    while match := PARAMETER.match(line, position):
        if match[1].upper() in KEPT_PARAMETERS:
            parameters[match[1].upper()] = match[2].strip('"')
        position = match.end()
    if line[position : position + 1] != ":":
        return None
    return Property(named[0].upper(), parameters, line[position + 1 :])


def _each(text: str) -> Iterator[str]:
    """Yield the lines one by one: a list of all of them would need much memory."""
    begin = 0
    for end in LINE_END.finditer(text):
        yield text[begin : end.start()]
        begin = end.end()
    yield text[begin:]


class _Tree:
    """Puts the lines of a file together to its parts."""

    def __init__(self) -> None:
        self.root: Component | None = None
        self.open: list[Component] = []
        self.kept = 0

    def add(self, line: Property) -> None:
        if line.name == "BEGIN":
            self._begin(line.value.strip().upper())
        elif line.name == "END":
            self._end(line.value.strip().upper())
        elif self.open and line.name in KEPT:
            self._count()
            self.open[-1].properties.append(line)

    def _count(self) -> None:
        self.kept += 1
        if self.kept > KEPT_MAX:
            raise TooMuchError("the calendar holds too much")

    def _begin(self, kind: str) -> None:
        self._count()
        if len(self.open) >= MAX_DEPTH or (self.root is None and kind != ROOT):
            raise NotACalendarError("unexpected part")
        # Some files hold several calendars one after the other: they count as one.
        another = self.root is not None and not self.open and kind == ROOT
        part = self.root if another and self.root else Component(kind)
        self.open.append(part)
        self.root = self.root or part

    def _end(self, kind: str) -> None:
        if self.open and self.open[-1].name != kind and self.open[-1].name.startswith(kind):
            raise CutOffError("the file ends inside its last line")
        if self.root is not None and not self.open:
            return  # something after the end of the calendar
        if not self.open or self.open[-1].name != kind:
            raise NotACalendarError("a part ends that did not begin")
        done = self.open.pop()
        if self.open:
            self.open[-1].components.append(done)


def parse(document: bytes, effort: Effort | None = None) -> Component:
    """Return the calendar of a file.

    The lines are joined before they are decoded: a fold may stand inside a letter. Raises
    NotACalendarError, CutOffError where the end is missing, and TooMuchError.
    """
    effort = effort or Effort()
    joined = FOLD.sub(b"", document.removeprefix(BOM))
    tree = _Tree()
    for line in _each(joined.decode("utf-8", errors="replace")):
        effort.check()
        found = _property(line)
        if found is not None:
            tree.add(found)
    if tree.root is None:
        raise NotACalendarError("no calendar")
    if tree.open:
        raise CutOffError("the end of the file is missing")
    return tree.root

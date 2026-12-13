r"""The regular expressions a plugin may give as `pattern` of a text setting.

The service checks every value the user sends against the pattern of its setting, as root and
in the thread of the request. Python's `re` backtracks: a pattern like `(a+)+$` takes longer
than the universe on 40 characters, and the watchdog would restart the service over and over.
So a pattern is a small part of the language only, whose work stays bounded:

- characters, `.`, classes `[...]`, the escapes `\d \D \w \W \s \S` and escaped signs.
- each of them repeated with `?`, `*`, `+`, `{n}`, `{n,}` or `{n,m}` (greedy only).
- groups `(...)` or `(?:...)` that hold none and are repeated at most with `?`.
- no `|`, no anchors (the whole value is matched anyway), no back references or look-arounds.

The ways a value can be split among the repetitions are counted (a repetition of up to 200
characters, the longest text, has up to 201). Their product may be at most `WORK_MAX`, which
keeps every check below a few milliseconds.
"""

from __future__ import annotations

import re

TEXT_MAX = 200  # the longest text a setting holds, so the longest a pattern is matched against
WORK_MAX = 50_000
LENGTH_MAX = 200
CLASS_ESCAPES = frozenset("dDwWsS")
SPECIAL = frozenset("\\.[](){}*+?|^$")
REPEAT = re.compile(r"\{([0-9]{1,3})(,([0-9]{0,3}))?\}")


class PatternError(ValueError):
    """A pattern is outside the part of the language a plugin may use. The text says why."""


def _escape(pattern: str, at: int) -> int:
    """Return the position after an escape starting at `at` (the backslash)."""
    if at + 1 >= len(pattern):
        raise PatternError("ends with a backslash")
    sign = pattern[at + 1]
    if sign.isalnum() and sign not in CLASS_ESCAPES:
        raise PatternError(f"the escape \\{sign} is not allowed")
    return at + 2


def _character_class(pattern: str, at: int) -> int:
    """Return the position after a class `[...]` starting at `at`."""
    position = at + 1
    if pattern.startswith("^", position):
        position += 1
    if pattern.startswith("]", position):
        position += 1  # a `]` first is a character of the class
    while position < len(pattern) and pattern[position] != "]":
        position = _escape(pattern, position) if pattern[position] == "\\" else position + 1
    if position >= len(pattern):
        raise PatternError("a class [ is not closed")
    return position + 1


def _repetition(pattern: str, at: int) -> tuple[int, int, int]:
    """Return (fewest, most, position after) of the repetition at `at`, or (1, 1, at) if none."""
    sign = pattern[at] if at < len(pattern) else ""
    simple = {"?": (0, 1), "*": (0, TEXT_MAX), "+": (1, TEXT_MAX)}
    if sign in simple:
        fewest, most = simple[sign]
        after = at + 1
    elif sign == "{":
        found = REPEAT.match(pattern, at)
        if found is None:
            raise PatternError("a repetition {…} is malformed")
        fewest = int(found[1])
        most = fewest if found[2] is None else int(found[3] or TEXT_MAX)
        if most < fewest:
            raise PatternError("a repetition {…} has its numbers the wrong way round")
        after = found.end()
    else:
        return 1, 1, at
    if after < len(pattern) and pattern[after] in "?+":
        raise PatternError("lazy and possessive repetitions are not allowed")
    return fewest, min(most, TEXT_MAX), after


def _atom(pattern: str, at: int, in_group: bool) -> tuple[int, int]:
    """Return (work of the atom, position after it) for the atom starting at `at`."""
    sign = pattern[at]
    if sign == "(":
        if in_group:
            raise PatternError("a group inside a group is not allowed")
        start = at + 3 if pattern.startswith("(?:", at) else at + 1
        if pattern.startswith("?", start):
            raise PatternError("only groups (...) and (?:...) are allowed")
        work, after = _sequence(pattern, start, in_group=True)
        if not pattern.startswith(")", after):
            raise PatternError("a group ( is not closed")
        return work, after + 1
    if sign == "[":
        return 1, _character_class(pattern, at)
    if sign == "\\":
        return 1, _escape(pattern, at)
    if sign in SPECIAL and sign != ".":
        raise PatternError(f"the sign {sign} is not allowed here")
    return 1, at + 1


def _sequence(pattern: str, at: int, in_group: bool) -> tuple[int, int]:
    """Return (work, position after) of the atoms from `at` to the end or to a `)`."""
    work, position = 1, at
    while position < len(pattern) and not (in_group and pattern[position] == ")"):
        grouped = pattern[position] == "("
        inner, position = _atom(pattern, position, in_group)
        fewest, most, position = _repetition(pattern, position)
        if grouped and (fewest, most) not in ((1, 1), (0, 1)):
            raise PatternError("a group may only be repeated with ?")
        work *= inner * (most - fewest + 1) + (1 if grouped and fewest == 0 else 0)
        if work > WORK_MAX:
            raise PatternError("the pattern can take too long to check")
    return work, position


def check(pattern: str) -> None:
    """Raise PatternError if a plugin may not use this pattern."""
    if len(pattern) > LENGTH_MAX:
        raise PatternError(f"longer than {LENGTH_MAX} characters")
    _sequence(pattern, 0, in_group=False)
    try:
        re.compile(pattern)
    except re.error as error:
        raise PatternError("not a regular expression") from error

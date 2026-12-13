"""Checking what a data part returned, before any of it is used."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

from . import values
from .kept import LIMIT_BYTES as KEEP_LIMIT_BYTES
from .manifest import Manifest
from .setting_specs import SettingSpec

DATA_LIMIT_BYTES = 256_000
MESSAGE_MAX = 300
MIN_NEXT_S = 60
# The longest pause a data part can ask for. No plugin needs more. Without a limit a number
# beyond what a float or the clock of a thread holds would end the worker of the plugin.
MAX_NEXT_S = 366 * 86400
MAX_RESULTS = 50
TEXT_MAX = 200
MAX_SUGGESTIONS = 200
LINE_MAX = 60
# Links to what the data shows, for a surface that can open them (the phone page): as many as a
# list of news on a phone holds, each with what a row of it needs.
MAX_LINKS = 50
LINK_TITLE_MAX = 200
LINK_SOURCE_MAX = 80
LINK_ADDRESS_MAX = 500
LANGUAGE_CODE = re.compile(r"[a-z]{2}")
# A blank or control character in an address, which a browser would quietly drop.
ADDRESS_GAP = re.compile(r"[\s\x00-\x1f\x7f]")
PHOTO_ID = re.compile(r"[0-9a-f]{24}")
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")
# Levels of objects and lists in an answer. The bundled plugins use five. Python fails with a
# RecursionError far below what its parser reads (copying takes several calls per level).
MAX_DEPTH = 32


class ResultError(ValueError):
    """The result of a data part has the wrong shape. The message says how."""


@dataclass(frozen=True)
class FetchResult:
    """A checked result of `fetch`: data, or the sentence telling what is missing."""

    data: dict[str, Any] | None
    setup: str | None
    next_s: float | None
    incomplete: bool
    keeps: bool = False  # the result says what to keep across restarts (`keep`)
    keep: dict[str, Any] | None = None
    # Photos the data part suggests to the slideshow, each `{"photo": id, "line": text}`.
    suggest: tuple[dict[str, str], ...] = ()
    # Links to what the data shows, each `{"title", "source", "url", "language", "time",
    # "until"}`. None: the data part offers none.
    links: tuple[dict[str, Any], ...] | None = None


def _no_number(name: str) -> float:
    raise ResultError(f"the answer holds {name}, which JSON does not know")


def _finite(text: str) -> float:
    number = float(text)
    return number if math.isfinite(number) else _no_number(text[:20])


def _deeper_than(value: Any, levels: int) -> bool:
    """Tell whether objects and lists are nested deeper than `levels` (without recursion)."""
    level = [value]
    for _ in range(levels + 1):
        level = [
            child
            for item in level
            if isinstance(item, (dict, list))
            for child in (item.values() if isinstance(item, dict) else item)
        ]
        if not level:
            return False
    return True


def parsed_answer(raw: bytes) -> dict[str, Any] | None:
    """Return the answer of a run as an object. None if it is no JSON object.

    Raises ResultError for an answer the service could not pass on: nested so deeply that
    copying it would fail, or holding NaN or Infinity, which Python reads and writes but no
    surface can parse. The data part may have written anything: the answer file is open to it.
    """
    try:
        answer = json.loads(raw, parse_constant=_no_number, parse_float=_finite)
    except ResultError:
        raise
    except (ValueError, RecursionError):  # RecursionError: nested deeper than Python goes
        return None
    if not isinstance(answer, dict):
        return None
    if _deeper_than(answer, MAX_DEPTH):
        raise ResultError(f"the answer is nested deeper than {MAX_DEPTH} levels")
    try:
        json.dumps(answer, ensure_ascii=False).encode()
    except UnicodeEncodeError:  # half a surrogate pair (`"\ud800"`), which JSON can spell
        raise ResultError("the answer holds text that is no Unicode") from None
    return answer


def _setup(result: dict[str, Any]) -> str | None:
    setup = result.get("setup")
    if setup is None:
        return None
    if not isinstance(setup, str) or not setup.strip():
        raise ResultError("setup must be a sentence")
    return " ".join(setup.split())[:MESSAGE_MAX]


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False).encode())


def _keep(result: dict[str, Any]) -> dict[str, Any] | None:
    """Return what the data part wants kept across restarts. None to keep nothing."""
    keep = result.get("keep")
    if keep is None:
        return None
    if not isinstance(keep, dict):
        raise ResultError("keep must be an object")
    if _size(keep) > KEEP_LIMIT_BYTES:
        raise ResultError("keep is larger than 64 kB")
    return keep


def _suggestion(entry: Any) -> dict[str, str]:
    photo, line = (entry.get("photo"), entry.get("line")) if isinstance(entry, dict) else (0, 0)
    if not isinstance(photo, str) or not PHOTO_ID.fullmatch(photo):
        raise ResultError("suggest: photo must be the id of a photo")
    if not isinstance(line, str) or CONTROL_CHARACTERS.search(line):
        raise ResultError("suggest: line must be a text without control characters")
    tidy = " ".join(line.split())
    if not 0 < len(tidy) <= LINE_MAX:
        raise ResultError(f"suggest: line must have 1 to {LINE_MAX} characters")
    return {"photo": photo, "line": tidy}


def _suggestions(result: dict[str, Any]) -> tuple[dict[str, str], ...]:
    """Return the photos the data part suggests to the slideshow, checked."""
    suggest = result.get("suggest")
    if suggest is None:
        return ()
    if not isinstance(suggest, list) or len(suggest) > MAX_SUGGESTIONS:
        raise ResultError(f"suggest must be a list of at most {MAX_SUGGESTIONS} entries")
    return tuple(_suggestion(entry) for entry in suggest)


def _link_text(value: Any, name: str, length: int) -> str:
    """Return a text of a link in one line, without control characters, cut to `length`."""
    if not isinstance(value, str):
        raise ResultError(f"links: {name} must be a text")
    tidy = " ".join(CONTROL_CHARACTERS.sub(" ", value).split())[:length].rstrip()
    if not tidy:
        raise ResultError(f"links: {name} must not be empty")
    return tidy


def _link_moment(entry: dict[str, Any], name: str) -> int | None:
    value = entry.get(name)
    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
        raise ResultError(f"links: {name} must be Unix seconds or null")
    return value


def _link(entry: Any) -> dict[str, Any]:
    if not isinstance(entry, dict):
        raise ResultError("links: every entry must be an object")
    url, language = entry.get("url"), entry.get("language")
    # Only https: the page opens the address as it stands, and nobody on the way may read or
    # change it.
    address = url if isinstance(url, str) and not ADDRESS_GAP.search(url) else ""
    if not (address.startswith("https://") and len(address) <= LINK_ADDRESS_MAX):
        raise ResultError(f"links: url must be https, at most {LINK_ADDRESS_MAX} characters")
    if language is not None and not (
        isinstance(language, str) and LANGUAGE_CODE.fullmatch(language)
    ):
        raise ResultError("links: language must be a code of two letters or null")
    return {
        "title": _link_text(entry.get("title"), "title", LINK_TITLE_MAX),
        "source": _link_text(entry.get("source"), "source", LINK_SOURCE_MAX),
        "url": url,
        "language": language,
        "time": _link_moment(entry, "time"),
        "until": _link_moment(entry, "until"),
    }


def _links(result: dict[str, Any]) -> tuple[dict[str, Any], ...] | None:
    """Return the links to what the data shows, checked. None if the data part offers none."""
    links = result.get("links")
    if links is None:
        return None
    if not isinstance(links, list) or len(links) > MAX_LINKS:
        raise ResultError(f"links must be a list of at most {MAX_LINKS} entries")
    return tuple(_link(entry) for entry in links)


def check_fetch(result: dict[str, Any]) -> FetchResult:
    """Return the result of `fetch` in checked form. Raises ResultError."""
    try:
        return _checked_fetch(result)
    except (ArithmeticError, UnicodeError, RecursionError) as error:
        # A number or text no check foresaw (results that did not come through
        # `parsed_answer`): refused like any other fault, not an error of the service.
        raise ResultError(f"the answer cannot be checked ({type(error).__name__})") from error


def _checked_fetch(result: dict[str, Any]) -> FetchResult:
    setup = _setup(result)
    keeps, keep = "keep" in result, _keep(result)
    if setup is not None:
        return FetchResult(None, setup, None, False, keeps, keep)
    data = result.get("data")
    if not isinstance(data, dict):
        raise ResultError("neither data nor setup")
    if _size(data) > DATA_LIMIT_BYTES:
        raise ResultError("data is larger than 256 kB")
    next_s = result.get("next_s")
    if next_s is not None:
        if isinstance(next_s, bool) or not isinstance(next_s, (int, float)):
            raise ResultError("next_s must be a number")
        if not MIN_NEXT_S <= next_s <= MAX_NEXT_S:  # also what no float holds, and NaN
            next_s = MAX_NEXT_S if next_s > MAX_NEXT_S else MIN_NEXT_S
        next_s = float(next_s)
    incomplete = result.get("incomplete") is True
    suggest, links = _suggestions(result), _links(result)
    return FetchResult(data, None, next_s, incomplete, keeps, keep, suggest, links)


def _hit(entry: Any) -> dict[str, str]:
    if not isinstance(entry, dict) or isinstance(entry.get("value"), (dict, list, type(None))):
        raise ResultError("a search result needs a value")
    label, note = entry.get("label", ""), entry.get("note")
    hit = {"value": str(entry["value"])[:TEXT_MAX], "label": str(label)[:TEXT_MAX]}
    if note is not None and not isinstance(note, str):
        raise ResultError("the note of a search result must be text")
    if note and note.strip():  # a second line below the label, in one line itself
        hit["note"] = " ".join(note.split())[:TEXT_MAX].rstrip()
    return hit


def check_search(result: dict[str, Any]) -> tuple[list[dict[str, str]], str | None]:
    """Return (results, setup sentence or None) of `search`. Raises ResultError."""
    setup = _setup(result)
    if setup is not None:
        return [], setup
    results = result.get("results")
    if not isinstance(results, list):
        raise ResultError("neither results nor setup")
    return [_hit(entry) for entry in results[:MAX_RESULTS]], None


def check_entry(
    result: dict[str, Any], manifest: Manifest, spec: SettingSpec, given: dict[str, Any]
) -> tuple[dict[str, Any] | None, str | None]:
    """Return (entry, None) of `check`, or (None, key in `messages` why it is refused).

    The plugin may complete an entry (a name it found), but never change an address: the user
    checked what was sent, and the hosts the data part may reach come from it. Raises
    ResultError.
    """
    refused = result.get("refused")
    if refused is not None:
        if not isinstance(refused, str) or refused not in manifest.messages:
            raise ResultError("refused must be a key of messages")
        return None, refused
    try:
        entry = values.checked_entry(spec, result.get("entry"))
    except values.InvalidValueError as error:
        raise ResultError("the checked entry does not fit the setting") from error
    if any(entry[field.key] != given[field.key] for field in spec.fields if field.type == "url"):
        raise ResultError("the check changed an address")
    return entry, None

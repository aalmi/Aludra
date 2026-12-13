"""Turns the answers of the Abfall-Navi (kinds of waste, collection dates) into `collections`."""

from __future__ import annotations

import datetime
import re
from typing import Any

MAX_COLLECTIONS = 60
MAX_NAME_LENGTH = 60
DEFAULT_COLOR = "#8E8E93"
# Some calendars append the rhythm of the collection to the name ("Restmüll 2 wö.").
RHYTHM = re.compile(r"\s*\d+\s*wö\.?$")
HEX_COLOR = re.compile(r"[0-9A-Fa-f]{6}")
ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
WHOLE_NUMBER = re.compile(r"[0-9]{1,12}")


def read_kinds(answer: Any) -> dict[int, dict[str, Any]]:
    """Return name and colour of every kind of waste by its id. Odd entries are left out.

    Raises:
        ValueError: The answer is not a list.
    """
    if not isinstance(answer, list):
        raise ValueError(f"kinds: expected a list, got {type(answer).__name__}")
    kinds = {}
    for entry in answer:
        kind_id = _whole_number(entry.get("id")) if isinstance(entry, dict) else None
        if kind_id is not None:
            kinds[kind_id] = {
                "name": _name(entry.get("name")),
                "color": _color(entry.get("farbeRgb")),
            }
    return kinds


def read_collections(
    answer: Any, kinds: dict[int, dict[str, Any]], today: datetime.date
) -> list[dict[str, Any]]:
    """Return the collection days from today on, each with its kinds of waste.

    Raises:
        ValueError: The answer is not a list or holds no usable date at all.
    """
    if not isinstance(answer, list):
        raise ValueError(f"dates: expected a list, got {type(answer).__name__}")
    dates = sorted(date for date in map(_date, answer) if date is not None)
    if not dates:
        raise ValueError("no collection dates")
    first_day = today.isoformat()
    days: dict[str, list[dict[str, Any]]] = {}
    for day, kind_id in dates:
        if day >= first_day:
            kind = kinds.get(kind_id) or {"name": None, "color": DEFAULT_COLOR}
            if kind not in days.setdefault(day, []):
                days[day].append(kind)
    return [{"date": day, "kinds": days[day]} for day in sorted(days)[:MAX_COLLECTIONS]]


def _date(entry: Any) -> tuple[str, int] | None:
    """Return day and kind id of one collection date, None when the entry is odd."""
    if not isinstance(entry, dict) or not isinstance(entry.get("bezirk"), dict):
        return None
    day, kind_id = _iso_day(entry.get("datum")), _whole_number(entry["bezirk"].get("fraktionId"))
    return None if day is None or kind_id is None else (day, kind_id)


def _iso_day(value: Any) -> str | None:
    """Return a calendar day written as `YYYY-MM-DD`, None for anything else."""
    if not isinstance(value, str) or not ISO_DAY.fullmatch(value):
        return None
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return None
    return value


def _whole_number(value: Any) -> int | None:
    """Return an id the source writes as a number or as digits, None for anything else."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    return int(value) if WHOLE_NUMBER.fullmatch(str(value)) else None


def _name(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return RHYTHM.sub("", value).strip()[:MAX_NAME_LENGTH] or None


def _color(value: Any) -> str:
    if isinstance(value, str) and HEX_COLOR.fullmatch(value):
        return "#" + value
    return DEFAULT_COLOR

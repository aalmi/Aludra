"""The entries of the plugin `countdown`: read from the setting, counted, and put in order."""

from __future__ import annotations

import datetime
import re
from typing import Any, NamedTuple

from . import marks, spans

SINCE = "since"
UNTIL = "until"
MAX_ENTRIES = 20
MAX_NAME_LENGTH = 30
ISO_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# The years a `date` setting can hold.
FIRST_YEAR = 1900
LAST_YEAR = 2199
# A day or a round number this close is announced: its entry moves up and the card says so.
SOON_DAYS = 14
# Where an entry stands in the list: what is due today, what is soon (the nearest first), what
# is coming (the nearest first), what is counted since (in the order of the user), what is over.
DUE, SOON, COMING, RUNNING, OVER = range(5)

Entry = dict[str, Any]


class Item(NamedTuple):
    """One entry as the user made it."""

    name: str
    date: datetime.date
    kind: str
    yearly: bool


def read(setting: Any) -> list[Item]:
    """Return the usable entries of the setting `events`. Anything odd is left out."""
    items = []
    for raw in setting if isinstance(setting, list) else []:
        item = _item(raw)
        if item is not None:
            items.append(item)
    return items[:MAX_ENTRIES]


def _item(raw: Any) -> Item | None:
    if not isinstance(raw, dict):
        return None
    name, date = raw.get("name"), _day(raw.get("date"))
    if not isinstance(name, str) or not name.strip() or date is None:
        return None
    # Without a usable kind an entry counts since its day (and down to it while it is ahead).
    kind = UNTIL if raw.get("kind") == UNTIL else SINCE
    return Item(name.strip()[:MAX_NAME_LENGTH], date, kind, raw.get("yearly") is True)


def _day(value: Any) -> datetime.date | None:
    """Return a day written as `YYYY-MM-DD` within the years of a setting, else None."""
    if not isinstance(value, str) or not ISO_DAY.fullmatch(value):
        return None
    try:
        day = datetime.date.fromisoformat(value)
    except ValueError:
        return None
    return day if FIRST_YEAR <= day.year <= LAST_YEAR else None


def counted(
    items: list[Item], today: datetime.date, round_numbers: bool
) -> tuple[list[Entry], list[marks.Mark]]:
    """Return every entry counted for `today`, in the order of the list, and the marks to come."""
    described = [_counted(item, today, round_numbers) for item in items]
    order = sorted(range(len(described)), key=lambda place: _place(described[place][0], place))
    ahead = [mark for _, coming in described for mark in coming]
    ahead.sort(key=lambda mark: mark["in_days"])  # stable: entries keep the order of the user
    return [described[place][0] for place in order], ahead


def _place(entry: Entry, position: int) -> tuple[int, int]:
    counts_since = entry["state"] == "since"
    if entry["state"] == "today" or entry["mark"] is not None:
        return (DUE, position)
    if entry["soon"]:
        return (SOON, entry["next"]["in_days"] if counts_since else entry["days"])
    if counts_since:
        return (RUNNING, position)
    return (COMING if entry["state"] == "until" else OVER, entry["days"])


def _counted(
    item: Item, today: datetime.date, round_numbers: bool
) -> tuple[Entry, list[marks.Mark]]:
    """Return one entry counted for `today` and its marks to come, each with the name."""
    # An entry that counts since a day still ahead counts down to it until it begins.
    if item.kind == SINCE and item.date <= today:
        entry, coming = _since(item, today, round_numbers)
    else:
        entry, coming = _until(item, today)
    nearest = min(coming, key=lambda mark: mark["in_days"], default=None)
    entry["next"] = nearest
    if entry["state"] == "since":
        entry["soon"] = nearest is not None and nearest["in_days"] <= SOON_DAYS
    else:
        entry["soon"] = entry["state"] == "until" and entry["days"] <= SOON_DAYS
    return entry, [{"name": item.name, **mark} for mark in coming]


def _since(item: Item, today: datetime.date, round_numbers: bool) -> tuple[Entry, list[marks.Mark]]:
    days = (today - item.date).days
    years = spans.whole_years(item.date, today) + 1
    next_one = spans.anniversary(item.date, years)
    entry = {
        "name": item.name,
        "state": "since" if days else "today",
        "days": days,
        "date": item.date.isoformat(),
        "span": spans.span(item.date, today) if days else None,
        "anniversary": {
            "years": years,
            "date": next_one.isoformat(),
            "in_days": (next_one - today).days,
        },
        "mark": marks.reached(item.date, today, item.yearly, round_numbers),
    }
    return entry, marks.coming(item.date, today, item.yearly, round_numbers)


def _until(item: Item, today: datetime.date) -> tuple[Entry, list[marks.Mark]]:
    target = spans.next_return(item.date, today) if item.yearly else item.date
    days = (target - today).days
    entry = {
        "name": item.name,
        "state": "today" if days == 0 else "until" if days > 0 else "past",
        "days": abs(days),
        "date": target.isoformat(),
        "span": None,
        "anniversary": None,
        "mark": None,
    }
    return entry, []

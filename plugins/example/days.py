"""The days of the year the example plugin can count to, and when each comes next."""

from __future__ import annotations

import datetime
import functools
import json
import re
from pathlib import Path
from typing import Any

# The days with a fixed date as (month, day). Easter Sunday moves and is calculated.
FIXED: dict[str, tuple[int, int]] = {
    "new_year": (1, 1),
    "valentine": (2, 14),
    "may_day": (5, 1),
    "halloween": (10, 31),
    "st_nicholas": (12, 6),
    "christmas_eve": (12, 24),
    "new_years_eve": (12, 31),
}
EASTER = "easter"
# The days there are to choose from. Their names stand in the texts of the plugin.
NAMES = (*FIXED, EASTER)
# The texts of the plugin, one file per language (texts/<language>.json), German the source.
TEXTS = Path(__file__).with_name("texts")
SOURCE_LANGUAGE = "de"
FALLBACK_LANGUAGE = "en"
LANGUAGE = re.compile(r"[a-z]{2,3}")
# A day of the user as the setting `own` stores it: "MM-DD", a day of any year.
OWN_DATE = re.compile(r"([0-9]{2})-([0-9]{2})")
MAX_OWN_NAME_LENGTH = 24
YEARS_TO_NEXT_LEAP_DAY = 8  # 29 February comes at the latest eight years on (2096 to 2104)

Day = dict[str, Any]


def easter_sunday(year: int) -> datetime.date:
    """Return Easter Sunday of a year (Gregorian calendar, the method of Butcher and Meeus)."""
    century, in_century = divmod(year, 100)
    golden = year % 19
    moon = (
        19 * golden + century - century // 4 - (century - (century + 8) // 25 + 1) // 3 + 15
    ) % 30
    weekday = (32 + 2 * (century % 4) + 2 * (in_century // 4) - moon - in_century % 4) % 7
    shift = (golden + 11 * moon + 22 * weekday) // 451
    month, day = divmod(moon + weekday - 7 * shift + 114, 31)
    return datetime.date(year, month, day + 1)


def _texts(language: str) -> dict[str, Any]:
    """Return the texts of one language, empty for a language the plugin does not bring."""
    file = TEXTS / f"{language}.json"
    if not LANGUAGE.fullmatch(language) or not file.is_file():
        return {}
    texts = json.loads(file.read_text(encoding="utf-8"))
    return texts if isinstance(texts, dict) else {}


@functools.cache
def _names(language: str) -> dict[str, str]:
    """Return the names of the days in a language. A name it lacks in English, else in German."""
    found: dict[str, str] = {}
    for wanted in (SOURCE_LANGUAGE, FALLBACK_LANGUAGE, language):
        found.update(_texts(wanted).get("dayNames", {}))
    return found


def name(day_id: str, language: str) -> str:
    """Return the name of a day in the language of the frame, else in English, else in German."""
    return _names(language)[day_id]


def _date_in(day_id: str, year: int) -> datetime.date:
    return easter_sunday(year) if day_id == EASTER else datetime.date(year, *FIXED[day_id])


def next_date(day_id: str, today: datetime.date) -> datetime.date:
    """Return when a day comes next: today counts, afterwards it is next year's."""
    this_year = _date_in(day_id, today.year)
    return this_year if this_year >= today else _date_in(day_id, today.year + 1)


def _next_own_date(text: Any, today: datetime.date) -> datetime.date | None:
    """Return when the day "MM-DD" comes next (29 February: in its year), None if it is no day."""
    found = OWN_DATE.fullmatch(text) if isinstance(text, str) else None
    if found is None:
        return None
    for year in range(today.year, today.year + YEARS_TO_NEXT_LEAP_DAY + 1):
        try:
            date = datetime.date(year, int(found[1]), int(found[2]))
        except ValueError:
            continue  # no such day in this year
        if date >= today:
            return date
    return None


def own_days(entries: Any, today: datetime.date) -> list[Day]:
    """Return the usable days of the user (setting `own`) in the form of the known days."""
    days = []
    for position, entry in enumerate(entries if isinstance(entries, list) else []):
        own_name = entry.get("name") if isinstance(entry, dict) else None
        date = _next_own_date(entry.get("date"), today) if isinstance(entry, dict) else None
        if isinstance(own_name, str) and own_name.strip() and date is not None:
            days.append({
                "id": f"own_{position}",
                "name": own_name.strip()[:MAX_OWN_NAME_LENGTH],
                "date": date.isoformat(),
                "days": (date - today).days,
            })  # fmt: skip
    return days


def upcoming(today: datetime.date, language: str, own: Any = None) -> list[Day]:
    """Return every known day and the days of the user, each with its next date, nearest first."""
    days = own_days(own, today)
    for day_id in NAMES:
        date = next_date(day_id, today)
        days.append({
            "id": day_id,
            "name": name(day_id, language),
            "date": date.isoformat(),
            "days": (date - today).days,
        })  # fmt: skip
    return sorted(days, key=lambda day: (day["days"], day["id"]))


def matching(text: str, language: str) -> list[dict[str, str]]:
    """Return the days whose name holds every word of the text, as value and label."""
    words = text.casefold().split()
    found = [
        {"value": day_id, "label": name(day_id, language)}
        for day_id in NAMES
        if all(word in name(day_id, language).casefold() for word in words)
    ]
    return sorted(found, key=lambda hit: hit["label"])

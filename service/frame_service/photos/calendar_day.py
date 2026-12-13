"""The date of a caption: a day of the calendar written as YYYY-MM-DD, nothing else."""

from __future__ import annotations

import datetime
import re

# date.fromisoformat alone is not enough: from Python 3.11 on (the device runs 3.13) it also
# takes "20240101", "2024-W01-1" and other forms of ISO 8601 that the API does not promise.
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def calendar_day(text: object) -> datetime.date | None:
    """Return the day `text` names in the form YYYY-MM-DD, or None for anything else."""
    if not isinstance(text, str) or not DAY.fullmatch(text):
        return None
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None  # the form is right, the day does not exist (2024-02-30)

"""What the plugin knows per chosen source between runs, and which sources are due now.

Every item carries the id of its source (`feed`), so the items of the last run are told apart
by it even where several sources share a name and a category.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from frame_kit import inputs, net

from . import reading
from .budget import Budget
from .catalog import Source

REFRESH_S = 1200
MIN_NEXT_S = 60
# How long the items of a failing source stay. Older news should not be presented as current.
# By then the service has asked again several times (growing pauses up to 20 min).
MAX_AGE_S = 2 * 3600
# The service ends a run after 30 s and a request may take 12 s (feeds.REQUEST_TIMEOUT_S).
# Sources that have not been asked by then wait for the next run, so the answers that did arrive
# are not lost.
SOURCES_BUDGET_S = 12
# What asking a source and reading its answer can raise. Wrong shapes are reported as ValueError.
READ_ERRORS = (net.FetchError, ValueError, ElementTree.ParseError)
# What the later steps rely on in an item of the previous data.
ITEM_TEXTS = ("feed", "source", "title")

Item = dict[str, Any]


@dataclass
class State:
    """What is known per source id: its items, when they were fetched, what failed in this run.

    `held` are the sources that were due but not asked, because the hour of requests to their
    operator was used up.
    """

    items: dict[str, list[Item]]
    fetched: dict[str, int | None]
    failed: set[str] = field(default_factory=set)
    held: set[str] = field(default_factory=set)
    error: Exception | None = None


def previous_state(previous: object, chosen: list[Source], now: int) -> State:
    """Return what the last run left for the chosen sources, as far as it still applies.

    A source the user no longer chose keeps nothing, nor does one fetched `MAX_AGE_S` or more ago.
    """
    ids = [source.id for source in chosen]
    state = State({source_id: [] for source_id in ids}, dict.fromkeys(ids))
    if not isinstance(previous, dict):
        return state
    times = previous.get("fetched")
    for source_id in ids:
        time_fetched = times.get(source_id) if isinstance(times, dict) else None
        if isinstance(time_fetched, int) and _is_recent(time_fetched, now):
            state.items[source_id] = _previous_items(previous.get("categories"), source_id)
            state.fetched[source_id] = time_fetched
    return state


def _is_recent(time_fetched: int, now: int) -> bool:
    """Tell whether items fetched then may still be shown (a clock set back counts the same)."""
    return abs(now - time_fetched) < MAX_AGE_S


def _previous_items(categories: object, source_id: str) -> list[Item]:
    """Return the items one source delivered in an earlier run."""
    lists = categories.values() if isinstance(categories, dict) else ()
    found = (item for items in lists if isinstance(items, list) for item in items)
    return [item for item in found if _is_item(item) and item["feed"] == source_id]


def _is_item(item: object) -> bool:
    """Tell whether an entry of the previous data has what the later steps rely on."""
    if not isinstance(item, dict):
        return False
    return all(isinstance(item.get(key), str) for key in ITEM_TEXTS)


def budgets(chosen: list[Source], directory: Path, now: int) -> dict[str, Budget]:
    """Return the hour of requests of every chosen operator whose terms limit them."""
    limits = {s.operator.id: s.operator.hourly_limit for s in chosen if s.operator.hourly_limit}
    return {operator: Budget(directory, now, operator, limit) for operator, limit in limits.items()}


def refresh(state: State, chosen: list[Source], started: float, hours: dict[str, Budget]) -> None:
    """Ask every source that is due. One that fails or may not be asked keeps its items."""
    now = int(time.time())
    for source in chosen:
        if not inputs.is_due(state.fetched[source.id], now, REFRESH_S):
            continue
        if time.monotonic() - started >= SOURCES_BUDGET_S:
            state.failed.add(source.id)
            continue
        hour = hours.get(source.operator.id)
        if hour is not None and not hour.take(now):
            state.held.add(source.id)
            continue
        try:
            state.items[source.id] = _not_empty(reading.read(source))
            state.fetched[source.id] = int(time.time())
        except READ_ERRORS as error:
            # Handled: the previous items stay, and `incomplete` makes the service ask again.
            state.failed.add(source.id)
            state.error = error


def _not_empty(items: list[Item]) -> list[Item]:
    """Return the items. An answer without a usable one counts as a failed request."""
    if not items:
        raise ValueError("source without usable news")
    return items


def next_s(state: State, hours: dict[str, Budget]) -> int:
    """Return the seconds until the earliest source is due again."""
    now = int(time.time())
    # A failed source does not count: the service repeats an incomplete run with growing pauses,
    # and "due now" would turn that into a request every minute. A held one waits for its hour.
    waiting = state.failed | state.held
    times = [time_fetched for key, time_fetched in state.fetched.items() if key not in waiting]
    waits = [time_fetched + REFRESH_S - now for time_fetched in times if time_fetched is not None]
    if state.held:
        wait_s = min((hour.wait_s(now) for hour in hours.values() if hour.wait_s(now)), default=0)
        waits.append(wait_s)
        print(f"news: hourly limit of a source reached, asking again in {wait_s} s")
    return max(MIN_NEXT_S, min(waits, default=REFRESH_S))

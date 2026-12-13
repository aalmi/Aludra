"""Keeps the course of the prices of a few stations, written along from fetch to fetch.

The source has no history, so the plugin notes what it sees: per station a list of points
`[time, e5, e10, diesel]` (Unix seconds, euros per litre or None), one point whenever a price
differs from the point before. Between two points the price of the earlier one holds. A point
without any price is a gap: from then on nothing was seen until the next point (no fetch for
`GAP_S` or longer, the device off), so no price is drawn there as if it had held.
"""

from __future__ import annotations

from typing import Any

from . import tankerkoenig

KEEP_S = 48 * 3600  # today and yesterday at any time of the day
MAX_POINTS = 96  # per station. Prices change a few dozen times a day at most
MAX_SERIES = 12
CHEAPEST_PER_FUEL = 3
POINT_LENGTH = 1 + len(tankerkoenig.FUELS)
# Without a look at the prices for this long, what they did meanwhile is not known (the same two
# hours after which the plugin shows no prices any more).
GAP_S = 2 * 3600
GAP: list[Any] = [None] * len(tankerkoenig.FUELS)

Point = list[Any]
History = dict[str, list[Point]]


def updated(
    previous: Any,
    stations: list[dict[str, Any]],
    favourite: str | None,
    now: int,
    seen: int | None,
) -> History:
    """Return the history after a fetch: a new point where a price of a followed station changed.

    Followed are the favourite and the cheapest open stations of every fuel, and whoever was
    followed before as long as there is room. A station the source no longer lists loses its
    history: its prices could have changed unseen. `seen` is when the prices were last fetched
    before (None: not known). After a longer pause a gap goes before the new point.
    """
    listed = {station["id"]: station for station in stations}
    known = kept(previous)
    wanted = _wanted(stations, favourite)
    followed = wanted + [name for name in known if name in listed and name not in wanted]
    history: History = {}
    for name in followed[:MAX_SERIES]:
        points = _with_gap(_within_reach(known.get(name, []), now), seen, now)
        prices = [listed[name][fuel] for fuel in tankerkoenig.FUELS]
        if not points or points[-1][1:] != prices:
            points.append([now, *prices])
        history[name] = points[-MAX_POINTS:]
    return history


def interrupted(history: History, seen: int | None, now: int) -> History:
    """Return the history with a gap after `seen` where nothing has been seen for `GAP_S`."""
    return {name: _with_gap(points, seen, now) for name, points in history.items()}


def _with_gap(points: list[Point], seen: int | None, now: int) -> list[Point]:
    """Return the points with a gap after the last look at the prices, if that is long ago.

    The gap begins a second after `seen`. Without that time a second after the last point.
    """
    if not points or points[-1][1:] == GAP or (seen is not None and now - seen < GAP_S):
        return points
    at = max(points[-1][0], seen if seen is not None else 0) + 1
    return [*points, [at, *GAP]] if at < now else points


def kept(previous: Any) -> History:
    """Return what of an earlier history is usable. It comes back from the service unchecked."""
    if not isinstance(previous, dict):
        return {}
    history: History = {}
    for name, points in list(previous.items())[:MAX_SERIES]:
        if not isinstance(name, str) or not tankerkoenig.STATION_ID.fullmatch(name):
            continue
        usable = [point for point in points if _is_point(point)] if isinstance(points, list) else []
        in_order = [
            point
            for position, point in enumerate(usable)
            if position == 0 or usable[position - 1][0] < point[0]
        ]
        if in_order:
            history[name] = in_order[-MAX_POINTS:]
    return history


def _wanted(stations: list[dict[str, Any]], favourite: str | None) -> list[str]:
    """Return the stations to follow from now on: the favourite first, then the cheapest."""
    wanted = [station["id"] for station in stations if station["id"] == favourite]
    for fuel in tankerkoenig.FUELS:
        selling = [station for station in stations if station["open"] and station[fuel]]
        selling.sort(key=lambda station: (station[fuel], station["distance_km"]))
        wanted += [station["id"] for station in selling[:CHEAPEST_PER_FUEL]]
    return list(dict.fromkeys(wanted))


def _within_reach(points: list[Point], now: int) -> list[Point]:
    """Return the points of the last 48 hours and the one before them, which still held then."""
    # A point from the future means the clock of the device was set back. It says nothing.
    past = [point for point in points if point[0] <= now]
    first = next((at for at, point in enumerate(past) if point[0] >= now - KEEP_S), len(past))
    return past[max(0, first - 1) :]


def _is_point(point: Any) -> bool:
    if not isinstance(point, list) or len(point) != POINT_LENGTH:
        return False
    time_noted, prices = point[0], point[1:]
    if isinstance(time_noted, bool) or not isinstance(time_noted, int) or time_noted < 0:
        return False
    return all(_is_price(price) for price in prices)


def _is_price(price: Any) -> bool:
    if price is None:
        return True
    is_number = isinstance(price, (int, float)) and not isinstance(price, bool)
    return is_number and tankerkoenig.MIN_PRICE_EUR <= price <= tankerkoenig.MAX_PRICE_EUR

"""Data part of the plugin `stocks`: quotes of the chosen shares and the dollar rate."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

from frame_kit import inputs, net

from . import finnhub

REFRESH_S = 300
RATE_REFRESH_S = 6 * 3600
# How long the last rate stays while its requests fail. The bank sets a rate on working days
# only, so one of last Thursday still holds on Easter Monday. One older than these four days
# is no rate of today, and amounts in euros made with it would look current.
RATE_MAX_AGE_S = 4 * 86400
MIN_NEXT_S = 60
# How long the last prices stay while requests fail. Older ones are no current prices.
MAX_AGE_S = 2 * 3600
# The word for a run that asked for every share and got no price for any of them.
NO_QUOTES = "no_quotes"
# A refused key stays refused until the user enters another one, and that change is fetched at
# once. Asking every 5 minutes would only burden the source.
KEY_REJECTED_NEXT_S = 3600
# The service ends a run after 30 s and throws away everything it fetched. A run therefore
# stops asking well before that: up to 9 shares one after the other, each allowed 15 s by the
# kit, would not fit. What is not asked for in time keeps its last price.
BUDGET_S = 22
MIN_REQUEST_S = 3  # a request with less time left than this is not started
MIN_QUERY_LENGTH = 2
MAX_QUERY_LENGTH = 40
KEY_REJECTED_STATUS = (401, 403)
RATE_LIMITED_STATUS = 429
# A rate outside these bounds is a wrong answer, not a rate (the euro never was that far off).
MIN_RATE = 0.3
MAX_RATE = 3
# The reference rate of the European Central Bank itself (the setting promises that one). The
# address without a provider would give a blend of many sources (docs/data-sources.md).
RATE_URL = "https://api.frankfurter.dev/v2/providers/ecb/rate/usd/eur"
RATE_PAIR = ("USD", "EUR")
# What is missing, as keys of `messages` in plugin.json: the service shows the sentence to each
# in the language of the frame.
SETUP_KEY = "key"
SETUP_SYMBOLS = "symbols"
SETUP_KEY_REJECTED = "key_rejected"

Quote = dict[str, Any]


@dataclass
class _Quotes:
    """The quotes with the time they were fetched and the outcome of the last request."""

    quotes: list[Quote]
    fetched: int | None
    error: str | None
    offline: bool = False


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the quotes of the chosen shares in US dollars and the rate to the euro."""
    settings = request["settings"]
    if not settings["key"]:
        return {"setup": SETUP_KEY}
    if not settings["symbols"]:
        return {"setup": SETUP_SYMBOLS}
    previous = request.get("previous")
    previous = previous if isinstance(previous, dict) else {}
    now = int(time.time())
    deadline = time.monotonic() + BUDGET_S
    rate, rate_fetched = _rate(previous, now, deadline)
    quotes = _previous_quotes(previous, settings["symbols"])
    if request.get("changed") or inputs.is_due(quotes.fetched, now, REFRESH_S):
        quotes = _fetched_quotes(quotes, settings, now, deadline)
    data = {
        "quotes": quotes.quotes,
        "usd_to_eur": rate,
        "fetched": {"quotes": quotes.fetched, "rate": rate_fetched},
        "error": quotes.error,
    }
    rejected = quotes.error == "key_rejected"
    next_s = KEY_REJECTED_NEXT_S if rejected else _next_s(quotes.fetched, now)
    result: dict[str, Any] = {"data": data, "next_s": next_s}
    # Without the rate a display set to euro can only show dollars: worth asking again soon. Not
    # with a refused key: each try would ask for the quotes again, long before the hour is up.
    if not rejected and (quotes.offline or (rate is None and settings["currency"] == "eur")):
        result["incomplete"] = True
    return result


def search(request: dict[str, Any]) -> dict[str, Any]:
    """Return the shares matching `request["query"]` for the setting `symbols`."""
    if request["key"] != "symbols":
        raise ValueError("this setting has no search")
    key = request["settings"]["key"]
    if not key:
        return {"setup": SETUP_KEY}
    query = str(request["query"]).strip()[:MAX_QUERY_LENGTH]
    if len(query) < MIN_QUERY_LENGTH:
        return {"results": []}
    try:
        return {"results": finnhub.search(query, key)}
    except net.FetchError as error:
        if error.status in KEY_REJECTED_STATUS:
            return {"setup": SETUP_KEY_REJECTED}
        raise


def _next_s(quotes_fetched: int | None, now: int) -> int:
    """Return the seconds until the quotes are due again."""
    # Quotes that could not be fetched in this run are tried again after a whole interval, as
    # before. When the network is missing, `incomplete` makes the service ask earlier.
    if quotes_fetched is None or inputs.is_due(quotes_fetched, now, REFRESH_S):
        return REFRESH_S
    return max(MIN_NEXT_S, quotes_fetched + REFRESH_S - now)


def _time_left(deadline: float) -> float:
    """Return the seconds a request may still take (0: start none)."""
    left = deadline - time.monotonic()
    return min(net.TIMEOUT_S, left) if left >= MIN_REQUEST_S else 0.0


def _rate(previous: dict[str, Any], now: int, deadline: float) -> tuple[float | None, int | None]:
    """Return the euros per US dollar and when they were fetched.

    A failed request keeps both, unless the rate is `RATE_MAX_AGE_S` old by then (or its time
    lies that far ahead: the clock was set back).
    """
    times = previous.get("fetched")
    rate = _checked_rate(previous.get("usd_to_eur"))
    time_fetched = times.get("rate") if isinstance(times, dict) and rate is not None else None
    time_fetched = time_fetched if isinstance(time_fetched, int) else None
    if not inputs.is_due(time_fetched, now, RATE_REFRESH_S):
        return rate, time_fetched
    if time_fetched is None or abs(now - time_fetched) >= RATE_MAX_AGE_S:
        rate, time_fetched = None, None  # too old to be kept should the request fail
    try:
        # Half the budget at most: the quotes matter more than a rate that changes once a day.
        timeout_s = min(_time_left(deadline), BUDGET_S / 2)
        answer = net.get_json(os.environ.get("ALUDRA_EXCHANGE_RATE", RATE_URL), timeout_s=timeout_s)
    except net.FetchError:
        # Handled: the previous rate stays and the next run asks again.
        return rate, time_fetched
    is_pair = isinstance(answer, dict) and (answer.get("base"), answer.get("quote")) == RATE_PAIR
    new_rate = _checked_rate(answer.get("rate")) if is_pair else None
    return (rate, time_fetched) if new_rate is None else (new_rate, now)


def _checked_rate(value: object) -> float | None:
    """Return the value if it is a believable rate, else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if MIN_RATE < value < MAX_RATE else None


def _previous_quotes(previous: dict[str, Any], chosen: list[dict[str, Any]]) -> _Quotes:
    """Return the quotes of the last run for the shares that are still chosen, in their order."""
    quotes, times = previous.get("quotes"), previous.get("fetched")
    by_symbol = {
        quote.get("symbol"): quote
        for quote in (quotes if isinstance(quotes, list) else [])
        if isinstance(quote, dict)
    }
    kept = [by_symbol[entry["value"]] for entry in chosen if entry["value"] in by_symbol]
    time_fetched = times.get("quotes") if isinstance(times, dict) else None
    error = previous.get("error")
    return _Quotes(
        kept,
        time_fetched if isinstance(time_fetched, int) else None,
        error if isinstance(error, str) else None,
    )


def _fetched_quotes(
    previous: _Quotes, settings: dict[str, Any], now: int, deadline: float
) -> _Quotes:
    """Ask the source for every chosen share until a request fails or the time is up.

    The shares not asked for keep their last prices, each unless it is `MAX_AGE_S` old. The time
    of the quotes is then the one of the oldest price, so the display does not call old prices
    new and the next run asks for all of them again.
    """
    quotes: list[Quote] = []
    chosen = settings["symbols"]
    for position, entry in enumerate(chosen):
        timeout_s = _time_left(deadline)
        try:
            if not timeout_s:
                raise net.FetchError("the time of the run is up")
            prices = finnhub.quote(entry["value"], settings["key"], timeout_s)
        except net.FetchError as error:
            kept = quotes + _kept_quotes(previous, chosen[position:], now)
            oldest = min((quote["fetched"] for quote in kept), default=None)
            return _Quotes(kept, oldest, _error_code(error), error.offline)
        if prices is not None:
            quotes.append(
                {"symbol": entry["value"], "name": entry["label"], **prices, "fetched": now}
            )
    return _Quotes(quotes, now, None if quotes else NO_QUOTES)


def _kept_quotes(old: _Quotes, entries: list[dict[str, Any]], now: int) -> list[Quote]:
    """Return the old quotes of the given shares that are not too old, in their order.

    Each price counts by its own time (one of an earlier version of the plugin, which had none,
    by the time of all quotes). A time that far in the future (the clock was set back) counts as
    old as well.
    """
    by_symbol = {quote["symbol"]: quote for quote in old.quotes}
    kept = []
    for entry in entries:
        quote = by_symbol.get(entry["value"])
        fetched = None if quote is None else quote.get("fetched", old.fetched)
        if quote is None or isinstance(fetched, bool) or not isinstance(fetched, int):
            continue
        if abs(now - fetched) < MAX_AGE_S:
            kept.append({**quote, "fetched": fetched})
    return kept


def _error_code(error: net.FetchError) -> str:
    """Return the word for a failed request that the display turns into a sentence."""
    if error.status in KEY_REJECTED_STATUS:
        return "key_rejected"
    if error.status == RATE_LIMITED_STATUS:
        return "rate_limited"
    return "unavailable"

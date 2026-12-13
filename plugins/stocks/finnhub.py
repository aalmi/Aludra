"""Reads quotes and search results from Finnhub (US exchanges, needs a free access key)."""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote as url_quote

from frame_kit import inputs, net

SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")
# A dot with two or more letters behind it marks a listing outside the US (".DE"), for which
# there are no quotes. One letter is a class of shares of a US company ("BRK.B").
FOREIGN_LISTING = re.compile(r"\.[A-Z0-9]{2,}$|\..*\.")
LETTERS = re.compile(r"[^\W\d_]+")
SEARCHED_TYPES = ("Common Stock", "ADR", "ETP", "REIT")
SEARCH_RESULTS = 8
NAME_LENGTH = 60


def quote(symbol: str, key: str, timeout_s: float = net.TIMEOUT_S) -> dict[str, Any] | None:
    """Return the price fields of one share in US dollars, or None if the source has no price."""
    answer = _get(f"quote?symbol={url_quote(symbol)}", key, timeout_s)
    if not isinstance(answer, dict):
        raise net.FetchError("the answer of the source is unreadable")
    price = inputs.number(answer.get("c"))
    if price is None or price <= 0:  # the source answers with zeros for a symbol it does not know
        return None
    return {
        "price_usd": price,
        "change_usd": inputs.number(answer.get("d")) or 0.0,
        "change_percent": inputs.number(answer.get("dp")) or 0.0,
        "high_usd": inputs.number(answer.get("h")) or None,
        "low_usd": inputs.number(answer.get("l")) or None,
        "previous_close_usd": inputs.number(answer.get("pc")) or None,
    }


def search(text: str, key: str) -> list[dict[str, str]]:
    """Return shares, ADR, ETP and REIT on US exchanges matching the text, as value and label."""
    answer = _get(f"search?exchange=US&q={url_quote(text)}", key)
    found = answer.get("result", []) if isinstance(answer, dict) else None
    if not isinstance(found, list):
        raise net.FetchError("the answer of the source is unreadable")
    results = []
    for entry in found:
        symbol = entry.get("symbol") if isinstance(entry, dict) else None
        if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol):
            continue
        if entry.get("type") in SEARCHED_TYPES and not FOREIGN_LISTING.search(symbol):
            name = entry.get("description")
            label = _name(name)[:NAME_LENGTH] if isinstance(name, str) else ""
            results.append({"value": symbol, "label": label})
    return results[:SEARCH_RESULTS]


def _name(shouted: str) -> str:
    """Return a name the source writes in capitals the way it is read: "Beispiel Holding Inc".

    A word with "&" stays as it is ("AT&T"), and the one letter behind an apostrophe stays
    small ("Mcdonald's"). `str.title` would make "At&T" and "Mcdonald'S" of them.
    """

    def cased(part: re.Match[str]) -> str:
        letters = part.group()
        after_apostrophe = part.string[part.start() - 1 : part.start()] == "'"
        return letters.lower() if after_apostrophe and len(letters) == 1 else letters.capitalize()

    return " ".join(word if "&" in word else LETTERS.sub(cased, word) for word in shouted.split())


def _get(path: str, key: str, timeout_s: float = net.TIMEOUT_S) -> Any:
    """Return the answer of Finnhub to a path with its parameters.

    The access key travels in a request header, which Finnhub takes as well: an address with
    the key in it could end up in a log.
    """
    base = os.environ.get("ALUDRA_FINNHUB", "https://finnhub.io/api/v1")
    headers = {"X-Finnhub-Token": key}
    return net.get_json(f"{base}/{path}", timeout_s=timeout_s, headers=headers)

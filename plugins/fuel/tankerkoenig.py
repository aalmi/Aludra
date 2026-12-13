"""Reads the stations around a place from Tankerkönig (prices of the MTS-K, needs a free key).

The shape of the answer is the one documented at https://creativecommons.tankerkoenig.de
(method `list.php`). Nothing of it is used unchecked.
"""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import quote as url_quote

from frame_kit import inputs, net

BASE_URL = "https://creativecommons.tankerkoenig.de/json"
FUELS = ("e5", "e10", "diesel")
MAX_RADIUS_KM = 25  # the source refuses more
# 25 km around the middle of a large city are several hundred stations of about 400 bytes.
ANSWER_LIMIT_BYTES = 1_000_000
STATION_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# A litre of fuel outside these bounds is a wrong answer, not a price.
MIN_PRICE_EUR = 0.5
MAX_PRICE_EUR = 5.0
PRICE_DECIMALS = 3
# The source measures as the crow flies. A little beyond the radius is rounding, more is wrong.
DISTANCE_SLACK_KM = 1
DISTANCE_DECIMALS = 2
MAX_ENTRIES_READ = 2000
NAME_LENGTH = 60
BRAND_LENGTH = 30
STREET_LENGTH = 80
PLACE_LENGTH = 60
MESSAGE_LENGTH = 120
POST_CODE = re.compile(r"[0-9]{4,5}")
POST_CODE_DIGITS = 5
SHOUTING_FROM = 4  # letters. Shorter words in capitals within a name are brands ("JET", "OMV")

Station = dict[str, Any]


class RefusedError(Exception):
    """The source answered, but refuses the request (`ok` is false). `reason` is its message."""

    def __init__(self, reason: str) -> None:
        """Keep the shortened message of the source."""
        super().__init__(reason)
        self.reason = reason


def stations(lat: float, lon: float, radius_km: float, key: str) -> list[Station]:
    """Return the usable stations within the radius with all three prices, the nearest first.

    Raises:
        RefusedError: The source refuses the request (wrong key, too many requests).
        net.FetchError: No usable answer arrived.
    """
    base = os.environ.get("ALUDRA_TANKERKOENIG", BASE_URL)
    # `type=all` delivers the three prices in one request. The source then sorts by distance.
    query = f"lat={lat:.5f}&lng={lon:.5f}&rad={radius_km:g}&sort=dist&type=all"
    address = f"{base}/list.php?{query}&apikey={url_quote(key, safe='')}"
    answer = net.get_json(address, limit_bytes=ANSWER_LIMIT_BYTES)
    if not isinstance(answer, dict):
        raise net.FetchError("the answer of the source is unreadable")
    if answer.get("ok") is not True:
        raise RefusedError(_text(_without_key(answer.get("message"), key), MESSAGE_LENGTH))
    entries = answer.get("stations")
    if not isinstance(entries, list):
        raise net.FetchError("the answer of the source is unreadable")
    found: dict[str, Station] = {}
    for entry in entries[:MAX_ENTRIES_READ]:
        station = _station(entry, radius_km) if isinstance(entry, dict) else None
        if station is not None:
            found.setdefault(station["id"], station)
    return sorted(found.values(), key=lambda station: (station["distance_km"], station["id"]))


def _station(entry: dict[str, Any], radius_km: float) -> Station | None:
    """Return one station in the shape of `data`, None if it is of no use."""
    identifier = entry.get("id")
    distance = inputs.number(entry.get("dist"), 0, radius_km + DISTANCE_SLACK_KM)
    is_open = entry.get("isOpen")
    prices = {fuel: _price(entry.get(fuel)) for fuel in FUELS}
    if not isinstance(identifier, str) or not STATION_ID.fullmatch(identifier.lower()):
        return None
    if distance is None or not isinstance(is_open, bool) or not any(prices.values()):
        return None
    street = _calm(_text(entry.get("street"), STREET_LENGTH))
    number = _text(entry.get("houseNumber"), STREET_LENGTH)
    return {
        "id": identifier.lower(),
        "brand": _text(entry.get("brand"), BRAND_LENGTH),
        "name": _calm(_text(entry.get("name"), NAME_LENGTH), SHOUTING_FROM),
        "street": f"{street} {number}".strip()[:STREET_LENGTH],
        "post_code": _post_code(entry.get("postCode")),
        "place": _calm(_text(entry.get("place"), PLACE_LENGTH)),
        "distance_km": round(distance, DISTANCE_DECIMALS),
        "open": is_open,
        **prices,
    }


def _price(value: object) -> float | None:
    """Return a believable price in euros per litre. A fuel the station lacks is None."""
    price = inputs.number(value, MIN_PRICE_EUR, MAX_PRICE_EUR)
    return None if price is None else round(price, PRICE_DECIMALS)


def _without_key(message: object, key: str) -> object:
    """Return the message of the source with the key replaced, before anything shortens it.

    Shortened first, a key at the cut would lose its end and with it the match: its beginning
    would reach the journal.
    """
    if not isinstance(message, str) or not key:
        return message
    return message.replace(key, "…")


def _text(value: object, length: int) -> str:
    """Return a text of the source on one line, without control characters, shortened."""
    if not isinstance(value, str):
        return ""
    printable = "".join(sign if sign.isprintable() else " " for sign in value)
    return " ".join(printable.split())[:length]


def _calm(text: str, shortest: int = 1) -> str:
    """Return a text the source writes in capitals ("MUSTERSTRASSE") in ordinary writing.

    Words shorter than `shortest` letters stay as they are.
    """
    words = [
        word.title() if word.isupper() and len(word) >= shortest else word
        for word in text.split(" ")
    ]
    return " ".join(words)


def _post_code(value: object) -> str:
    """Return the post code as five digits (the source sends a number), "" if it is none."""
    text = str(value) if isinstance(value, int) and not isinstance(value, bool) else value
    if not isinstance(text, str) or not POST_CODE.fullmatch(text):
        return ""
    return text.zfill(POST_CODE_DIGITS)

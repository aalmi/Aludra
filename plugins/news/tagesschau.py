"""Reads news from the JSON interface of tagesschau.de (private use, 60 requests per hour)."""

from __future__ import annotations

from typing import Any

from frame_kit import net

from . import items, pictures
from .feeds import REQUEST_TIMEOUT_S

TITLE_LENGTH = 160
TOPLINE_LENGTH = 80
TEXT_LENGTH = 400
CREDIT_LENGTH = 60
SMALL_VARIANTS = ("16x9-640", "16x9-512", "16x9-384")  # for the card
LARGE_VARIANTS = ("16x9-1280", "16x9-960")  # for the large view
FINANCE_PATH = "/wirtschaft/finanzen/"

Item = dict[str, Any]


def read(url: str, order: str | None, limit_bytes: int) -> list[Item]:
    """Return the usable news of one page of the interface in the order asked for.

    `breaking_first`: breaking news moved to the front (home page). `finance_first`: market and
    finance reports first (section Wirtschaft). Otherwise in the order of the answer.
    """
    answer = net.get_json(url, limit_bytes=limit_bytes, timeout_s=REQUEST_TIMEOUT_S)
    news = answer.get("news") if isinstance(answer, dict) else None
    if not isinstance(news, list):
        raise ValueError("answer without a list of news")
    found = [item for item in (_item(entry) for entry in news) if item is not None]
    if order == "breaking_first":
        return sorted(found, key=lambda item: not item["breaking"])
    if order == "finance_first":
        return sorted(found, key=lambda item: FINANCE_PATH not in (item["url"] or ""))
    return found


def _item(entry: object) -> Item | None:
    """Return the item for one entry, or None if it has no title or no picture."""
    if not isinstance(entry, dict):
        return None
    teaser = entry.get("teaserImage")
    if not isinstance(teaser, dict):
        return None
    variants = teaser.get("imageVariants")
    small = _first_variant(variants, SMALL_VARIANTS)
    title = _text(entry.get("title"), TITLE_LENGTH)
    if not title or not isinstance(small, str) or not pictures.is_address(small):
        return None
    large = _first_variant(variants, LARGE_VARIANTS)
    return items.make(
        title,
        _text(entry.get("firstSentence"), TEXT_LENGTH),
        topline=_text(entry.get("topline"), TOPLINE_LENGTH),
        credit=_text(teaser.get("copyright"), CREDIT_LENGTH),
        breaking=entry.get("breakingNews") is True,
        pictures=(small, large if isinstance(large, str) and pictures.is_address(large) else small),
        url=items.link(entry.get("shareURL")),
        published=items.moment(entry.get("date"), iso=True),
    )


def _first_variant(variants: object, names: tuple[str, ...]) -> object:
    """Return the address of the first of the named picture sizes that the entry offers."""
    if not isinstance(variants, dict):
        return None
    return next((variants[name] for name in names if variants.get(name)), None)


def _text(value: object, length: int) -> str | None:
    """Return a text without surrounding blanks, cut to `length`. None if there is none."""
    if not isinstance(value, str):
        return None
    return items.cut(value.strip(), length) or None

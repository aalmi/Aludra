"""Reads RSS and Atom feeds into the same items as the news of tagesschau.de."""

from __future__ import annotations

import html
import re
from typing import Any
from xml.etree import ElementTree

from frame_kit import net

from . import items
from . import pictures as pictures_module

# The service ends a run after 30 s. Sources are asked in its first 12 s (source.py). A request
# that gives up after 12 s leaves the rest for the start of Python and the answer. Pictures have
# less (pictures.TIMEOUT_S): they may be missing, the news not.
REQUEST_TIMEOUT_S = 12
TITLE_LENGTH = 200
TEXT_LENGTH = 400
ATOM = "{http://www.w3.org/2005/Atom}"
DUBLIN_CORE = "{http://purl.org/dc/elements/1.1/}"
# What of the text of an entry is read at all: plenty for 400 characters once the markup is
# gone, and a broken or hostile feed of 3 MB costs no more than a good one.
RAW_TEXT_LENGTH = 20_000
ENTRIES_MAX = 100
# Neither pattern looks past the next "<": a text of many "<" without ">" is read once, not
# once for every "<" in it.
TAG = re.compile(r"<[^<>]*>")
# In a title only what HTML knows as markup goes: "std::vector<int>" and "a <b> c" are told
# apart by the name. The text of an entry is HTML throughout and loses every tag.
TITLE_TAGS = "a|abbr|b|bdi|bdo|big|br|cite|code|del|em|font|i|img|ins|kbd|mark|p|q|s|small"
TITLE_TAGS += "|span|strike|strong|sub|sup|time|tt|u|wbr"
TITLE_TAG = re.compile(rf"</?(?:{TITLE_TAGS})(?:[\s/][^<>]*)?>", re.IGNORECASE)
PICTURE_IN_TEXT = re.compile(r"<img[^<>]*?\ssrc=[\"']([^\"'<>]+)")
BBC_WIDTH = re.compile(r"/ws/\d+/")
HEISE_WIDTH = re.compile(r"/geometry/\d+/")
# What may stand in front of the root element besides a document type definition: blanks, the
# XML declaration, processing instructions and comments.
PROLOG_PART = re.compile(rb"\s*(?:<\?.*?\?>|<!--.*?-->)", re.DOTALL)
DOCTYPE = re.compile(rb"\s*<!DOCTYPE", re.IGNORECASE)
BYTE_ORDER_MARK = b"\xef\xbb\xbf"

Item = dict[str, Any]


def read(url: str, *, pictures: bool, limit_bytes: int) -> list[Item]:
    """Return the entries of a feed that have a title, and a picture where `pictures` is true.

    Of a source whose terms do not allow its pictures no picture address is read at all.
    """
    root = parse(net.get_bytes(url, limit_bytes=limit_bytes, timeout_s=REQUEST_TIMEOUT_S))
    return items_of(root, pictures=pictures)


def items_of(root: ElementTree.Element, *, pictures: bool) -> list[Item]:
    """Return the entries of a parsed feed that have a title (and a picture where asked)."""
    entries = (list(root.iter("item")) + list(root.iter(ATOM + "entry")))[:ENTRIES_MAX]
    found = (_item(entry, pictures) for entry in entries)
    return [item for item in found if item is not None]


def parse(document: bytes) -> ElementTree.Element:
    """Parse a feed. Refuse one with a document type definition."""
    # Without a DTD there are no entities that multiply while reading ("billion laughs") and
    # none that point to files. NUL bytes: UTF-16 and UTF-32, where "<!DOCTYPE" is spelled in
    # other bytes. Feeds need neither. A definition can only stand in front of the root element.
    # "<!DOCTYPE" further on is text (an HTML page quoted in CDATA) or makes the parser fail.
    if _has_doctype(document) or b"\x00" in document:
        raise ValueError("feed with a document type definition")
    return ElementTree.fromstring(document)  # noqa: S314 - DTD excluded above, ElementTree never loads foreign files


def _has_doctype(document: bytes) -> bool:
    """Tell whether the prolog of a document holds a document type definition."""
    position = len(BYTE_ORDER_MARK) if document.startswith(BYTE_ORDER_MARK) else 0
    while part := PROLOG_PART.match(document, position):
        position = part.end()
    return DOCTYPE.match(document, position) is not None


def _item(entry: ElementTree.Element, pictures: bool) -> Item | None:
    """Return the item for one entry of a feed, or None without title (or without picture)."""
    raw_title = entry.findtext("title") or entry.findtext(ATOM + "title") or ""
    title = plain_text(raw_title, TITLE_TAG)
    raw_text = (entry.findtext("description") or entry.findtext(ATOM + "summary") or "")[
        :RAW_TEXT_LENGTH
    ]
    found: tuple[str | None, str | None] = (None, None)
    if pictures:
        content = (entry.findtext(ATOM + "content") or "")[:RAW_TEXT_LENGTH]
        small, large = _sizes(_attached_picture(entry) or _picture_in_text(content + raw_text))
        if not (pictures_module.is_address(small) and pictures_module.is_address(large)):
            return None
        found = (small, large)
    if not title:
        return None
    text = items.cut(plain_text(raw_text), TEXT_LENGTH) or None
    return items.make(
        items.cut(title, TITLE_LENGTH),
        text,
        pictures=found,
        url=_link(entry),
        published=_published(entry),
    )


def _published(entry: ElementTree.Element) -> int | None:
    """Return when an entry was published: `pubDate` of RSS, `published` or `updated` of Atom."""
    rss = items.moment(entry.findtext("pubDate"), iso=False)
    if rss is not None:
        return rss
    for name in (ATOM + "published", ATOM + "updated", DUBLIN_CORE + "date"):
        written = items.moment(entry.findtext(name), iso=True)
        if written is not None:
            return written
    return None


def _link(entry: ElementTree.Element) -> str | None:
    """Return the address of the article: `link` of RSS, `link href` of Atom."""
    for child in entry:
        if child.tag == "link" and child.text:
            return items.link(child.text)
        is_atom = child.tag == ATOM + "link" and child.get("rel", "alternate") == "alternate"
        if is_atom and child.get("href"):
            return items.link(child.get("href"))
    return None


def plain_text(raw: str, markup: re.Pattern[str] = TAG) -> str:
    """Return the text of a feed field without markup, entities and runs of blanks.

    `markup`: what counts as a tag and is taken out.
    """
    # Feeds escape HTML inside their fields. The title of some is HTML just as the text is.
    return " ".join(html.unescape(markup.sub(" ", raw[:RAW_TEXT_LENGTH])).split())


def _attached_picture(entry: ElementTree.Element) -> str:
    """Return the address of the picture attached to an entry (thumbnail, media, enclosure)."""
    for child in entry:
        is_media = child.tag.endswith("}content") or child.tag == "enclosure"
        if (child.tag.endswith("}thumbnail") or is_media) and _may_be_picture(child):
            address = child.get("url")
            if address:
                return address
    return ""


def _may_be_picture(attachment: ElementTree.Element) -> bool:
    """Tell whether an attachment may be a picture: not one that says it is sound or film."""
    # A podcast or a video attached to an entry could never be stored. Taken for the picture
    # it would leave every run incomplete and be downloaded again and again.
    kind = attachment.get("type") or ""
    medium = attachment.get("medium") or ""
    return (not kind or kind.startswith("image/")) and medium in ("", "image")


def _picture_in_text(text: str) -> str:
    """Return the address of the first picture in the HTML text of an entry."""
    # Some feeds (heise) deliver the picture only inside the text of the entry.
    found = PICTURE_IN_TEXT.search(text)
    return html.unescape(found.group(1)) if found else ""


def _sizes(picture: str) -> tuple[str, str]:
    """Return the addresses of the picture for the card and for the large view."""
    # BBC and heise name only a small preview in the feed. The same address serves larger ones.
    if "ichef.bbci.co.uk" in picture:
        return BBC_WIDTH.sub("/ws/640/", picture), BBC_WIDTH.sub("/ws/1024/", picture)
    if "heise.de/scale/geometry/" in picture:
        return (
            HEISE_WIDTH.sub("/geometry/640/", picture),
            HEISE_WIDTH.sub("/geometry/1024/", picture),
        )
    return picture, picture

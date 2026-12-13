"""What the frame is made of and where its data come from: `GET /api/v2/about`.

The licences of the shipped parts and the sources the core itself asks stand in one file per
language (`frame_service/about/<language>.json`, the short form of THIRD-PARTY.md and
docs/data-sources.md). The sources of the plugins come from their descriptions (`credits`), and so
does what they bring along (`licenses`: a map, a table): a plugin that is added or removed
changes the answer without a change in here. Both surfaces show the answer as it is, so they
cannot say different things.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..languages import localized
from ..server.http import Request, Route, route

FALLBACK_LANGUAGE = "de"
SEPARATOR = " · "

Credits = Sequence[Mapping[str, Any]]


def _address(url: str) -> str:
    """Return an address the way it is printed: without the protocol and a slash at the end."""
    return url.removeprefix("https://").rstrip("/")


def _plugin_rows(plugins: Sequence[tuple[str, Credits]], language: str) -> list[dict[str, Any]]:
    """Return a row per source a plugin names: the source, then what it delivers to whom."""
    rows = []
    for name, sources in plugins:
        for credit in sources:
            what = f"{name}: {localized(credit['what'], language)}"
            parts = [what, credit["licence"], _address(credit["url"])]
            text = SEPARATOR.join(part for part in parts if part)
            rows.append({"title": credit["source"], "text": text, "url": credit["url"] or None})
    return rows


def _bundled_rows(bundled: Credits, language: str) -> list[dict[str, Any]]:
    """Return a row per picture or data set a plugin brings along: what it is, then whose."""
    rows = []
    for work in bundled:
        parts = [work["source"], work["licence"], _address(work["url"])]
        text = SEPARATOR.join(part for part in parts if part)
        title = localized(work["what"], language)
        rows.append({"title": title, "text": text, "url": work["url"] or None})
    return rows


def _rows(rows: Sequence[Mapping[str, Any]], bundled: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the rows of a group of the file. `{"bundled": true}` in it stands for `bundled`."""
    shown: list[dict[str, Any]] = []
    for row in rows:
        if row.get("bundled") is True:
            shown += bundled
        else:
            shown.append(
                {"title": row["title"], "text": row["text"], "url": row.get("url") or None}
            )
    return shown


def read_texts(directory: Path, language: str) -> dict[str, Any]:
    """Return the file of a language, the German one where that language has none."""
    path = directory / f"{language}.json"
    if not path.is_file():
        path = directory / f"{FALLBACK_LANGUAGE}.json"
    content: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return content


def build(
    texts: Mapping[str, Any],
    plugins: Sequence[tuple[str, Credits]],
    language: str,
    bundled: Credits = (),
) -> Any:
    """Return the page: `{"groups": [{"title", "rows": [{"title", "text", "url"}], "note"}]}`.

    `plugins` are (name, credits) in the order of the user. Plugins without credits add nothing.
    `bundled` is what the plugins bring along (`licenses`). It stands where the file says.
    """
    brought = _bundled_rows(bundled, language)
    groups = [
        {
            "title": group["title"],
            "rows": _rows(group["rows"], brought),
            "note": group.get("note", ""),
        }
        for group in texts["groups"]
    ]
    rows = _plugin_rows(plugins, language)
    if rows:
        heading = texts["plugins"]
        groups.append({"title": heading["title"], "rows": rows, "note": heading.get("note", "")})
    return {"groups": groups}


def get_about(request: Request) -> None:
    """GET /api/v2/about: licences of the parts and sources of the data, for a page "Über"."""
    app = request.app
    language = app.settings.core()["language"]
    manifests = [view.entry.manifest for view in app.plugins.views() if view.entry.manifest]
    plugins = [(localized(manifest.name, language), manifest.credits) for manifest in manifests]
    bundled = [work for manifest in manifests for work in manifest.licenses]
    request.send_json(build(read_texts(app.paths.about, language), plugins, language, bundled))


ROUTES: list[Route] = [route("GET", r"/api/v2/about", get_about)]

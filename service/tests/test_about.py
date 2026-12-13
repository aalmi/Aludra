"""`GET /api/v2/about`: the licences of the parts and the sources of the data, for both surfaces."""

from __future__ import annotations

import json
import unittest
from typing import Any, ClassVar

from service.frame_service.api_v2 import about
from service.frame_service.paths import PACKAGE
from service.frame_service.plugins.manifest import load_manifest
from service.tests.api_support import ApiCase

TEXTS = PACKAGE / "about"
REPO = PACKAGE.parents[1]
CREDIT = {
    "what": {"de": "Gezeiten", "en": "Tides"},
    "source": "Pegel Nord",
    "licence": "CC0",
    "url": "",
}
LINKED = {**CREDIT, "source": "Hafenamt", "licence": "", "url": "https://hafen.example.org/daten/"}
# What the terms of a part or a source ask to be said (THIRD-PARTY.md, docs/data-sources.md).
MUST_BE_NAMED = (
    "GNU General Public License, Version 3 oder später",
    "ohne Gewährleistung",
    "gnu.org/licenses/gpl-3.0.html",
    "Qt",
    "GNU Lesser General Public License, Version 3",
    "SIL Open Font License 1.1",
    "© 2014 Vladimir Agafonkin, BSD-2-Clause-Lizenz",
    "NASA's Scientific Visualization Studio",
    "keine freie Software",
    "© OpenStreetMap-Mitwirkende",
    "openstreetmap.org/copyright",
    "GeoNames",
    "CC BY 4.0",
)


def rows_of(page: dict[str, Any], title: str) -> list[dict[str, Any]]:
    """Return the rows of the group with this title."""
    rows: list[dict[str, Any]] = next(g["rows"] for g in page["groups"] if g["title"] == title)
    return rows


class TextsTest(unittest.TestCase):
    """The file of the texts says what has to be said, in the shape the surfaces expect."""

    def test_german_file_names_every_part_and_source_of_the_core(self) -> None:
        # The moon map is named by the plugin that brings it along (`licenses` of plugins/sky).
        brought = load_manifest(REPO / "plugins" / "sky").licenses
        page = about.build(about.read_texts(TEXTS, "de"), [], "de", brought)
        self.assertEqual(
            [group["title"] for group in page["groups"]], ["Software", "Daten des Geräts"]
        )
        said = json.dumps(page, ensure_ascii=False)
        for words in MUST_BE_NAMED:
            self.assertIn(words, said)
        for group in page["groups"]:
            self.assertEqual(set(group), {"title", "rows", "note"})
            for row in group["rows"]:
                self.assertEqual(set(row), {"title", "text", "url"})
                self.assertTrue(row["title"] and row["text"], row)
                self.assertTrue(row["url"] is None or row["url"].startswith("https://"), row)

    def test_a_printed_address_stands_wherever_there_is_a_link(self) -> None:
        # The tablet cannot open a link: the address has to be readable in the text itself.
        page = about.build(about.read_texts(TEXTS, "de"), [("Probe", [LINKED])], "de")
        for group in page["groups"]:
            for row in group["rows"]:
                if row["url"]:
                    self.assertIn(about._address(row["url"]).removeprefix("www."), row["text"])

    def test_language_without_a_file_gets_the_german_texts(self) -> None:
        self.assertEqual(about.read_texts(TEXTS, "xx"), about.read_texts(TEXTS, "de"))


class PluginRowsTest(unittest.TestCase):
    """The sources of the plugins come from their descriptions."""

    def build(self, *plugins: tuple[str, list[dict[str, Any]]], language: str = "de") -> Any:
        return about.build(about.read_texts(TEXTS, "de"), list(plugins), language)

    def test_a_row_per_source_in_the_order_of_the_plugins(self) -> None:
        page = self.build(("Gezeiten", [CREDIT, LINKED]), ("Uhr", []), ("Zweites", [CREDIT]))
        self.assertEqual(
            rows_of(page, "Daten der Widgets"),
            [
                {"title": "Pegel Nord", "text": "Gezeiten: Gezeiten · CC0", "url": None},
                {
                    "title": "Hafenamt",
                    "text": "Gezeiten: Gezeiten · hafen.example.org/daten",
                    "url": "https://hafen.example.org/daten/",
                },
                {"title": "Pegel Nord", "text": "Zweites: Gezeiten · CC0", "url": None},
            ],
        )

    def test_without_sources_of_plugins_there_is_no_such_group(self) -> None:
        titles = [group["title"] for group in self.build(("Uhr", []))["groups"]]
        self.assertNotIn("Daten der Widgets", titles)

    def test_what_is_delivered_is_said_in_the_language_of_the_frame(self) -> None:
        row = rows_of(self.build(("Tides", [CREDIT]), language="en"), "Daten der Widgets")[0]
        self.assertEqual(row["text"], "Tides: Tides · CC0")
        only_german = {**CREDIT, "what": {"de": "Gezeiten"}}
        row = rows_of(self.build(("Tides", [only_german]), language="en"), "Daten der Widgets")[0]
        self.assertEqual(row["text"], "Tides: Gezeiten · CC0")


class BroughtAlong(unittest.TestCase):
    """What plugins bring along (`licenses`) stands where the file of the texts says."""

    MAP: ClassVar[dict[str, Any]] = {
        "file": "assets/map.jpg",
        "what": {"de": "Seekarte", "en": "Chart"},
        "source": "Example Institute",
        "licence": "CC BY 4.0",
        "url": "https://example.org/map/",
    }

    def software(self, bundled: list[dict[str, Any]], language: str = "de") -> list[dict[str, Any]]:
        page = about.build(about.read_texts(TEXTS, "de"), [], language, bundled)
        return rows_of(page, "Software")

    def test_a_row_per_work_between_the_parts_of_the_software(self) -> None:
        rows = self.software([self.MAP, {**self.MAP, "licence": "", "url": ""}])
        titles = [row["title"] for row in rows]
        place = titles.index("Seekarte")
        self.assertEqual(
            titles[place - 1 : place + 3][::3], ["Inter und Noto Sans Arabic", "Debian GNU/Linux"]
        )
        first, second = rows[place], rows[place + 1]
        self.assertEqual(first["text"], "Example Institute · CC BY 4.0 · example.org/map")
        self.assertEqual(first["url"], "https://example.org/map/")
        self.assertEqual((second["text"], second["url"]), ("Example Institute", None))
        self.assertEqual(self.software([self.MAP], "en")[place]["title"], "Chart")

    def test_nothing_brought_along_leaves_no_trace(self) -> None:
        rows = self.software([])
        self.assertTrue(all(set(row) == {"title", "text", "url"} for row in rows))
        self.assertNotIn("Mondkarte", [row["title"] for row in rows])

    def test_the_moon_map_comes_from_the_description_of_its_plugin(self) -> None:
        sky = load_manifest(REPO / "plugins" / "sky")
        row = next(row for row in self.software(list(sky.licenses)) if row["title"] == "Mondkarte")
        self.assertEqual(
            row["text"], "NASA's Scientific Visualization Studio · svs.gsfc.nasa.gov/4720"
        )


class RouteTest(ApiCase):
    """The service answers with the texts and the sources of the plugins it knows."""

    def test_page_of_the_running_service(self) -> None:
        status, page, _ = self.get("/api/v2/about")
        self.assertEqual(status, 200)
        titles = [group["title"] for group in page["groups"]]
        self.assertEqual(titles, ["Software", "Daten des Geräts", "Daten der Widgets"])
        sources = {row["title"]: row for row in rows_of(page, "Daten der Widgets")}
        weather = sources["Open-Meteo.com"]
        self.assertEqual(weather["text"], "Wetter: Vorhersage · CC BY 4.0 · open-meteo.com")
        self.assertEqual(weather["url"], "https://open-meteo.com/")
        self.assertIn("tagesschau.de", sources)
        self.assertIn("heise online", sources)
        self.assertIn("Mondkarte", [row["title"] for row in rows_of(page, "Software")])

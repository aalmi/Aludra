"""Tests of `search` of the plugin `waste`: matching and the lists kept in files."""

from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from frame_kit import net

from plugins.waste import directory, source
from plugins.waste.tests.fake import BASE, DAY_S, NOW, WasteTest


class Search(WasteTest):
    """The search for the settings `town` and `street`."""

    def test_towns(self) -> None:
        self.assertEqual(
            self.search("town", "muster"),
            {
                "results": [
                    {"value": "101", "label": "Musterstadt"},
                    {"value": "103", "label": "Neu Musterstadt"},
                ]
            },
        )
        self.assertEqual(self.fake.requests, [(BASE + "/orte", 2_000_000)])

    def test_streets_beginning_first_then_containing(self) -> None:
        self.assertEqual(
            self.search("street", "MARKT")["results"],
            [
                {"value": "1013", "label": "Marktstraße"},
                {"value": "1016", "label": "Alter Markt"},
                {"value": "1003", "label": "Am Markt"},
            ],
        )
        self.assertEqual(self.fake.urls(), [BASE + "/orte/101/strassen"])
        self.assertEqual(self.labels("street", "strasse")[:2], ["Bahnhofstraße", "Dorfstraße"])
        self.assertEqual(self.labels("street", "nothing like it"), [])

    def test_at_most_twelve_results_in_alphabetical_order(self) -> None:
        labels = self.labels("street", "")
        self.assertEqual(len(labels), 12)
        self.assertEqual(labels[:3], ["Ahornweg", "Alter Markt", "Am Markt"])
        self.assertEqual(labels, sorted(labels, key=str.casefold))

    def test_odd_entries_are_left_out(self) -> None:
        self.fake.answers["/orte"] = [
            {"id": 1, "name": "  Musterstadt "},
            {"id": "2", "name": "z" * 999},
            {"id": "1/2", "name": "Slash"},
            {"id": True, "name": "Bool"},
            {"id": 3, "name": " "},
            {"id": 4},
            {"name": "No id"},
            None,
        ]
        self.assertEqual(
            self.search("town", "")["results"],
            [{"value": "1", "label": "Musterstadt"}, {"value": "2", "label": "z" * 200}],
        )

    def test_unknown_key_or_query(self) -> None:
        with self.assertRaisesRegex(ValueError, "no search for setting 'provider'"):
            self.search("provider", "x")
        with self.assertRaises(ValueError):
            source.search({**self.request(), "key": "town", "query": None})

    def test_failing_source(self) -> None:
        self.fake.answers["/strassen"] = net.FetchError("no network", offline=True)
        with self.assertRaises(net.FetchError):
            self.search("street", "a")
        self.assertEqual(list(self.files_dir.iterdir()), [])


class SearchCache(WasteTest):
    """The lists are kept in `files_dir` for a day."""

    def cache_files(self) -> list[str]:
        return sorted(path.name for path in self.files_dir.iterdir())

    def test_typing_fetches_the_list_once(self) -> None:
        self.assertEqual(self.labels("street", "m")[:2], ["Marktstraße", "Musterstraße"])
        self.assertEqual(self.labels("street", "mu"), ["Musterstraße"])
        self.assertEqual(self.labels("street", "mus"), ["Musterstraße"])
        self.assertEqual(len(self.fake.requests), 1)
        (name,) = self.cache_files()
        self.assertRegex(name, r"^streets-[0-9a-f]{12}-101\.json$")
        document = json.loads((self.files_dir / name).read_text(encoding="utf-8"))
        self.assertEqual(document["fetched"], NOW)
        self.assertEqual(len(document["entries"]), 16)

    def test_fetched_again_after_a_day(self) -> None:
        self.search("street", "")
        self.now += DAY_S - 1
        self.search("street", "")
        self.assertEqual(len(self.fake.requests), 1)
        self.now += 1
        self.fake.answers["/strassen"] = [{"id": 1, "name": "Neue Straße"}]
        self.assertEqual(self.labels("street", ""), ["Neue Straße"])
        self.assertEqual(len(self.fake.requests), 2)

    def test_one_file_per_calendar_and_town(self) -> None:
        self.search("street", "")
        self.search("street", "", town={"value": "102", "label": "Beispielhausen"})
        self.search("street", "", provider="other")
        self.search("town", "")
        self.assertEqual(len(self.fake.requests), 4)
        names = self.cache_files()
        self.assertEqual(len(names), 4)
        self.assertEqual([name.split("-")[0] for name in names], ["streets"] * 3 + ["towns"])
        for name in names:
            self.assertRegex(name, r"^[A-Za-z0-9._-]{1,100}$")

    def test_unreadable_cache_is_fetched_again(self) -> None:
        self.search("street", "")
        (name,) = self.cache_files()
        odd_contents = (
            "<html>",
            "[]",
            '{"fetched": "now", "entries": []}',
            json.dumps({"fetched": NOW, "entries": [{"value": "1/2", "label": "x"}]}),
            json.dumps({"fetched": NOW, "entries": [{"value": "1"}]}),
            json.dumps({"fetched": NOW + DAY_S, "entries": [{"value": "1", "label": "x"}]}),
            json.dumps({"fetched": NOW, "entries": []}),
        )
        for count, content in enumerate(odd_contents, start=2):
            (self.files_dir / name).write_text(content, encoding="utf-8")
            self.assertEqual(len(self.labels("street", "")), 12)
            self.assertEqual(len(self.fake.requests), count)
        (self.files_dir / name).write_bytes(b"\xff\xfe\x00")
        self.assertEqual(len(self.labels("street", "")), 12)

    def test_empty_list_is_not_kept(self) -> None:
        self.fake.answers["/strassen"] = []
        self.assertEqual(self.search("street", ""), {"results": []})
        self.assertEqual(self.search("street", ""), {"results": []})
        self.assertEqual(len(self.fake.requests), 2)
        self.assertEqual(self.cache_files(), [])

    def test_expired_files_are_cleared_away(self) -> None:
        old = NOW - DAY_S
        for name in ("streets-0123456789ab-7.json", "towns-0123456789ab.json.99.tmp", "other.json"):
            (self.files_dir / name).write_text("{}", encoding="utf-8")
            os.utime(self.files_dir / name, (old, old))
        (self.files_dir / "streets-fresh.json").write_text("{}", encoding="utf-8")
        os.utime(self.files_dir / "streets-fresh.json", (NOW - 60, NOW - 60))
        self.search("town", "")
        names = self.cache_files()
        self.assertEqual(len(names), 3)
        self.assertEqual(names[:2], ["other.json", "streets-fresh.json"])

    def test_cache_that_cannot_be_written_does_not_stop_the_search(self) -> None:
        output = io.StringIO()
        full_disk = mock.patch.object(Path, "replace", side_effect=OSError("disk full"))
        with full_disk, redirect_stdout(output):
            labels = self.labels("street", "mus")
        self.assertEqual(labels, ["Musterstraße"])
        self.assertIn("waste: list not cached", output.getvalue())
        self.assertIn("disk full", output.getvalue())
        self.assertEqual(self.cache_files(), [])

    def test_written_through_a_temporary_file(self) -> None:
        replaced: list[tuple[str, str]] = []
        real_replace = Path.replace

        def note(path: Path, target: Path) -> Path:
            replaced.append((path.name, target.name))
            json.loads(path.read_text(encoding="utf-8"))
            return real_replace(path, target)

        with mock.patch.object(Path, "replace", note):
            self.search("town", "")
        ((temporary, final),) = replaced
        self.assertEqual(temporary, f"{final}.{os.getpid()}.tmp")
        self.assertEqual(self.cache_files(), [final])


class Matching(unittest.TestCase):
    """The order of the results, without a source."""

    def test_case_and_sharp_s_do_not_matter(self) -> None:
        entries = [{"value": "1", "label": "Große Gasse"}, {"value": "2", "label": "GROSSMARKT"}]
        found = directory.matching(entries, "gross")
        self.assertEqual([entry["value"] for entry in found], ["1", "2"])


if __name__ == "__main__":
    unittest.main()

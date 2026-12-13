"""The check of one plugin (`./check-plugin`): what it accepts and what it finds.

Every plugin in `plugins/` has to pass it, without being named anywhere.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

from display.tests import mock_views
from service.tests.plugin_support import HEALTHY, write_plugin
from tests.lib import plugin_check
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

PLUGINS = sorted(path for path in (REPO / "plugins").iterdir() if path.is_dir())
# A data part that reaches for a host. `declared` decides whether plugin.json names it.
ASKING = """
    import socket

    def fetch(request):
        socket.getaddrinfo("source.example.org", 443)
        return {"data": {"value": 1}}
"""


class EveryPlugin(unittest.TestCase):
    """Whatever lies in `plugins/` holds up. A new folder is checked without an entry here."""

    def test_there_are_plugins(self) -> None:
        self.assertGreaterEqual(len(PLUGINS), 7)

    def test_description_and_files_hold_up(self) -> None:
        for directory in PLUGINS:
            with self.subTest(plugin=directory.name):
                manifest, findings = plugin_check.check_description(directory)
                self.assertIsNotNone(manifest)
                self.assertFalse(findings.failed, findings.lines)

    def test_data_part_runs_in_the_starter_and_asks_no_source(self) -> None:
        for directory in PLUGINS:
            with self.subTest(plugin=directory.name):
                manifest, _ = plugin_check.check_description(directory)
                assert manifest is not None  # noqa: S101 - checked by the test above
                findings = plugin_check.check_data_part(directory, manifest)
                self.assertFalse(findings.failed, findings.lines)

    def test_views_and_example_data_are_found_for_all_of_them(self) -> None:
        found = mock_views.all_views()
        self.assertEqual(found["faults"], [])
        with_views = {view["plugin"] for view in found["views"]}
        self.assertEqual(with_views, {directory.name for directory in PLUGINS})
        for directory in PLUGINS:
            has_source = (directory / "source.py").is_file()
            self.assertEqual(mock_views.read_data(directory) is not None, has_source, directory)


class Faults(unittest.TestCase):
    """What the check says about a plugin that is not in order."""

    def plugin(self, source: str | None = HEALTHY, **changes: Any) -> Path:
        directory = write_plugin(temp_dir(self), "sample", source, **changes)
        for name in ("Card.qml", "README.md", "tests/tst_sample.qml", "tests/test_source.py"):
            (directory / name).parent.mkdir(exist_ok=True)
            (directory / name).write_text("", encoding="utf-8")
        self.write(directory, "tests/data/example.json", {"value": 1})
        return directory

    def write(self, directory: Path, name: str, content: Any) -> None:
        (directory / name).parent.mkdir(parents=True, exist_ok=True)
        (directory / name).write_text(json.dumps(content), encoding="utf-8")

    def faults(self, directory: Path) -> str:
        _, findings = plugin_check.check_description(directory)
        return "\n".join(line for line in findings.lines if "FAULT" in line)

    def test_complete_plugin_passes(self) -> None:
        directory = self.plugin()
        manifest, findings = plugin_check.check_description(directory)
        self.assertFalse(findings.failed, findings.lines)
        assert manifest is not None  # noqa: S101 - the description holds up
        data = plugin_check.check_data_part(directory, manifest)
        self.assertFalse(data.failed, data.lines)
        self.assertIn("fetch answers data with value", "\n".join(data.lines))

    def test_invalid_description_ends_the_check(self) -> None:
        directory = self.plugin(api=99)
        manifest, findings = plugin_check.check_description(directory)
        self.assertIsNone(manifest)
        self.assertIn("plugin.json: plugin interface 99 is not supported", findings.lines[0])

    def test_missing_files_are_named(self) -> None:
        directory = self.plugin(detail=True)
        for name in ("Card.qml", "README.md", "tests/data/example.json", "tests/tst_sample.qml"):
            (directory / name).unlink()
        (directory / "tests/test_source.py").unlink()
        said = self.faults(directory)
        for name in ("Card.qml", "README.md", "Detail.qml", "tests/data/example.json"):
            self.assertIn(f"{name} is missing", said)
        self.assertIn("tests/test_*.py is missing", said)
        self.assertIn("tests/tst_*.qml is missing", said)

    def test_large_view_without_the_promise_and_texts_without_german(self) -> None:
        settings = [{"key": "unit", "type": "choice", "label": {"en": "Unit"}, "options": ["c"]}]
        directory = self.plugin(name={"en": "Sample"}, settings=settings)
        (directory / "Detail.qml").write_text("", encoding="utf-8")
        said = self.faults(directory)
        self.assertIn('Detail.qml is there but plugin.json does not say "detail": true', said)
        self.assertIn("name has no text for 'de'", said)
        self.assertIn("label of setting unit has no text for 'de'", said)

    def test_texts_inside_a_list_need_german_and_the_summary_names_the_kinds(self) -> None:
        kinds = [{"value": "a", "label": {"en": "A"}}, {"value": "b", "label": {"de": "B"}}]
        fields = [
            {"key": "name", "type": "text", "label": {"en": "Name"}},
            {"key": "day", "type": "date", "year": False, "label": {"de": "Tag"}},
            {"key": "kind", "type": "choice", "label": {"de": "Art"}, "options": kinds},
        ]
        own = {"key": "own", "type": "list", "max": 3, "label": {"de": "Eigene"}, "fields": fields}
        start = {"key": "start", "type": "date", "label": {"de": "Beginn"}}
        directory = self.plugin(settings=[own, start])
        _, findings = plugin_check.check_description(directory)
        said = "\n".join(findings.lines)
        self.assertIn("label of field name of setting own has no text for 'de'", said)
        self.assertIn("option a of field kind of setting own has no text for 'de'", said)
        self.assertNotIn("field day", said)
        self.assertIn("settings: list (text, date without year, choice), date", said)

    def test_plugin_that_asks_hosts_names_its_sources(self) -> None:
        asking = self.plugin(network=["source.example.org"])
        self.assertIn("`credits` is missing", self.faults(asking))
        credit = {"what": {"en": "Tides"}, "source": "Pegel Nord"}
        named = self.plugin(network=["source.example.org"], credits=[credit])
        self.assertEqual(
            self.faults(named).strip(), "FAULT: credit of Pegel Nord has no text for 'de'"
        )
        credit["what"] = {"de": "Gezeiten"}
        self.assertEqual(self.faults(self.plugin(network=["a.example.org"], credits=[credit])), "")
        self.assertEqual(self.faults(self.plugin(network=[])), "", "nothing asked, nothing to name")

    def test_large_files_are_noted_and_a_folder_over_16_mb_is_refused(self) -> None:
        directory = self.plugin(licenses=[self.license("assets")])
        (directory / "assets").mkdir()
        with (directory / "assets/map.jpg").open("wb") as picture:
            picture.truncate(3 * 2**20)
        with (directory / "tests/recording.bin").open("wb") as recording:
            recording.truncate(20 * 2**20)  # tests do not go onto the device
        _, findings = plugin_check.check_description(directory)
        self.assertFalse(findings.failed, findings.lines)
        self.assertIn("note: assets/map.jpg has 3072 kB", "\n".join(findings.lines))
        with (directory / "assets/second.jpg").open("wb") as picture:
            picture.truncate(14 * 2**20)
        self.assertIn("the folder without tests has 17408 kB", self.faults(directory))

    def test_unusable_views_are_told(self) -> None:
        directory = self.plugin()
        cases: tuple[tuple[Any, str], ...] = (
            ("{broken", "not valid JSON"),
            ({"views": [{"name": "Card"}]}, "needs a name of small letters"),
            ({"views": [{"name": "card", "colour": 1}]}, "unknown keys ['colour']"),
            ({"views": [{"name": "card", "data": "other"}]}, "tests/data/other.json, missing"),
            ({"views": [{"name": "card"}, {"name": "card"}]}, "names a view twice"),
            ({"settings": []}, "needs an object `settings`"),
        )
        for content, said in cases:
            text = content if isinstance(content, str) else json.dumps(content)
            (directory / "tests/views.json").write_text(text, encoding="utf-8")
            self.assertIn(said, self.faults(directory))

    def test_views_of_a_plugin(self) -> None:
        directory = self.plugin(detail=True)
        names = [view["tag"] for view in mock_views.views(directory)]
        self.assertEqual(names, ["sample-card", "sample-large", "sample-large-controls"])
        self.write(directory, "tests/data/empty.json", {})
        listed = [{"name": "none", "data": "empty", "open": True, "settings": {"a": 1}}]
        self.write(directory, "tests/views.json", {"settings": {"key": True}, "views": listed})
        (view,) = mock_views.views(directory)
        changes = {"enabled": True, "data_file": "empty", "settings": {"a": 1}}
        self.assertEqual(view["scenario"], {"plugins": {"sample": changes}, "state": {}})
        self.assertEqual((view["open"], view["controls"]), (True, False))
        self.assertEqual(mock_views.example_settings(directory), {"key": True})
        self.assertEqual(mock_views.read_data(directory, "empty"), {})
        self.assertIsNone(mock_views.read_data(directory, "../plugin"))

    def test_data_part_that_fails_or_disagrees_with_its_example(self) -> None:
        directory = self.plugin("def fetch(request):\n    return {'data': {'other': 1}}\n")
        manifest, _ = plugin_check.check_description(directory)
        assert manifest is not None  # noqa: S101 - the description holds up
        said = "\n".join(plugin_check.check_data_part(directory, manifest).lines)
        self.assertIn("disagree about the fields ['other', 'value']", said)
        (directory / "source.py").write_text("def fetch(request:\n", encoding="utf-8")
        findings = plugin_check.check_data_part(directory, manifest)
        self.assertTrue(findings.failed)
        self.assertIn("source.py cannot be loaded: SyntaxError", "\n".join(findings.lines))

    def test_without_online_no_host_is_reached_and_that_is_no_fault(self) -> None:
        directory = self.plugin(ASKING, network=["source.example.org"])
        manifest, _ = plugin_check.check_description(directory)
        assert manifest is not None  # noqa: S101 - the description holds up
        findings = plugin_check.check_data_part(directory, manifest)
        self.assertFalse(findings.failed, findings.lines)
        said = "\n".join(findings.lines)
        self.assertIn("failed cleanly without it", said)
        self.assertIn("hosts it wanted: source.example.org", said)

    def test_without_online_a_mistake_is_still_a_fault(self) -> None:
        mistakes = (
            "def fetch(request):\n    return {'data': {'value': request['settings']['typo']}}\n",
            "import socket\n\ndef fetch(request):\n"
            "    try:\n        socket.getaddrinfo('source.example.org', 443)\n"
            "    except OSError:\n        pass\n    return None + 1\n",
        )
        for code in mistakes:
            directory = self.plugin(code, network=["source.example.org"])
            manifest, _ = plugin_check.check_description(directory)
            assert manifest is not None  # noqa: S101 - the description holds up
            findings = plugin_check.check_data_part(directory, manifest)
            self.assertTrue(findings.failed, findings.lines)
            self.assertNotIn("failed cleanly", "\n".join(findings.lines))

    def test_request_of_the_plugin_is_used(self) -> None:
        echo = "def fetch(request):\n    return {'data': {'value': request['settings']['n']}}\n"
        settings = [{"key": "n", "type": "number", "default": 3}]
        directory = self.plugin(echo, settings=settings, uses=["place"])
        manifest, _ = plugin_check.check_description(directory)
        assert manifest is not None  # noqa: S101 - the description holds up
        findings = plugin_check.Findings()
        request = plugin_check.example_request(directory, manifest, findings)
        self.assertEqual(request["settings"], {"n": 3})
        self.assertEqual(request["context"]["place"]["name"], "Berlin")
        self.write(directory, "tests/request.json", {"settings": {"n": 8}, "kept": {"a": 1}})
        request = plugin_check.example_request(directory, manifest, findings)
        self.assertEqual((request["settings"], request["kept"]), ({"n": 8}, {"a": 1}))

    def test_data_part_gets_the_surroundings_the_service_gives_it(self) -> None:
        telling = (
            "import pathlib\n\ndef fetch(request):\n"
            "    beside = pathlib.Path(request['plugin_dir']) / 'plugin.json'\n"
            "    assert beside.is_file() and request['online'] is False, request\n"
            "    return {'data': {'value': request['allowed']}}\n"
        )
        directory = self.plugin(telling, uses=["place", "night", "photos"])
        manifest, _ = plugin_check.check_description(directory)
        assert manifest is not None  # noqa: S101 - the description holds up
        request = plugin_check.example_request(directory, manifest, plugin_check.Findings())
        self.assertEqual(sorted(request["context"]), ["night", "place"])
        self.assertEqual(request["allowed"], ["photos"])
        findings = plugin_check.check_data_part(directory, manifest)
        self.assertFalse(findings.failed, findings.lines)

    def picture(self, directory: Path, name: str, kilobytes: int) -> None:
        (directory / name).parent.mkdir(parents=True, exist_ok=True)
        with (directory / name).open("wb") as file:
            file.truncate(kilobytes * 1024)

    def license(self, file: str) -> dict[str, Any]:
        return {"file": file, "what": {"de": "Karte"}, "source": "Example Institute"}

    def test_large_file_that_is_no_code_needs_an_entry_under_licenses(self) -> None:
        directory = self.plugin()
        self.picture(directory, "assets/map.jpg", 101)
        said = self.faults(directory)
        self.assertIn("assets/map.jpg has 101 kB and no entry under `licenses`", said)
        for what in ("assets/map.jpg", "assets"):
            licensed = self.plugin(licenses=[self.license(what)])
            self.picture(licensed, "assets/map.jpg", 101)
            self.assertEqual(self.faults(licensed), "", what)

    def test_small_files_code_and_tests_need_none(self) -> None:
        directory = self.plugin()
        self.picture(directory, "assets/small.jpg", 100)
        self.picture(directory, "tests/data/recording.bin", 500)
        for name in ("Big.qml", "shaders/wave.frag.qsb", "towns.py", "notes.md"):
            self.picture(directory, name, 200)
        self.assertEqual(self.faults(directory), "")
        for name in ("data/towns.csv", "table.json"):
            self.picture(directory, name, 200)
            self.assertIn(f"{name} has 200 kB and no entry", self.faults(directory))

    def test_an_entry_for_another_folder_does_not_cover_the_file(self) -> None:
        directory = self.plugin(licenses=[self.license("asset"), self.license("assets/other.jpg")])
        self.picture(directory, "assets/map.jpg", 300)
        self.picture(directory, "assets/other.jpg", 1)
        said = self.faults(directory)
        self.assertIn("assets/map.jpg has 300 kB and no entry", said)
        self.assertIn("licenses: there is no asset in the plugin", said)
        self.assertNotIn("other.jpg", said)

    def test_description_step_prints_what_the_plugin_declares(self) -> None:
        settings = [{"key": "password", "type": "secret", "label": {"de": "Passwort"}}]
        declared: dict[str, Any] = {
            "uses": ["place", "attention"],
            "network": ["example.org"],
            "network_optional": True,
            "interval_s": 600,
            "live_interval_s": 30,
            "detail": True,
            "reveals": ["password"],
            "area": [47, 5.5, 55, 15],
            "licenses": [self.license("README.md")],
            "credits": [{"what": {"de": "Karte"}, "source": "Example Institute"}],
            "settings": settings,
        }
        directory = self.plugin(**declared)
        (directory / "Detail.qml").write_text("", encoding="utf-8")
        _, findings = plugin_check.check_description(directory)
        said = "\n".join(findings.lines)
        self.assertFalse(findings.failed, said)
        self.assertIn("uses: place, attention", said)
        self.assertIn("fetched: every 600 s, every 30 s while its large view is open", said)
        self.assertIn("also without a way into the network", said)
        self.assertIn("reveals the secrets: password. Its data and files stay", said)
        self.assertIn("area: south 47, west 5.5, north 55, east 15", said)
        self.assertIn("brings along: README.md from Example Institute", said)
        self.assertIn("note: area, with a place outside it the plugin cannot be switched on", said)

    def test_description_step_prints_where_the_plugin_is_listed(self) -> None:
        listed: dict[str, Any] = {
            "category": "news_money",
            "content_languages": ["de", "ar"],
            "coverage": {"de": "Nur US-Börsen", "en": "US exchanges only"},
            "source_countries": ["DE", "FR"],
            "regions": ["DE", "AT"],
        }
        _, findings = plugin_check.check_description(self.plugin(**listed))
        said = "\n".join(findings.lines)
        self.assertFalse(findings.failed, said)
        self.assertIn("listed under: news_money", said)
        self.assertIn("content in: de, ar", said)
        self.assertIn("coverage: Nur US-Börsen", said)
        self.assertIn("sources of its own for: DE, FR", said)
        self.assertIn("note: regions DE, AT, in another country it cannot be switched on", said)
        self.assertNotIn("no `category`", said)

    def test_without_category_a_note_and_coverage_needs_german(self) -> None:
        directory = self.plugin(coverage={"en": "US exchanges only"})
        _, findings = plugin_check.check_description(directory)
        said = "\n".join(findings.lines)
        self.assertIn("note: no `category`, the settings list it under other", said)
        self.assertIn("FAULT: coverage has no text for 'de'", said)
        self.assertNotIn("cannot be switched on", said)
        self.assertIn("category must be one of", self.faults(self.plugin(category="games")))

    def test_data_part_without_interval_is_accepted_and_said_so(self) -> None:
        directory = self.plugin(interval_s=None)
        manifest, findings = plugin_check.check_description(directory)
        said = "\n".join(findings.lines)
        self.assertFalse(findings.failed, said)
        self.assertIn("fetched: at the start, on changes and when it says", said)
        self.assertIn("uses: nothing of the frame", said)
        assert manifest is not None  # noqa: S101 - the description holds up
        self.assertFalse(plugin_check.check_data_part(directory, manifest).failed)

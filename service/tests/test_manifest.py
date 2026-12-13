"""Tests of plugin descriptions, setting values, the catalog and the checks of results."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from pathlib import Path
from typing import Any

from service.frame_service.plugins import values
from service.frame_service.plugins.catalog import BUILTIN, USER, read_catalog
from service.frame_service.plugins.manifest import ManifestError, load_manifest
from service.frame_service.plugins.results import ResultError, check_fetch, check_search
from service.frame_service.plugins.setting_specs import SettingSpec
from service.tests.plugin_support import BERLIN, description, parsed, spec, write_plugin
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

BUNDLED = sorted(path.parent for path in (REPO / "plugins").glob("*/plugin.json"))
HIT = {"value": "ACME", "label": "Acme Corp."}


class BundledDescriptions(unittest.TestCase):
    """The descriptions of the plugins that come with the frame are valid."""

    def test_every_bundled_description_loads(self) -> None:
        self.assertGreaterEqual(len(BUNDLED), 6)
        for directory in BUNDLED:
            with self.subTest(plugin=directory.name):
                self.assertEqual(load_manifest(directory).id, directory.name)

    def test_an_interval_belongs_to_a_data_part(self) -> None:
        """The contract: no `interval_s` without `source.py`. With one it is optional."""
        for directory in BUNDLED:
            interval = load_manifest(directory).interval_s
            has_data_part = (directory / "source.py").is_file()
            self.assertTrue(interval is None or (has_data_part and interval >= 60), directory.name)


class DescriptionRules(unittest.TestCase):
    """Every rule of plugin.json refuses its violation and says what is wrong."""

    def refused(self, message: str, key: str, *bad: Any, has_source: bool = False) -> None:
        for value in bad:
            with self.assertRaises(ManifestError, msg=f"{key}={value!r}") as caught:
                parsed(has_source, **{key: value})
            self.assertIn(message, str(caught.exception))

    def setting_refused(self, message: str, key: str, *bad: Any, **setting: Any) -> None:
        for value in bad:
            self.refused(message, "settings", [{"key": "k", **setting, key: value}])

    def test_id_must_be_valid_and_equal_the_directory_name(self) -> None:
        self.refused("id is not valid", "id", "Probe", "p", "1probe", "pro-be", "p" * 32, 5, None)
        self.refused("id must equal the name of the directory", "id", "other")

    def test_interface_version_and_plugin_version(self) -> None:
        self.refused("plugin interface 2 is not supported", "api", 2)
        self.refused("is not supported", "api", "1", None, 1.5)
        self.refused("version is not valid", "version", "", "v1", "1.2.3.4.5", 1, None)

    def test_interval_needs_a_data_part_and_at_least_a_minute(self) -> None:
        message = "interval_s must be a whole number from 60 to a year"
        self.refused(message, "interval_s", 59, 0, "60", 60.5, True, has_source=True)
        self.refused("interval_s is given but there is no source.py", "interval_s", 600)
        self.assertEqual(parsed(True, interval_s=60).interval_s, 60)
        self.assertIsNone(parsed().interval_s)

    def test_name_uses_regions_network_and_detail(self) -> None:
        self.refused("name must be a text", "name", None, {}, {"de": 1}, 7)
        self.refused("uses may only name place, country, language", "uses", ["place", "files"])
        self.refused("uses may only name", "uses", "place", [["place"]])
        self.refused("regions is not valid", "regions", ["de"], ["DEU"], "DE", [1])
        hosts = ("http://example.org", "example.org/x", "localhost", "a..org", "*.org", "")
        for host in (*hosts, "Example.org", "example.org:80", "-a.org", "*example.org", 7):
            self.refused("network is not valid", "network", [host])
        self.refused("detail must be true or false", "detail", "yes", 1, None)
        for host in ("*-org", "*-.example.org", "*--a.example.org", "a*-b.example.org", "*-*.org"):
            self.refused("network is not valid", "network", [host])
        accepted = ["api.example.org", "*.example.org", "*-api.example.org"]
        good = parsed(network=accepted, regions=["DE"], uses=["place"])
        self.assertEqual(good.network, tuple(accepted))

    def test_settings_keys_and_types(self) -> None:
        many = [{"key": f"k{number}", "type": "text"} for number in range(41)]
        self.refused("settings must be a list", "settings", {"k": 1}, "k", many)
        self.refused("a setting must be an object", "settings", ["k"])
        self.setting_refused("setting key 'Key' is not valid", "key", "Key", type="text")
        self.setting_refused("is not valid", "key", "1k", "", None, "k" * 32, 5, type="text")
        self.setting_refused("setting k: unknown type 'colour'", "type", "colour")
        self.setting_refused("setting k: unknown type", "type", None, 5, "Text")
        twice = [{"key": "k", "type": "text"}, {"key": "k", "type": "switch"}]
        self.refused("a setting key occurs twice", "settings", twice)
        self.setting_refused("setting k: label must be a text", "label", 5, {}, type="text")
        self.setting_refused("setting k: min must be a number", "min", "1", True, type="number")
        self.setting_refused("setting k: max must be a number", "max", "9", [9], type="number")

    def test_pattern_must_compile_and_fit_the_type(self) -> None:
        for kind in ("text", "secret", "search"):
            message = "setting k: pattern is not a regular expression"
            self.setting_refused(message, "pattern", "[a-", "(", type=kind)
            self.assertEqual(spec(kind, pattern="[a-z]+").pattern, "[a-z]+")
        for kind in ("number", "switch", "place"):
            message = f"setting k: pattern is not allowed for {kind}"
            self.setting_refused(message, "pattern", "x", type=kind)
        self.setting_refused("not allowed for choice", "pattern", "x", type="choice", options=["a"])

    def test_choice_needs_distinct_text_options(self) -> None:
        message = "setting k: a choice needs options"
        self.setting_refused(message, "options", None, [], "ab", type="choice")
        for bad in (5, "", {"label": "x"}, {"value": None}):
            message = "setting k: an option needs a text value"
            self.setting_refused(message, "options", ["a", bad], type="choice")
        twice = ["a", {"value": "a"}]
        self.setting_refused("setting k: an option occurs twice", "options", twice, type="choice")
        unlabelled = [{"value": "a", "label": 3}]
        self.setting_refused("label of option a", "options", unlabelled, type="choice")

    def test_max_of_a_search_is_a_small_whole_number(self) -> None:
        message = "setting k: max must be a small whole number"
        self.setting_refused(message, "max", 0, 41, "3", 2.5, -1, True, type="search")
        self.assertEqual(spec("search", max=8).max_items, 8)
        self.assertIsNone(spec("search").max_items)
        self.assertIsNone(spec("text", max=8).max_items)


class DescriptionForms(unittest.TestCase):
    """What a description may say in more than one way, and reading it from a file."""

    def test_options_as_plain_texts_or_objects(self) -> None:
        options = ["c", {"value": "k"}, {"value": "f", "label": {"en": "Fahrenheit"}}]
        expected = (
            {"value": "c", "label": {"de": "c"}},
            {"value": "k", "label": {"de": "k"}},
            {"value": "f", "label": {"en": "Fahrenheit"}},
        )
        self.assertEqual(spec("choice", options=options).options, expected)

    def test_labels_as_text_or_per_language(self) -> None:
        self.assertEqual(spec("text", label="Ort").label, {"de": "Ort"})
        self.assertEqual(spec("text", label={"de": "Ort", "en": "Place"}).label["en"], "Place")
        self.assertEqual(spec("text").label, {"de": "k"})
        self.assertEqual(parsed(name="Probe").name, {"de": "Probe"})

    def test_number_range_display_only_and_what_may_be_left_out(self) -> None:
        number = spec("number", min=1, max=9.5, display_only=True, default=3)
        self.assertEqual((number.minimum, number.maximum, number.default), (1, 9.5, 3))
        self.assertTrue(number.display_only)
        self.assertFalse(spec("number", display_only="yes").display_only)
        plain = parsed()
        self.assertEqual((plain.regions, plain.network, plain.uses), ((), (), ()))
        self.assertEqual((plain.detail, plain.settings), (False, ()))

    def test_files_that_are_no_description(self) -> None:
        root = temp_dir(self)
        valid = json.dumps(description("large")).encode()
        cases: dict[str, tuple[bytes | None, str]] = {
            "missing": (None, "the description cannot be read"),
            "broken": (b"{not json", "the description is not valid JSON"),
            "binary": (b"\xff\xfe\x00", "the description is not valid JSON"),
            "listed": (b"[1]", "the description must be a JSON object"),
            "large": (valid + b" " * 64_000, "the description is too large"),
            "renamed": (valid, "id must equal the name of the directory"),
        }
        for name, (content, message) in cases.items():
            (root / name).mkdir()
            if content is not None:
                (root / name / "plugin.json").write_bytes(content)
            with self.assertRaises(ManifestError, msg=name) as caught:
                load_manifest(root / name)
            self.assertIn(message, str(caught.exception), name)

    def test_source_file_decides_about_the_interval(self) -> None:
        root = temp_dir(self)
        with_source = write_plugin(root, "fetching", "def fetch(request): return {}\n")
        self.assertEqual(load_manifest(with_source).interval_s, 60)
        self.assertIsNone(load_manifest(write_plugin(root, "showing")).interval_s)


class CheckedValues(unittest.TestCase):
    """`values.checked` accepts what fits a setting and refuses everything else."""

    def refused(self, setting: SettingSpec, *bad: Any) -> None:
        for value in bad:
            with self.assertRaises(values.InvalidValueError, msg=repr(value)[:80]) as caught:
                values.checked(setting, value)
            self.assertEqual(caught.exception.key, "k")

    def test_text_and_secret(self) -> None:
        for kind in ("text", "secret"):
            plain = spec(kind)
            self.assertEqual(values.checked(plain, "  Grüße  "), "Grüße")
            self.assertEqual(values.checked(plain, "x" * 200), "x" * 200)
            self.refused(plain, "x" * 201, 5, None, True, ["a"])
            self.refused(plain, "a\nb", "a\x00b", "a\x7fb", "a\x9fb", "a" + chr(0x2028))
            strict = spec(kind, pattern="[a-z0-9-]{0,8}")
            self.assertEqual(values.checked(strict, " abc-1 "), "abc-1")
            self.assertEqual(values.checked(strict, ""), "")
            self.refused(strict, "ABC", "abc-12345", "abc!")

    def test_number(self) -> None:
        self.assertEqual(values.checked(spec("number"), -2.5), -2.5)
        ranged = spec("number", min=1, max=10)
        self.assertEqual([values.checked(ranged, value) for value in (1, 5.5, 10)], [1, 5.5, 10])
        self.refused(ranged, 0.99, 10.01, -3, "5", True, None, [5], float("nan"))
        self.refused(spec("number"), float("nan"), float("inf"), float("-inf"))

    def test_switch_and_choice(self) -> None:
        self.assertIs(values.checked(spec("switch"), True), True)
        self.assertIs(values.checked(spec("switch"), False), False)
        self.refused(spec("switch"), 1, 0, "true", None)
        choice = spec("choice", options=["eur", {"value": "usd", "label": "Dollar"}])
        self.assertEqual(values.checked(choice, "usd"), "usd")
        self.refused(choice, "gbp", "EUR", "", None, 1, ["eur"], {"value": "eur"})

    def test_place(self) -> None:
        place = spec("place")
        self.assertIsNone(values.checked(place, None))
        self.assertEqual(values.checked(place, {**BERLIN, "extra": 1}), BERLIN)
        edge = values.checked(place, {"name": " Pol ", "lat": -90, "lon": 180})
        self.assertEqual(edge, {"name": "Pol", "lat": -90.0, "lon": 180.0})
        self.assertIsInstance(edge["lat"], float)
        for missing in ("name", "lat", "lon"):
            self.refused(place, {key: value for key, value in BERLIN.items() if key != missing})
        for latitude in (90.1, -91, float("nan"), "north", None):
            self.refused(place, {**BERLIN, "lat": latitude})
        self.refused(place, {**BERLIN, "lon": 180.5}, {**BERLIN, "lon": -181})
        self.refused(place, {**BERLIN, "name": 5}, {**BERLIN, "name": "a\tb"})
        self.refused(place, {**BERLIN, "name": "x" * 201}, "Berlin", [1], 5)

    def test_search_with_one_hit(self) -> None:
        single = spec("search", pattern="[A-Z]{1,5}")
        self.assertIsNone(values.checked(single, None))
        tidy = values.checked(single, {"value": " ACME ", "label": " Acme   Corp. ", "x": 1})
        self.assertEqual(tidy, HIT)
        self.assertEqual(values.checked(single, {"value": "ACME"}), {"value": "ACME", "label": ""})
        self.refused(single, {"label": "Acme"}, {"value": ""}, {"value": "acme"}, {"value": 5})
        for label in (5, None, "x" * 201, "a\nb"):
            self.refused(single, {**HIT, "label": label})
        self.refused(single, [HIT], "ACME", 5)

    def test_search_with_a_list_of_hits(self) -> None:
        listed = spec("search", max=3)
        self.assertEqual(values.checked(listed, []), [])
        other = {"value": "BETA", "label": "Beta"}
        self.assertEqual(values.checked(listed, [HIT, other]), [HIT, other])
        renamed = {"value": "ACME", "label": "Acme again"}
        self.assertEqual(values.checked(listed, [HIT, other, renamed]), [renamed, other])
        four = [{"value": str(number)} for number in range(4)]
        self.refused(listed, four, None, HIT, "ACME", [HIT, "BETA"], [{"label": "x"}])


class DefaultsAndViews(unittest.TestCase):
    """Defaults, completing stored values and what a surface may see."""

    def default(self, kind: str, **more: Any) -> Any:
        return values.default_value(spec(kind, **more))

    def test_declared_default_is_used_in_checked_form(self) -> None:
        self.assertEqual(self.default("text", default=" hi "), "hi")
        self.assertEqual(self.default("number", min=1, default=4), 4)
        self.assertIs(self.default("switch", default=True), True)
        self.assertEqual(self.default("choice", options=["a", "b"], default="b"), "b")
        self.assertEqual(self.default("place", default=BERLIN), BERLIN)
        self.assertEqual(self.default("search", max=2, default=[HIT]), [HIT])

    def test_fallbacks_without_default(self) -> None:
        self.assertEqual((self.default("text"), self.default("secret")), ("", ""))
        self.assertEqual((self.default("number"), self.default("number", min=5)), (0, 5))
        self.assertIs(self.default("switch"), False)
        self.assertEqual(self.default("choice", options=["a", "b"]), "a")
        self.assertIsNone(self.default("place"))
        self.assertIsNone(self.default("search"))
        self.assertEqual(self.default("search", max=4), [])

    def test_default_that_breaks_its_own_rule_gives_the_fallback(self) -> None:
        self.assertEqual(self.default("choice", options=["a"], default="z"), "a")
        self.assertEqual(self.default("number", min=2, max=5, default=9), 2)
        self.assertEqual(self.default("text", pattern="[a-z]*", default="ABC"), "")
        self.assertIs(self.default("switch", default="on"), False)
        self.assertEqual(self.default("search", max=1, default=[HIT, HIT]), [])

    def test_complete_and_public(self) -> None:
        city = {"key": "city", "type": "text", "default": "Berlin"}
        count = {"key": "count", "type": "number", "min": 1, "max": 5}
        secrets = [{"key": "token", "type": "secret"}, {"key": "spare", "type": "secret"}]
        manifest = parsed(settings=[city, count, *secrets])
        stored = {"city": "Musterstadt", "count": 99, "token": "s3cret", "gone": True}
        complete = values.complete(manifest, stored)
        kept = {"city": "Musterstadt", "count": 1, "token": "s3cret", "spare": ""}
        self.assertEqual(complete, kept)
        self.assertEqual(values.complete(manifest, {})["city"], "Berlin")
        public = values.public(manifest, complete)
        self.assertEqual(public, {**kept, "token": True, "spare": False})
        self.assertNotIn("s3cret", json.dumps(public))


class Catalog(unittest.TestCase):
    """The catalog lists bundled plugins and those of the user, faulty ones with their fault."""

    def read(self, builtin: Path, user: Path) -> tuple[dict[str, Any], str]:
        with contextlib.redirect_stdout(io.StringIO()) as journal:
            return dict(read_catalog(builtin, user)), journal.getvalue()

    def test_bundled_plugin_wins_over_one_of_the_user(self) -> None:
        root = temp_dir(self)
        write_plugin(root / "builtin", "shared", name="Bundled")
        write_plugin(root / "user", "shared", name="Foreign")
        write_plugin(root / "user", "extra", "def fetch(request): return {}\n")
        catalog, journal = self.read(root / "builtin", root / "user")
        shared, extra = catalog["shared"], catalog["extra"]
        self.assertEqual(sorted(catalog), ["extra", "shared"])
        self.assertEqual(shared.manifest.name, {"de": "Bundled"})
        self.assertEqual((shared.origin, extra.origin), (BUILTIN, USER))
        self.assertEqual((shared.has_source, extra.has_source), (False, True))
        self.assertEqual(extra.source, root / "user/extra/source.py")
        self.assertIn("plugin shared: the name is taken by a bundled plugin", journal)

    def test_faulty_directory_is_listed_with_its_fault(self) -> None:
        root = temp_dir(self)
        write_plugin(root / "builtin", "faulty", api=99)
        (root / "builtin" / "hollow").mkdir()
        catalog, journal = self.read(root / "builtin", root / "user")
        self.assertIsNone(catalog["faulty"].manifest)
        self.assertEqual(catalog["faulty"].fault, "plugin interface 99 is not supported")
        self.assertFalse(catalog["faulty"].has_source)
        self.assertIn("cannot be read", catalog["hollow"].fault)
        self.assertIn("plugin faulty: not loaded: plugin interface 99", journal)

    def test_invalid_names_are_ignored_and_a_missing_directory_is_fine(self) -> None:
        root = temp_dir(self)
        for name in (".hidden", "Upper", "with-dash", "x", "__pycache__", "good"):
            write_plugin(root / "builtin", name)
        (root / "builtin" / "afile").write_text("{}", encoding="utf-8")
        catalog, journal = self.read(root / "builtin", root / "missing")
        self.assertEqual(list(catalog), ["good"])
        self.assertEqual(journal, "")
        self.assertEqual(self.read(root / "missing", root / "missing")[0], {})


class ResultChecks(unittest.TestCase):
    """What a data part returned is checked for shape and size before use."""

    def refused(self, message: str, *results: Any) -> None:
        for result in results:
            with self.assertRaises(ResultError, msg=str(result)[:80]) as caught:
                check_fetch(result)
            self.assertIn(message, str(caught.exception))

    def test_fetch_with_data(self) -> None:
        plain = check_fetch({"data": {"a": 1}, "other": "ignored"})
        self.assertEqual((plain.data, plain.setup), ({"a": 1}, None))
        self.assertEqual((plain.next_s, plain.incomplete), (None, False))
        self.assertEqual(check_fetch({"data": {}, "next_s": 900}).next_s, 900.0)
        for early in (59, 0, -5, 0.5):
            self.assertEqual(check_fetch({"data": {}, "next_s": early}).next_s, 60.0)
        self.assertTrue(check_fetch({"data": {}, "incomplete": True}).incomplete)
        self.assertFalse(check_fetch({"data": {}, "incomplete": "yes"}).incomplete)

    def test_fetch_with_setup(self) -> None:
        asked = check_fetch({"setup": "  Key\n missing. ", "data": {"a": 1}, "next_s": 900})
        self.assertEqual((asked.data, asked.setup, asked.next_s), (None, "Key missing.", None))
        self.assertEqual(len(check_fetch({"setup": "x" * 999}).setup or ""), 300)
        self.refused("setup must be a sentence", {"setup": ""}, {"setup": "  "}, {"setup": 5})
        self.refused("setup must be a sentence", {"setup": ["x"]}, {"setup": False})

    def test_fetch_of_wrong_shape_or_size(self) -> None:
        self.refused("neither data nor setup", {}, {"data": None}, {"data": [1]}, {"data": "x"})
        for bad in ("90", True, [90]):
            self.refused("next_s must be a number", {"data": {}, "next_s": bad})
        envelope = len(json.dumps({"a": ""}))
        self.assertIsNotNone(check_fetch({"data": {"a": "x" * (256_000 - envelope)}}).data)
        self.refused("data is larger than 256 kB", {"data": {"a": "x" * (256_001 - envelope)}})
        self.refused("data is larger than 256 kB", {"data": {"a": "ä" * 130_000}})

    def test_search_results(self) -> None:
        raw = [{"value": 7, "label": "Seven", "x": 1}, {"value": "v" * 300}]
        expected = [{"value": "7", "label": "Seven"}, {"value": "v" * 200, "label": ""}]
        self.assertEqual(check_search({"results": raw}), (expected, None))
        many = [{"value": str(number)} for number in range(80)]
        self.assertEqual(len(check_search({"results": many})[0]), 50)
        asked = check_search({"setup": "Key missing.", "results": raw})
        self.assertEqual(asked, ([], "Key missing."))

    def test_search_of_wrong_shape(self) -> None:
        for bad in ({}, {"results": None}, {"results": {"value": "a"}}):
            with self.assertRaisesRegex(ResultError, "neither results nor", msg=str(bad)):
                check_search(bad)
        for entry in ("a", {"label": "x"}, {"value": None}, {"value": {"a": 1}}, {"value": ["a"]}):
            with self.assertRaisesRegex(ResultError, "needs a value", msg=str(entry)):
                check_search({"results": [entry]})
        with self.assertRaisesRegex(ResultError, "setup must be a sentence"):
            check_search({"setup": ""})

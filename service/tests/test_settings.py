"""The settings file: which values a core setting takes, the store and the context made from it."""

from __future__ import annotations

import json
import stat
import threading
import unittest
from typing import Any

from service.frame_service import context, settings
from service.frame_service.api_v2.settings import ACCEPTED
from service.frame_service.settings import SettingsStore, checked, defaults
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir

# What ends a line in one reader or another: no text setting takes any of it.
LINE_BREAKS = ("\n", "\r", "\r\n", "\x0b", "\x0c", "\x1c", "\x85", "\u2028", "\u2029", "\x00")
# The core settings of a device whose screen needs no turning.
DEFAULTS = defaults(rotation=0)
EMPTY: dict[str, Any] = {"format": 3, "core": {}, "plugins": {}, "order": []}
BERLIN = {"name": "Berlin", "lat": 52.52, "lon": 13.405}
# What a file of an older format gains: the device keeps its country (settings_format.py).
DECIDED = {"country_decided": True}
TOO_MANY = ["p" + str(n) for n in range(settings.PAUSED_MAX + 1)]
# Per setting: values it takes, and values it refuses.
VALUES: dict[str, tuple[tuple[Any, ...], tuple[Any, ...]]] = {
    "interval_s": ((3, 10, 86400), (2, 86401, -5, 10.0, "10", True, None)),
    "shuffle": ((True, False), (1, 0, "yes", "true", None)),
    "fit": (("contain", "cover"), ("stretch", "Cover", "", True, None)),
    "caption": ((True, False), (1, "no", None)),
    "transition": ((True, False), (0, "", None)),
    "fullscreen": ((True, False), (1, "yes", None)),
    "fullscreen_zoom": ((True, False), (0, "", None)),
    "fullscreen_clock": ((True, False), (1, "on", None)),
    "fullscreen_schedule": ((True, False), (1, "on", None)),
    "fullscreen_from": (("00:00", "18:30"), ("24:00", "8:00", "", None)),
    "fullscreen_until": (("00:00", "23:59"), ("23:60", "07:00\n", 7, None)),
    "fullscreen_held": (
        (None, {"on": True, "until": 5}),
        ({}, {"on": 1, "until": 5}, {"on": True, "until": 5.0}, {"on": True, "until": True}, []),
    ),
    "rotation": ((0, 90, 180, 270), (45, 360, -90, "90", 90.0, True, None)),
    "brightness": ((5, 40, 100), (4, 101, 0, "40", 40.5, True, None)),
    "night_enabled": ((True, False), (1, "on", None)),
    "night_from": (("00:00", "23:59"), ("24:00", "7:00", "07:60", "0\u0667:00", "", 700, None)),
    "night_until": (("07:00", "12:30"), ("12:30:00", "noon", " 7:00", None)),
    "bar_side": (("right", "left"), ("top", "Right", "", None)),
    "main": (("photos", "weather", "x" * 64), ("x" * 65, 5, None)),
    "country": (("DE", "AT", "NZ", "PS"), ("at", "AUT", "A1", "", 5, None, "XK", "EU", "ZZ")),
    "country_decided": ((True, False), (1, "no", None)),
    "country_paused": (
        ([], ["waste"], ["a" + "b" * 30], ["p" + str(n) for n in range(settings.PAUSED_MAX)]),
        (["waste", "waste"], ["Waste"], ["x"], [5], "waste", None, ["p" + "q" * 31], TOO_MANY),
    ),
    "language": (("de", "en", "ar"), ("EN", "eng", "e", "", 5, None, "xx")),
    "time_zone": (("Europe/Berlin", "Asia/Tokyo"), ("Etc/UTC", "Berlin", "", 5, None)),
    "place_names": ((True, False), (1, "no", None)),
    "place_names_decided": ((True, False), (1, "no", None)),
    "place_names_service": (
        ("", "https://places.example.org/reverse", "https://places.example.org:8443"),
        ("http://places.example.org/reverse", "https://", "https://places.example.org/?q=1"),
    ),
    "pinned_photo": (
        ("", "internal:20240101-000000-000-x.jpg", "card:Urlaub 2024/a=b.jpg", "card:a\nb.jpg"),
        ("any text", "ftp:/x", "card:" + "a" * settings.PINNED_MAX, 5, None),
    ),
}


def open_window() -> WriteWindow:
    """Return a write window for a system that is writable anyway."""
    return WriteWindow(active=False)


def refused(key: str, value: object) -> bool:
    """Tell whether a core setting does not take a value."""
    try:
        checked(key, value)
    except ValueError as error:
        return str(error) == key
    return False


class CheckedTest(unittest.TestCase):
    """What a core setting takes, with its limits."""

    def test_every_setting_has_a_check_and_a_default(self) -> None:
        self.assertEqual(sorted(settings.CHECKS), sorted(DEFAULTS))
        self.assertEqual(sorted({*VALUES, "place", "language_decided"}), sorted(DEFAULTS))
        # the pinned photo has a route of its own, a decision about place names, the language or
        # the country follows its setting, and the service pauses plugins itself
        internal = {"pinned_photo", "place_names_decided", "language_decided"}
        internal |= {"country_decided", "country_paused", "fullscreen_held"}
        asked = {"fullscreen_now"}  # stored as `fullscreen` or `fullscreen_held` (fullscreen.py)
        self.assertEqual(sorted({*ACCEPTED, *internal} - asked), sorted(DEFAULTS))
        for key, value in DEFAULTS.items():
            self.assertEqual(checked(key, value), value, key)

    def test_values_that_fit_and_values_that_do_not(self) -> None:
        for key, (good, bad) in VALUES.items():
            for value in good:
                self.assertEqual(checked(key, value), value, (key, value))
                self.assertIs(type(checked(key, value)), type(value), (key, value))
            for value in bad:
                self.assertTrue(refused(key, value), (key, value))

    def test_unknown_setting(self) -> None:
        for key in ("duration", "unknown", "", "plugins"):
            self.assertTrue(refused(key, 10), key)

    def test_no_text_takes_a_line_break(self) -> None:
        starts = {
            "night_from": "23:00",
            "night_until": "07:00",
            "main": "weather",
            "country": "AT",
            "language": "en",
            "place_names_service": "https://places.example.org/reverse",
            "fit": "cover",
            "bar_side": "left",
        }
        for key, start in starts.items():
            for value in [start + b + c for b in LINE_BREAKS for c in ("", "shuffle=no")]:
                self.assertTrue(refused(key, value), (key, value))
        for line_break in LINE_BREAKS:
            self.assertTrue(refused("place", {**BERLIN, "name": f"Ber{line_break}lin"}))

    def test_place(self) -> None:
        self.assertIsNone(checked("place", None))
        self.assertEqual(checked("place", BERLIN), BERLIN)
        unrounded = {"name": "  Musterstadt ", "lat": "48.137154", "lon": -179.99999, "more": 1}
        self.assertEqual(
            checked("place", unrounded), {"name": "Musterstadt", "lat": 48.1372, "lon": -180.0}
        )
        self.assertEqual(checked("place", {**BERLIN, "name": "a=b"})["name"], "a=b")
        self.assertEqual(checked("place", {**BERLIN, "lat": 90, "lon": -180})["lat"], 90.0)
        for no_name in ("", "   ", 5, None):
            self.assertTrue(refused("place", {**BERLIN, "name": no_name}), repr(no_name))
        for latitude in ("abc", "nan", "inf", True, 10**400, 90.01, -91, None, [1]):
            self.assertTrue(refused("place", {**BERLIN, "lat": latitude}), latitude)
        for longitude in (180.5, -180.01, "", False, float("nan"), float("inf")):
            self.assertTrue(refused("place", {**BERLIN, "lon": longitude}), longitude)
        for name in ("x" * 81, "a\x00b", 5, None, ["Berlin"]):
            self.assertTrue(refused("place", {**BERLIN, "name": name}), name)
        odd: tuple[Any, ...] = ("Berlin", 5, [], {}, {"name": "Berlin"}, {"lat": 1, "lon": 2})
        for value in (*odd, False):
            self.assertTrue(refused("place", value), value)

    def test_valid_core_keeps_what_fits(self) -> None:
        stored = {"interval_s": 25, "fit": "nonsense", "unknown": 1, "shuffle": "no"}
        self.assertEqual(settings.valid_core(stored), {"interval_s": 25})
        self.assertEqual(settings.valid_core({"place": BERLIN, "brightness": 4}), {"place": BERLIN})

    def test_valid_core_keeps_a_place_that_is_not_in_the_stored_form(self) -> None:
        """A place written by hand or by an older version is rounded, not lost."""
        by_hand = {"name": " Berlin ", "lat": 52.520001, "lon": str(BERLIN["lon"])}
        self.assertEqual(settings.valid_core({"place": by_hand}), {"place": BERLIN})


class StoreCase(unittest.TestCase):
    """A settings store on a file in a temporary directory."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.file = self.folder / "etc" / "settings.json"
        self.store = self.new_store()

    def new_store(self, core: dict[str, Any] = DEFAULTS) -> SettingsStore:
        return SettingsStore(self.file, open_window(), core)

    def write(self, content: object) -> None:
        self.file.parent.mkdir(exist_ok=True)
        text = content if isinstance(content, str) else json.dumps(content)
        self.file.write_text(text, encoding="utf-8")

    def on_disk(self) -> dict[str, Any]:
        content: dict[str, Any] = json.loads(self.file.read_text(encoding="utf-8"))
        return content


class SettingsStoreTest(StoreCase):
    """Reading, changing and announcing the settings."""

    def test_defaults_without_a_file(self) -> None:
        self.assertEqual(self.store.get(), EMPTY)
        self.assertEqual(self.store.core(), DEFAULTS)
        self.assertFalse(self.file.exists())
        self.assertEqual(self.store.change(lambda _document: None), (EMPTY, EMPTY))
        self.assertEqual(self.store.change_core({}), (DEFAULTS, DEFAULTS))
        self.assertFalse(self.file.exists(), "nothing changed, nothing written")

    def test_defaults_fill_what_the_file_lacks(self) -> None:
        self.write({"core": {"interval_s": 25, "place": BERLIN}, "order": ["clock"]})
        chosen = {"interval_s": 25, "place": BERLIN, **DECIDED}  # a file of format 1
        store = self.new_store()
        self.assertEqual(store.get(), {**EMPTY, "core": chosen, "order": ["clock"]})
        self.assertEqual(store.core(), {**DEFAULTS, **chosen})

    def test_only_what_was_chosen_is_written(self) -> None:
        """A default is not stored, so a later one reaches this device."""
        self.store.change_core({"interval_s": 20})
        self.store.change_core({"brightness": DEFAULTS["brightness"]})  # as it stands: no choice
        self.assertEqual(self.on_disk()["core"], {"interval_s": 20})
        self.store.change(lambda document: document["order"].append("clock"))
        self.assertEqual(self.on_disk()["core"], {"interval_s": 20})
        later = self.new_store({**DEFAULTS, "brightness": 80, "interval_s": 30})
        self.assertEqual(later.core(), {**DEFAULTS, "brightness": 80, "interval_s": 20})

    def test_a_stored_value_equal_to_the_default_stays_stored(self) -> None:
        """A file of an older version holds every default: kept, as nobody can tell them apart."""
        self.write({"core": dict(DEFAULTS)})
        store = self.new_store()
        store.change_core({"interval_s": 20})
        self.assertEqual(self.on_disk()["core"], {**DEFAULTS, **DECIDED, "interval_s": 20})
        store.change_core({"interval_s": DEFAULTS["interval_s"]})
        expected = {**DEFAULTS, **DECIDED}
        self.assertEqual(self.on_disk()["core"], expected, "back to the old value, still stored")

    def test_file_with_unknown_and_invalid_values(self) -> None:
        core = {"interval_s": 25, "unknown": 1, "fit": "nonsense", "shuffle": "no", "duration": 9}
        core.update(brightness=101, rotation="90", night_from="25:00", place={"name": "x"})
        self.write({"core": core, "plugins": {"clock": {"enabled": True}}, "other": 1})
        store = self.new_store()
        self.assertEqual(store.core(), {**DEFAULTS, **DECIDED, "interval_s": 25})
        self.assertEqual(store.get()["plugins"], {"clock": {"enabled": True}})
        self.assertEqual(sorted(store.get()), ["core", "format", "order", "plugins"])

    def test_sections_of_a_damaged_file(self) -> None:
        for text in ("{not json", "[1, 2]", ""):
            self.write(text)
            self.assertEqual(self.new_store().get(), EMPTY, text)
        self.write('{"core": 5, "plugins": [], "order": {"a": 1}}')
        self.assertEqual(self.new_store().get(), EMPTY)
        self.write({"order": ["a", 5, None, "b"], "core": ["interval_s"]})
        self.assertEqual(self.new_store().get(), {**EMPTY, "order": ["a", "b"]})

    def test_rotation_of_the_device_holds_until_one_is_stored(self) -> None:
        turned = defaults(rotation=270)
        self.assertEqual(turned, {**DEFAULTS, "rotation": 270})
        fresh = self.new_store(turned)
        self.assertEqual(fresh.core()["rotation"], 270)
        fresh.change_core({"interval_s": 20})
        self.assertNotIn("rotation", self.on_disk()["core"], "not chosen, so not stored")
        corrected = self.new_store(defaults(rotation=90)).core()["rotation"]
        self.assertEqual(corrected, 90, "a corrected description of the device reaches it")
        self.write({"core": {"rotation": 90}})
        self.assertEqual(self.new_store(turned).core()["rotation"], 90, "a stored one is kept")
        self.write({"core": {"rotation": 0}})
        upright = self.new_store(turned).core()["rotation"]
        self.assertEqual(upright, 0, "also the one that used to be the default")

    def test_get_returns_a_copy(self) -> None:
        self.store.change(lambda document: document["plugins"].update(a={"list": [1]}))
        self.store.get()["plugins"]["a"]["list"].append(2)
        self.store.get()["core"]["interval_s"] = 77
        self.store.core()["interval_s"] = 78
        self.assertEqual(self.store.get()["plugins"], {"a": {"list": [1]}})
        self.assertEqual(self.store.core()["interval_s"], DEFAULTS["interval_s"])

    def test_change_is_written_readable_for_root_only(self) -> None:
        # The settings hold the place of the frame. The converter user must not read them.
        def switch_on(document: dict[str, Any]) -> None:
            document["plugins"]["clock"] = {"enabled": True, "settings": {"name": "Küche"}}
            document["order"].append("clock")

        if self.file.exists():
            self.file.chmod(0o644)  # as older images installed it
        old, new = self.store.change(switch_on)
        self.assertEqual((old, new["order"]), (EMPTY, ["clock"]))
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
        self.assertEqual(self.on_disk(), new)
        self.assertIn("Küche", self.file.read_text(encoding="utf-8"))
        self.assertEqual(self.new_store().get(), new)
        self.assertEqual([path.name for path in self.file.parent.glob(".*")], [])

    def test_change_of_core_settings(self) -> None:
        old, new = self.store.change_core({"interval_s": 20, "place": BERLIN})
        self.assertEqual((old, new), (DEFAULTS, {**DEFAULTS, "interval_s": 20, "place": BERLIN}))
        self.assertEqual(self.on_disk()["core"], {"interval_s": 20, "place": BERLIN})
        self.assertEqual(self.store.change_core({"place": None})[1]["place"], None)

    def test_an_invalid_or_unknown_value_is_refused_and_nothing_is_stored(self) -> None:
        self.store.change_core({"interval_s": 20})
        stored = self.on_disk()
        for wanted in ({"interval_s": "abc"}, {"unknown": "x"}, {"fit": "stretch"}):
            with self.assertRaises(ValueError) as refused:
                self.store.change_core({"brightness": 50, **wanted})
            self.assertEqual(refused.exception.args, tuple(wanted))
        self.assertEqual(self.store.core(), {**DEFAULTS, "interval_s": 20})
        self.assertEqual(self.on_disk(), stored)

    def test_a_change_is_stored_in_the_stored_form(self) -> None:
        unrounded = {**BERLIN, "lat": 52.520001}
        self.assertEqual(self.store.change_core({"place": unrounded})[1]["place"], BERLIN)
        self.assertEqual(self.on_disk()["core"]["place"], BERLIN)

    def test_a_stored_place_with_more_decimals_is_kept(self) -> None:
        document = {"core": {"place": {**BERLIN, "lat": 52.520001}}}
        self.file.parent.mkdir()
        self.file.write_text(json.dumps(document), encoding="utf-8")
        self.assertEqual(self.new_store().core()["place"], BERLIN)

    def test_unchanged_document_is_not_written(self) -> None:
        self.store.change_core({"country": "AT"})
        self.file.unlink()
        self.store.change_core({"country": "AT"})
        self.assertFalse(self.file.exists())

    def test_mutation_may_return_a_new_document(self) -> None:
        new_document = {"format": 3, "core": {"language": "en"}, "order": "x"}
        _, new = self.store.change(lambda _document: new_document)
        self.assertEqual(new, {**EMPTY, "core": {"language": "en"}})
        self.assertEqual(self.store.core(), {**DEFAULTS, "language": "en"})

    def test_listeners_hear_real_changes_only(self) -> None:
        heard: list[tuple[int, int]] = []

        def interval(document: dict[str, Any]) -> int:
            return int(self.store.core_of(document)["interval_s"])

        self.store.subscribe(lambda old, new: heard.append((interval(old), interval(new))))
        self.store.change(lambda _document: None)
        self.store.change_core({"interval_s": 10})
        with self.assertRaises(ValueError):
            self.store.change_core({"interval_s": 12, "unknown": "x"})
        self.assertEqual(heard, [])
        self.store.change_core({"interval_s": 12})
        self.store.change_core({"interval_s": 12})
        self.assertEqual(heard, [(10, 12)])

    def test_a_second_store_reads_what_the_first_wrote(self) -> None:
        self.store.change_core({"interval_s": 42, "place": BERLIN})
        self.assertEqual(self.new_store().get(), self.store.get())


class WritersTest(StoreCase):
    """Eight threads count the same setting up through the one function that changes settings."""

    def test_counting_threads(self) -> None:
        self.store.change_core({"interval_s": 100})

        def one_more(document: dict[str, Any]) -> None:
            document["core"]["interval_s"] += 1

        def count() -> None:
            for _ in range(50):
                self.store.change(one_more)

        threads = [threading.Thread(target=count) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(self.store.core()["interval_s"], 500)
        self.assertEqual(self.on_disk()["core"]["interval_s"], 500)
        self.assertEqual([path.name for path in self.file.parent.glob(".*")], [])


class ContextTest(unittest.TestCase):
    """Place, country, language and night rest of the frame, as plugins get them."""

    def test_whole_context(self) -> None:
        core = {**DEFAULTS, "place": BERLIN, "country": "CH", "language": "fr"}
        night = {"enabled": False, "from": "23:00", "until": "07:00"}
        expected = {"place": BERLIN, "country": "CH", "language": "fr", "night": night}
        self.assertEqual(context.context_of(core), expected)
        context.context_of(core)["place"]["name"] = "Elsewhere"
        self.assertEqual(core["place"], BERLIN, "the context is a copy")

    def test_context_of_a_fresh_frame(self) -> None:
        core = {**DEFAULTS, "night_enabled": True, "night_from": "22:15"}
        night = {"enabled": True, "from": "22:15", "until": "07:00"}
        fresh = {"place": None, "country": "DE", "language": "de", "night": night}
        self.assertEqual(context.context_of(core), fresh)
        self.assertEqual(context.night_of(core), night)

    def test_place_names(self) -> None:
        self.assertEqual(context.place_names_of(DEFAULTS), {"enabled": False, "service": ""})
        allowed = {**DEFAULTS, "place_names": True, "place_names_decided": True}
        self.assertEqual(context.place_names_of(allowed), {"enabled": True, "service": ""})
        undecided = {**DEFAULTS, "place_names": True}
        self.assertEqual(context.place_names_of(undecided)["enabled"], False, "no consent")
        own = "https://places.example.org/reverse"
        core = {**DEFAULTS, "place_names": False, "place_names_service": own}
        self.assertEqual(context.place_names_of(core), {"enabled": False, "service": own})

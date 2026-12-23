"""What a plugin declares beyond its settings, and what the user allows it.

The contract: docs/plugins.md (`uses`, `allow`, `reveals`,
`network_optional`, `live_interval_s`, `area`, `licenses`, the report of the display).
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any

from service.frame_service.api_v2 import routes, state
from service.frame_service.api_v2.plugin_entry import plugin_entry
from service.frame_service.pairing.callers import DEVICE, DISPLAY, THIS_MACHINE, Caller
from service.frame_service.plugins.manifest import ManifestError
from service.frame_service.plugins.values import InvalidValueError
from service.frame_service.presence import LIVE_MAX_S, REPORT_VALID_S, Presence
from service.tests.plugin_support import HEALTHY, JournalCase, ManagerRig, parsed, write_plugin

# The context of a frame in Germany, speaking German, its place unknown.
FRAME = {"language": "de", "country": "DE", "place": None}

LICENSE = {"file": "assets/map.jpg", "what": {"de": "Karte"}, "source": "Example Institute"}
SECRET = [{"key": "password", "type": "secret"}, {"key": "name", "type": "text"}]


class Declarations(unittest.TestCase):
    """Every new field of plugin.json refuses its violation and says what is wrong."""

    def refused(self, message: str, has_source: bool = True, **changes: Any) -> None:
        with self.assertRaises(ManifestError, msg=str(changes)) as caught:
            parsed(has_source, interval_s=600 if has_source else None, **changes)
        self.assertIn(message, str(caught.exception))

    def test_uses_names_context_and_permissions(self) -> None:
        everything = ["place", "night", "photos", "current_photo", "attention", "slideshow"]
        self.assertEqual(parsed(uses=[*everything, "place"]).uses, tuple(everything))
        self.refused("uses may only name place, country, language, night, photos", uses=["files"])
        self.refused("uses may only name", uses="photos")

    def test_data_part_without_interval(self) -> None:
        manifest = parsed(True)
        self.assertEqual((manifest.has_source, manifest.interval_s), (True, None))
        self.assertFalse(parsed().has_source)

    def test_network_optional_needs_hosts(self) -> None:
        self.assertTrue(parsed(True, network=["a.example.org"], network_optional=True))
        self.assertFalse(parsed(True).network_optional)
        field = {"key": "address", "type": "url", "network": True}
        own = [{"key": "feeds", "type": "list", "max": 2, "fields": [field]}]
        self.assertTrue(parsed(True, settings=own, network_optional=True).network_optional)
        self.refused("network_optional needs hosts under network", network_optional=True)
        self.refused("network_optional must be true or false", network_optional="yes")

    def test_live_interval_has_a_hard_lower_bound(self) -> None:
        good = parsed(True, interval_s=600, detail=True, live_interval_s=10)
        self.assertEqual(good.live_interval_s, 10)
        self.assertIsNone(parsed(True, interval_s=600).live_interval_s)
        for bad in (9, 600, 10.5, True, "10"):
            self.refused("live_interval_s must be a whole number", detail=True, live_interval_s=bad)
        self.refused("from 30 to below", detail=True, min_gap_s=30, live_interval_s=20)
        self.refused("needs interval_s and a large view", live_interval_s=10)
        with self.assertRaises(ManifestError):
            parsed(True, detail=True, live_interval_s=10)  # no regular interval to be below

    def test_reveals_names_secrets_only(self) -> None:
        self.assertEqual(parsed(settings=SECRET, reveals=["password"]).reveals, ("password",))
        for bad in (["name"], ["unknown"], "password", [1]):
            self.refused(
                "reveals may only name settings of type secret", settings=SECRET, reveals=bad
            )

    def test_area_is_a_rectangle_in_degrees(self) -> None:
        self.assertEqual(parsed(area=[47, 5.5, 55.2, 15.5]).area, (47.0, 5.5, 55.2, 15.5))
        self.assertEqual(parsed(area=[-50, 170, -30, -170]).area, (-50.0, 170.0, -30.0, -170.0))
        self.assertIsNone(parsed().area)
        self.refused("area must be four numbers", area=[1, 2, 3])
        self.refused("area must be four numbers", area=[1, 2, 3, "4"])
        self.refused("area must be four numbers", area=[1, 2, 3, True])
        for bad in ([55, 5, 47, 15], [47, 5, 91, 15], [47, -181, 55, 15]):
            self.refused("area must be south, west, north, east", area=bad)

    def test_licenses_are_credits_for_a_file_of_the_plugin(self) -> None:
        whole = {**LICENSE, "licence": "CC BY 4.0", "url": "https://example.org/map"}
        plain = {**LICENSE, "licence": "", "url": ""}
        self.assertEqual(parsed(licenses=[LICENSE, whole]).licenses, (plain, whole))
        self.assertEqual(parsed().licenses, ())
        self.refused("licenses must be a short list", licenses=[LICENSE] * 21)
        self.refused("licenses: an entry must be an object", licenses=["CC0"])
        self.refused("licenses: source must be a short text", licenses=[{**LICENSE, "source": ""}])
        self.refused("licenses: url is not valid", licenses=[{**LICENSE, "url": "example.org"}])
        self.refused("licenses: what must be a text", licenses=[{**LICENSE, "what": None}])
        for path in ("../other/file", "/etc/passwd", "assets/../../x", ".hidden", None):
            wrong = [{**LICENSE, "file": path}]
            self.refused("licenses: file must be a path inside the plugin", licenses=wrong)


class Permissions(JournalCase):
    """The user allows or forbids what a plugin names under `uses`."""

    def setUp(self) -> None:
        super().setUp()
        self.rig = ManagerRig(self)
        uses = ["place", "photos", "attention"]
        write_plugin(self.rig.plugins, "bundled", HEALTHY, uses=uses)
        self.manager = self.rig.build()

    def add_user_plugin(self) -> None:
        write_plugin(self.rig.paths.user_plugins, "foreign", HEALTHY, uses=["photos", "slideshow"])
        self.manager = self.rig.build()

    def test_a_bundled_plugin_has_what_it_names_until_the_user_forbids_it(self) -> None:
        self.manager.configure({"bundled": {"enabled": True}})
        self.assertEqual(self.manager.view("bundled").allow, {"photos": True, "attention": True})
        self.assertTrue(self.manager.allowed("bundled", "photos"))
        self.manager.configure({"bundled": {"allow": {"photos": False}}})
        self.assertEqual(self.manager.view("bundled").allow, {"photos": False, "attention": True})
        self.assertFalse(self.manager.allowed("bundled", "photos"))
        self.assertFalse(self.manager.allowed("bundled", "slideshow"))  # not named under uses
        self.assertFalse(self.manager.allowed("unknown", "photos"))

    def test_a_plugin_of_the_user_is_given_the_photos_first(self) -> None:
        self.add_user_plugin()
        self.manager.configure({"foreign": {"enabled": True}})
        self.assertEqual(self.manager.view("foreign").allow, {"photos": False, "slideshow": True})
        self.manager.configure({"foreign": {"allow": {"photos": True}}})
        self.assertTrue(self.manager.allowed("foreign", "photos"))

    def test_a_plugin_that_is_switched_off_is_allowed_nothing(self) -> None:
        self.assertFalse(self.manager.allowed("bundled", "photos"))

    def test_only_named_permissions_with_true_or_false(self) -> None:
        for bad in ({"slideshow": True}, {"photos": "yes"}, {"place": True}, ["photos"]):
            with self.assertRaises(InvalidValueError, msg=str(bad)) as caught:
                self.manager.configure({"bundled": {"allow": bad}})
            self.assertEqual(caught.exception.key, "allow")
        self.assertNotIn("bundled", self.rig.store.get()["plugins"])

    def test_a_changed_permission_changes_what_a_fetch_works_from(self) -> None:
        self.manager.configure({"bundled": {"enabled": True}})
        manifest = self.manager.catalog["bundled"].manifest
        assert manifest is not None  # noqa: S101 - written above
        before = self.manager._inputs(manifest)
        self.assertEqual(
            (before.allowed, set(before.context)), (("photos", "attention"), {"place"})
        )
        self.manager.configure({"bundled": {"allow": {"attention": False}}})
        after = self.manager._inputs(manifest)
        self.assertEqual(after.allowed, ("photos",))
        self.assertNotEqual(before.fingerprint, after.fingerprint)


class SecretsStayOnTheDevice(JournalCase):
    """Data and files of a plugin that makes a secret visible go to the device's display only."""

    def setUp(self) -> None:
        super().setUp()
        self.rig = ManagerRig(self)
        write_plugin(self.rig.plugins, "guests", HEALTHY, settings=SECRET, reveals=["password"])
        write_plugin(self.rig.plugins, "plain", HEALTHY)
        self.manager = self.rig.build()
        self.manager.configure({"guests": {"enabled": True}, "plain": {"enabled": True}})
        for name in ("guests", "plain"):
            self.rig.step(name)

    def entries(self) -> list[dict[str, Any]]:
        return [plugin_entry(view, FRAME) for view in self.manager.views()]

    def test_the_state_says_which_data_stay(self) -> None:
        guests, plain = self.entries()
        self.assertEqual((guests["local_only"], plain["local_only"]), (True, False))
        self.assertEqual(guests["data"], {"value": 1})
        self.assertEqual(state._without_local_data(guests)["data"], None)
        self.assertEqual(state._without_local_data(plain), plain)

    def request(self, address: str) -> Any:
        sent: list[Any] = []
        app = SimpleNamespace(plugins=self.manager)
        return SimpleNamespace(
            app=app,
            client_address=(address, 50000),
            caller=Caller(DISPLAY) if address in THIS_MACHINE else Caller(DEVICE, "a1b2c3d4"),
            sent=sent,
            send_error_json=lambda *answer: sent.append(answer),
            send_file=lambda *answer, **_more: sent.append(("file", *answer)),
        )

    def test_files_are_refused_to_other_devices_before_anything_is_looked_up(self) -> None:
        folder = self.rig.paths.plugin_files / "guests"
        (folder / "code.png").write_bytes(b"png")
        away = self.request("192.168.0.17")
        routes.get_plugin_file(away, "guests", "code.png")
        self.assertEqual(away.sent[0][:2], (403, "local_only"))
        for address in ("127.0.0.1", "::1"):
            here = self.request(address)
            routes.get_plugin_file(here, "guests", "code.png")
            self.assertEqual(here.sent[0][:2], ("file", folder / "code.png"), address)

    def test_files_of_other_plugins_go_to_everyone(self) -> None:
        folder = self.rig.paths.plugin_files / "plain"
        (folder / "picture.png").write_bytes(b"png")
        away = self.request("192.168.0.17")
        routes.get_plugin_file(away, "plain", "picture.png")
        self.assertEqual(away.sent[0][:2], ("file", folder / "picture.png"))


class ReportOfTheDisplay(unittest.TestCase):
    """What the display said it shows, and for how long that is believed."""

    def setUp(self) -> None:
        self.now = 1000.0
        self.dark = False
        self.told = 0
        self.presence = Presence(lambda: self.dark, lambda: self.now)
        self.presence.changed = self.note

    def note(self) -> None:
        self.told += 1

    def test_nothing_is_open_until_the_display_says_so(self) -> None:
        self.assertEqual(self.presence.live_seconds_left("planes"), 0)
        self.presence.note_detail("planes")
        self.assertEqual(self.presence.live_seconds_left("planes"), REPORT_VALID_S)
        self.assertEqual(self.presence.live_seconds_left("other"), 0)
        self.presence.note_detail(None)
        self.assertEqual(self.presence.live_seconds_left("planes"), 0)
        self.assertEqual(self.told, 2)

    def test_a_report_that_is_not_repeated_runs_out(self) -> None:
        self.presence.note_detail("planes")
        self.now += REPORT_VALID_S - 1
        self.assertEqual(self.presence.live_seconds_left("planes"), 1)
        self.now += 1
        self.assertEqual(self.presence.live_seconds_left("planes"), 0)

    def test_repeating_keeps_it_open_but_not_beyond_the_longest_time(self) -> None:
        self.presence.note_detail("planes")
        for _ in range(9):
            self.now += 60
            self.presence.note_detail("planes")
        self.assertEqual(self.told, 1)  # the same view: nothing new
        self.assertEqual(self.presence.live_seconds_left("planes"), LIVE_MAX_S - 540)
        self.now += 60
        self.presence.note_detail("planes")
        self.assertEqual(self.presence.live_seconds_left("planes"), 0)
        self.presence.note_detail(None)
        self.presence.note_detail("planes")  # opened again: the time starts anew
        self.assertEqual(self.presence.live_seconds_left("planes"), REPORT_VALID_S)

    def test_the_night_rest_ends_it_at_once(self) -> None:
        self.presence.note_detail("planes")
        self.dark = True
        self.assertEqual(self.presence.live_seconds_left("planes"), 0)
        self.dark = False
        self.assertGreater(self.presence.live_seconds_left("planes"), 0)

    def test_the_photo_showing(self) -> None:
        self.assertIsNone(self.presence.photo)
        self.presence.note_photo("abc")
        self.presence.note_photo("abc")
        self.assertEqual((self.presence.photo, self.told), ("abc", 1))
        self.dark = True
        self.assertIsNone(self.presence.photo, "nothing shows while the screen rests")
        self.dark = False
        self.assertEqual(self.presence.photo, "abc")
        self.presence.note_photo(None)
        self.assertEqual((self.presence.photo, self.told), (None, 2))

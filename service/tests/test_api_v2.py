"""Contract test of API version 2: every route and every field."""

from __future__ import annotations

import socket
import time
from typing import Any

from service.tests.api_support import ApiCase
from tests.lib.waiting import wait_until

TOP = [
    "api",
    "revision",
    "time",
    "device",
    "context",
    "language",
    "slideshow",
    "layout",
    "plugins",
    "pairing",
]
DEVICE: dict[str, Any] = {
    "name": str,
    "software": str,
    "brightness": int,
    "brightness_adjustable": bool,
    "night": bool,
    "screen": str,
    "night_rest": dict,
    "rotation": int,
    "clock_synchronised": bool,
    "battery": (dict, type(None)),
    "wifi": dict,
    "storage": dict,
    "last_start": (dict, type(None)),
    "diagnosis": (str, type(None)),
    "damaged_files": list,
    "update": dict,
}
WIFI = {"present", "connected", "ssid", "signal", "address", "known"}
SLIDESHOW = {"interval_s", "shuffle", "fit", "caption", "transition", "photos", "pinned"}
FULLSCREEN = {"fullscreen": True, "fullscreen_zoom": False, "fullscreen_clock": True}
SLIDESHOW |= {*FULLSCREEN, "fullscreen_now", "fullscreen_schedule"}
SLIDESHOW |= {"place_names", "suggestions"}
OWN_PLACE_SERVICE = "https://orte.example.org/nominatim/reverse"
PLUGIN: dict[str, Any] = {
    "id": str,
    "name": str,
    "version": str,
    "origin": str,
    "enabled": bool,
    "has_detail": bool,
    "path": str,
    "status": str,
    "updated": (int, type(None)),
    "message": (str, type(None)),
    "fault": (str, type(None)),
    "settings": dict,
    "uses": list,
    "allow": dict,
    "local_only": bool,
    "display_failure": (str, type(None)),
    "data": (dict, type(None)),
    "links": (list, type(None)),
    "summary": str,
    "icon": (dict, type(None)),
    "category": str,
    "availability": str,
    "coverage": dict,
    "sources": list,
}
BUNDLED = {"clock", "weather", "sky", "news", "stocks", "waste"}
GOOD_SETTINGS: dict[str, Any] = {
    "interval_s": 30,
    "shuffle": False,
    "fit": "cover",
    "caption": False,
    "transition": False,
    **FULLSCREEN,
    "bar_side": "left",
    "brightness": 40,
    "rotation": 90,
    "night_enabled": True,
    "night_from": "22:30",
    "night_until": "06:15",
    "main": "weather",
    "country": "AT",
    "language": "en",
    "place": {"name": "Wien", "lat": 48.2082, "lon": 16.3738},
    "place_names": False,
    "place_names_service": OWN_PLACE_SERVICE,
}
BAD_SETTINGS: dict[str, Any] = {
    "interval_s": 2,
    "shuffle": "yes",
    "fit": "stretch",
    "brightness": 101,
    "rotation": 45,
    "night_from": "25:00",
    "fullscreen_from": "25:00",
    "fullscreen_now": "yes",
    "fullscreen_held": None,
    "main": "nothing",
    "country": "at",
    "language": "deutsch",
    "place": {"name": "x", "lat": 91, "lon": 0},
    "place_names": "no",
    "place_names_service": "http://orte.example.org/reverse",
    "duration": 10,
}
BAD_PLACE_SERVICES: tuple[Any, ...] = (
    "orte.example.org",
    "https://",
    "https://orte.example.org/reverse?format=xml",
    "https://orte.example.org/a b",
    "https://orte.example.org/#x",
    "https://user@orte.example.org/",
    "file:///etc/passwd",
    "https://orte.example.org/" + "a" * 200,
    None,
    7,
)


class StateTest(ApiCase):
    """GET /api/v2/state: shape, revision and `since`."""

    def test_shape(self) -> None:
        state = self.state()
        self.assertEqual(list(state), TOP)
        self.assertEqual(state["api"], 2)
        self.assertEqual(set(state["time"]), {"now", "zone", "offset_s"})
        self.assertEqual(state["time"]["zone"], "Europe/Berlin")
        self.assertEqual(set(state["device"]), {*DEVICE, "time_zone"})  # test_api_v2_time_zone
        for key, kind in DEVICE.items():
            self.assertIsInstance(state["device"][key], kind, key)
        self.assertEqual(set(state["device"]["wifi"]), WIFI)
        self.assertEqual(set(state["device"]["night_rest"]), {"enabled", "from", "until"})
        self.assertIn(state["device"]["screen"], ("on", "night"), "never off after a start")
        self.assertEqual(
            set(state["device"]["storage"]), {"free_mb", "card", "upload_max_mb", "upload_room_mb"}
        )
        self.assertEqual(state["device"]["storage"]["card"], "folder")
        self.assertEqual(state["device"]["storage"]["upload_max_mb"], 80)
        place = {"name": "Berlin", "lat": 52.52, "lon": 13.405}
        night = {"enabled": False, "from": "23:00", "until": "07:00"}
        context: dict[str, Any] = {"place": place, "country": "DE", "language": "de"}
        context["night"] = night
        context |= {"country_ask": False, "country_name": "Deutschland", "country_paused": []}
        self.assertEqual(state["context"], context)
        self.assertEqual(set(state["slideshow"]), SLIDESHOW)
        self.assertEqual(set(state["slideshow"]["photos"]), {"count", "internal", "revision"})
        self.assertEqual(state["slideshow"]["photos"]["count"], 4)
        self.assertFalse(state["slideshow"]["place_names"]["enabled"], "until the user decides")
        self.assertEqual(state["layout"], {"bar_side": "right", "clock": "plain", "main": "photos"})

    def test_plugins(self) -> None:
        plugins = self.state()["plugins"]
        # The six of the first version are there. A further plugin needs no change here.
        self.assertLessEqual(BUNDLED, {plugin["id"] for plugin in plugins})
        for plugin in plugins:
            self.assertEqual(set(plugin), set(PLUGIN), plugin["id"])
            for key, kind in PLUGIN.items():
                self.assertIsInstance(plugin[key], kind, f"{plugin['id']}.{key}")
            self.assertEqual(plugin["origin"], "builtin")
        weather = self.plugin("weather")
        self.assertEqual((weather["name"], weather["status"]), ("Wetter", "ok"))
        self.assertEqual(weather["settings"], {"unit": "celsius", "motion": "everywhere"})
        self.assertEqual((weather["uses"], weather["allow"]), (["place"], {}))
        self.assertFalse(weather["local_only"])
        self.assertIn("current", weather["data"])
        clock = self.plugin("clock")
        self.assertEqual((clock["status"], clock["data"], clock["updated"]), ("ok", None, None))
        self.assertEqual(
            (weather["availability"], weather["category"]), ("worldwide", "time_weather")
        )
        waste = self.plugin("waste")
        self.assertEqual(
            (waste["availability"], waste["coverage"]["scope"]), ("local", "countries")
        )

    def test_secret_is_never_given_out(self) -> None:
        status, _, raw = self.raw_get("/api/v2/state")
        self.assertEqual(status, 200)
        self.assertNotIn(b"testschluessel", raw)
        self.assertIs(self.plugin("stocks")["settings"]["key"], True)
        _, _, described = self.raw_get("/api/v2/plugins/stocks/describe")
        self.assertNotIn(b"testschluessel", described)

    def test_since_and_revision(self) -> None:
        revision = int(self.quiet_revision())
        status, _, body = self.raw_get(f"/api/v2/state?since={revision}")
        self.assertEqual((status, body), (304, b""))
        self.assertEqual(self.raw_get(f"/api/v2/state?since={revision - 1}")[0], 200)
        self.assertEqual(self.raw_get("/api/v2/state?since=quatsch")[0], 200)
        status, answer = self.post("/api/v2/settings", {"interval_s": 17})
        self.assertEqual(status, 200)
        self.assertGreater(answer["revision"], revision)
        self.assertEqual(self.raw_get(f"/api/v2/state?since={revision}")[0], 200)
        self.post("/api/v2/settings", {"interval_s": 10})


class ErrorTest(ApiCase):
    """Errors of version 2 carry a code and a sentence."""

    def assert_error(self, answer: Any, code: str) -> None:
        self.assertEqual(set(answer), {"error"})
        self.assertEqual(set(answer["error"]), {"code", "message"})
        self.assertEqual(answer["error"]["code"], code)
        self.assertTrue(answer["error"]["message"])

    def test_error_shapes(self) -> None:
        status, answer, _ = self.get("/api/v2/nothing")
        self.assertEqual(status, 404)
        self.assert_error(answer, "not_found")
        status, _, raw = self.client.request("GET", "/api/v2/state", host="boese.example")
        self.assertEqual(status, 403)
        self.assertIn(b'"code": "foreign_name"', raw)
        headers = {"Content-Type": "text/plain"}
        status, _, raw = self.client.request("POST", "/api/v2/device", b"{}", headers)
        self.assertEqual(status, 415)
        self.assertIn(b'"error"', raw)
        status, answer = self.post("/api/v2/device", {"action": "explode"})
        self.assertEqual(status, 400)
        self.assert_error(answer, "unknown_action")
        for path in ("/api/zustand", "/kiosk", "/nothing"):
            status, answer, _ = self.get(path)
            self.assertEqual(status, 404, path)
            self.assert_error(answer, "not_found")


class SettingsTest(ApiCase):
    """POST /api/v2/settings: every key, good and bad."""

    def unchanging(self, state: dict[str, Any]) -> dict[str, Any]:
        """Return what settings decide in a state: everything but its revision and the time."""
        return {key: state[key] for key in ("device", "context", "slideshow", "layout")}

    def test_good_values(self) -> None:
        status, state = self.post("/api/v2/settings", GOOD_SETTINGS)
        self.assertEqual(status, 200)
        show, device = state["slideshow"], state["device"]
        got = {
            key: show[key]
            for key in ("interval_s", "shuffle", "fit", "caption", "transition", *FULLSCREEN)
        }
        self.assertEqual(got, {k: GOOD_SETTINGS[k] for k in got})
        self.assertEqual(state["layout"], {"bar_side": "left", "clock": "plain", "main": "weather"})
        self.assertEqual((device["brightness"], device["rotation"]), (40, 90))
        self.assertEqual(device["night_rest"], {"enabled": True, "from": "22:30", "until": "06:15"})
        self.assertEqual(state["context"]["country"], "AT")
        self.assertEqual(state["context"]["language"], "en")
        self.assertEqual(state["context"]["place"], GOOD_SETTINGS["place"])
        chosen = {"enabled": False, "service": OWN_PLACE_SERVICE, "ask": False}
        self.assertEqual(show["place_names"], chosen)
        self.assertEqual(self.stored_settings()["core"]["main"], "weather")
        status, state = self.post("/api/v2/settings", {"place": None, "main": "photos"})
        self.assertEqual(state["context"]["place"], None)
        without_place = wait_until(lambda: self.plugin("weather")["status"] == "setup", timeout=10)
        self.assertTrue(without_place, self.plugin("weather"))

    def test_button_of_the_full_screen_leaves_the_schedule(self) -> None:
        hour = time.localtime().tm_hour
        window = {"from": f"{(hour - 2) % 24:02d}:00", "until": f"{(hour + 3) % 24:02d}:00"}
        schedule = {f"fullscreen_{end}": value for end, value in window.items()}
        wanted = {"fullscreen": True, "fullscreen_schedule": True, **schedule}
        _, state = self.post("/api/v2/settings", wanted)
        self.assertEqual(state["slideshow"]["fullscreen_schedule"], {"enabled": True, **window})
        self.assertTrue(state["slideshow"]["fullscreen_now"])
        _, state = self.post("/api/v2/settings", {"fullscreen_now": False})
        self.assertFalse(state["slideshow"]["fullscreen_now"])
        self.assertTrue(state["slideshow"]["fullscreen"], "the choice stays")
        _, state = self.post("/api/v2/settings", {"fullscreen_schedule": False})
        self.assertTrue(state["slideshow"]["fullscreen_now"])

    def test_bad_values_change_nothing(self) -> None:
        before = self.unchanging(self.state())
        for key, value in BAD_SETTINGS.items():
            status, answer = self.post("/api/v2/settings", {"caption": False, key: value})
            self.assertEqual(status, 400, key)
            self.assertEqual(answer["error"]["code"], "invalid_setting", key)
            self.assertIn(key, answer["error"]["message"])
        self.assertEqual(self.unchanging(self.state()), before)

    def test_service_for_place_names(self) -> None:
        for address in BAD_PLACE_SERVICES:
            status, _ = self.post("/api/v2/settings", {"place_names_service": address})
            self.assertEqual(status, 400, address)
        for address in (OWN_PLACE_SERVICE, "https://orte.example.org:8443", ""):
            status, state = self.post("/api/v2/settings", {"place_names_service": address})
            self.assertEqual((status, state["slideshow"]["place_names"]["service"]), (200, address))
        self.assertEqual(self.stored_settings()["core"]["place_names_service"], "")

    def test_settings_that_are_gone_are_refused_like_unknown_ones(self) -> None:
        status, answer = self.post("/api/v2/settings", {"acceleration": True})
        self.assertEqual((status, answer["error"]["code"]), (400, "invalid_setting"))
        for action in ("keep_acceleration", "revert_acceleration"):
            status, answer = self.post("/api/v2/device", {"action": action})
            self.assertEqual((status, answer["error"]["code"]), (400, "unknown_action"), action)
        self.assertNotIn("acceleration", self.state()["device"])


class DeviceAndEventsTest(ApiCase):
    """POST /api/v2/device and the event stream."""

    def test_actions(self) -> None:
        for action in ("restart", "shutdown", "wake"):
            self.assertEqual(self.post("/api/v2/device", {"action": action}), (200, {"ok": True}))
        self.post("/api/v2/device", {"action": "sleep"})
        self.assertTrue(self.state()["device"]["night"])
        self.post("/api/v2/device", {"action": "wake"})
        self.assertFalse(self.state()["device"]["night"])

    def test_events_announce_a_new_revision(self) -> None:
        head = b"GET /api/v2/events HTTP/1.1\r\nHost: " + self.client.authority.encode()
        with socket.create_connection(("127.0.0.1", self.client.port)) as stream:
            stream.sendall(head + b"\r\n" + self.client.identity_line() + b"\r\n")
            stream.settimeout(10)
            head = stream.recv(65536)
            self.assertIn(b"text/event-stream", head)
            wait_until(lambda: self.post("/api/v2/settings", {"interval_s": 23})[0] == 200)
            data = head
            while b"event: state" not in data:
                data += stream.recv(65536)
        revision = self.state()["revision"]
        self.assertIn(b'data: {"revision": ', data)
        self.assertLessEqual(int(data.split(b'"revision": ')[1].split(b"}")[0]), revision)
        self.post("/api/v2/settings", {"interval_s": 10})

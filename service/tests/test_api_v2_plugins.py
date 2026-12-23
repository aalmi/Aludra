"""API version 2, the plugins: switch, settings, order, description, search, files."""

from __future__ import annotations

from service.tests.api_support import ApiCase
from tests.lib.waiting import wait_until


class PluginRouteTest(ApiCase):
    """Switching, settings, order, description, search and files of plugins."""

    def test_switch_settings_and_position(self) -> None:
        status, state = self.post("/api/v2/plugins/weather", {"enabled": False})
        weather = next(p for p in state["plugins"] if p["id"] == "weather")
        self.assertEqual((status, weather["enabled"], weather["data"]), (200, False, None))
        self.assertIs(self.stored_settings()["plugins"]["weather"]["enabled"], False)
        self.post("/api/v2/plugins/weather", {"enabled": True, "settings": {"unit": "fahrenheit"}})
        self.assertEqual(
            self.plugin("weather")["settings"], {"unit": "fahrenheit", "motion": "everywhere"}
        )
        wait_until(lambda: self.plugin("weather")["status"] == "ok", timeout=10)
        _, state = self.post("/api/v2/plugins/waste", {"position": 0})
        self.assertEqual(state["plugins"][0]["id"], "waste")
        _, state = self.post("/api/v2/plugins/clock", {"position": 0})
        self.assertEqual([p["id"] for p in state["plugins"]][:2], ["clock", "waste"])

    def test_refusals(self) -> None:
        bodies = ({"enabled": "yes"}, {"settings": {"unit": "kelvin"}}, {"settings": {"x": 1}})
        for body in (*bodies, {"allow": {"photos": True}}, {"allow": "all"}):
            status, answer = self.post("/api/v2/plugins/weather", body)
            self.assertEqual((status, answer["error"]["code"]), (400, "invalid_setting"), body)
        status, answer = self.post("/api/v2/plugins/nothing", {"enabled": True})
        self.assertEqual((status, answer["error"]["code"]), (404, "unknown_plugin"))

    def test_a_key_the_route_does_not_know_is_refused_not_swallowed(self) -> None:
        before = self.plugin("weather")
        for body in ({"enable": False}, {"enabled": False, "setting": {"unit": "fahrenheit"}}):
            status, answer = self.post("/api/v2/plugins/weather", body)
            self.assertEqual((status, answer["error"]["code"]), (400, "invalid_setting"), body)
        self.assertEqual(self.plugin("weather")["enabled"], before["enabled"], "nothing is stored")

    def test_description(self) -> None:
        status, described, _ = self.get("/api/v2/plugins/stocks/describe")
        self.assertEqual(status, 200)
        expected = {"id", "name", "version", "interval_s", "regions", "network", "uses", "detail"}
        expected |= {"has_source", "live_interval_s", "network_optional", "area"}
        self.assertEqual(set(described), expected | {"settings", "summary", "notice", "icon"})
        self.assertEqual((described["has_source"], described["live_interval_s"]), (True, None))
        self.assertEqual((described["area"], described["network_optional"]), (None, False))
        self.assertEqual(described["name"]["de"], "Aktien")
        self.assertEqual(described["name"]["en"], "Stocks")
        self.assertEqual(set(described["summary"]), {"de", "en", "es", "it", "fr", "ar"})
        self.assertEqual(set(described["icon"]), {"path", "color"})
        setting = {"key", "type", "label", "default", "options", "min", "max", "pattern"}
        new_names = {"year", "fields", "item", "browse", "show_value", "check", "secret"}
        new_names |= {"display_only", "hint", "reveals", "follows_language"}
        for entry in described["settings"]:
            self.assertEqual(set(entry), setting | new_names)
            self.assertIs(entry["reveals"], False)
            self.assertIsInstance(entry["hint"], dict)
        kinds = {entry["key"]: entry["type"] for entry in described["settings"]}
        self.assertEqual(kinds, {"key": "secret", "symbols": "search", "currency": "choice"})
        self.assertEqual(self.get("/api/v2/plugins/nothing/describe")[0], 404)

    def test_search(self) -> None:
        status, answer, _ = self.get("/api/v2/plugins/waste/search?key=street&q=Mark")
        self.assertEqual(status, 200)
        self.assertEqual(answer["results"][0], {"value": "1001", "label": "Marktplatz"})
        status, answer, _ = self.get("/api/v2/plugins/stocks/search?key=symbols&q=apple")
        self.assertEqual((status, len(answer["results"])), (200, 2))
        too_short = self.get("/api/v2/plugins/stocks/search?key=symbols&q=a")[1]
        self.assertEqual(too_short, {"results": []})
        self.assertEqual(self.get("/api/v2/plugins/stocks/search?key=currency&q=eu")[0], 404)
        self.assertEqual(self.get("/api/v2/plugins/clock/search?key=x&q=abc")[0], 404)
        status, answer, _ = self.get("/api/v2/places?q=M%C3%BCnchen")
        self.assertEqual(status, 200)
        self.assertEqual(set(answer["results"][0]), {"name", "region", "lat", "lon"})
        self.assertEqual(answer["results"][0]["name"], "München")

    def test_files(self) -> None:
        folder = self.stack.data_dir / "run/aludra/plugin-files/news"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "bild.jpg").write_bytes(b"\xff\xd8\xff" + b"x" * 50)
        (folder / "link.jpg").symlink_to(self.stack.data_dir / "data/configuration/settings.json")
        status, headers, data = self.raw_get("/api/v2/plugins/news/files/bild.jpg")
        self.assertEqual((status, headers["Content-Type"], len(data)), (200, "image/jpeg", 53))
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff", "never run as a page")
        for name in ("link.jpg", "fehlt.jpg", "..%2Fbild.jpg", ".bild.jpg"):
            self.assertEqual(self.raw_get(f"/api/v2/plugins/news/files/{name}")[0], 404, name)
        self.assertEqual(self.raw_get("/api/v2/plugins/clock/files/bild.jpg")[0], 404)

    def test_check_of_an_own_feed(self) -> None:
        path = "/api/v2/plugins/news/check"
        entry = {"address": "", "name": "", "language": "de"}
        cases = {
            "http://blog.example.org/feed": "address_not_https",
            "https://localhost/feed": "address_not_allowed",
            "https://192.168.178.1/feed": "address_not_allowed",
            "https://blog.example.org:8080/feed": "address_not_allowed",
            "": "invalid_setting",
        }
        for address, code in cases.items():
            status, answer = self.post(
                path, {"key": "own_sources", "entry": {**entry, "address": address}}
            )
            self.assertEqual((status, answer["error"]["code"]), (400, code), address)
        good = {**entry, "address": "https://blog.example.org/feed"}
        for body in (
            {"key": "own_sources"},
            {"key": 5, "entry": good},
            {"key": "own_sources", "entry": good, "x": 1},
        ):
            self.assertEqual(self.post(path, body)[1]["error"]["code"], "invalid_setting", body)
        for where, key in (("news", "sources"), ("news", "nothing"), ("clock", "own_sources")):
            status, answer = self.post(
                f"/api/v2/plugins/{where}/check", {"key": key, "entry": good}
            )
            self.assertEqual((status, answer["error"]["code"]), (404, "unknown_plugin"), key)

    def test_an_own_feed_is_stored_only_with_an_allowed_address(self) -> None:
        stored = {"address": "https://blog.example.org/feed", "name": "Blog", "language": "en"}
        refused = {**stored, "address": "http://blog.example.org/feed"}
        status, answer = self.post("/api/v2/plugins/news", {"settings": {"own_sources": [refused]}})
        self.assertEqual((status, answer["error"]["code"]), (400, "address_not_https"))
        twice = [stored, {**stored, "name": "Noch einmal"}]
        status, answer = self.post("/api/v2/plugins/news", {"settings": {"own_sources": twice}})
        self.assertEqual((status, answer["error"]["code"]), (400, "address_duplicate"))
        # Switched off: nothing is fetched, the test has no internet.
        change = {"enabled": False, "settings": {"own_sources": [stored]}}
        status, _ = self.post("/api/v2/plugins/news", change)
        self.assertEqual(status, 200)
        self.assertEqual(self.plugin("news")["settings"]["own_sources"], [stored])

"""Patterns for plugins that need nothing new from the contract (docs/plugins.md).

Several providers of which the user chooses one: a `choice` setting and one module per
provider beside `source.py`. The test runs such a plugin through the manager as the service
does, so the pattern stays true.
"""

from __future__ import annotations

from typing import Any

from service.tests.plugin_support import JournalCase, ManagerRig, write_plugin

# source.py: picks the module of the chosen provider. `auto` follows the country of the frame.
SOURCE = """
    from . import north, south

    PROVIDERS = {"north": north, "south": south}
    BY_COUNTRY = {"DE": "north"}

    def _provider(request):
        chosen = request["settings"]["provider"]
        if chosen == "auto":
            chosen = BY_COUNTRY.get(request["context"].get("country"), "south")
        return chosen, PROVIDERS[chosen]

    def fetch(request):
        name, provider = _provider(request)
        stop = request["settings"]["stop"]
        if stop is None or not stop["value"].startswith(name + ":"):
            return {"setup": "Choose a stop."}
        return {"data": {"provider": name, "departures": provider.departures(stop["value"])}}

    def search(request):
        return {"results": _provider(request)[1].stops(request["query"])}
"""
PROVIDER = """
    NAME = "{name}"

    def stops(query):
        return [{{"value": NAME + ":" + query, "label": query.title() + " ({name})"}}]

    def departures(stop):
        return ["line 1 from " + stop]
"""
SETTINGS = [
    {"key": "provider", "type": "choice", "options": ["auto", "north", "south"]},
    {"key": "stop", "type": "search"},
]


class SeveralProviders(JournalCase):
    """One plugin, several providers, the user chooses: `choice` plus a module per provider."""

    def setUp(self) -> None:
        super().setUp()
        self.rig = ManagerRig(self)
        modules = {f"{name}.py": PROVIDER.format(name=name) for name in ("north", "south")}
        write_plugin(
            self.rig.plugins,
            "rides",
            SOURCE,
            modules=modules,
            settings=SETTINGS,
            uses=["country"],
            network=["api.north.example.org", "api.south.example.org"],
            regions=["DE", "AT"],
        )
        self.manager = self.rig.build()
        self.manager.configure({"rides": {"enabled": True}})

    def state(self, **settings: Any) -> Any:
        """Apply settings, let the worker do what is due and return what the plugin shows."""
        if settings:
            self.manager.configure({"rides": {"settings": settings}})
        self.rig.step("rides")
        return self.manager.view("rides").state

    def test_description_names_the_hosts_and_countries_of_all_providers(self) -> None:
        manifest = self.manager.catalog["rides"].manifest
        assert manifest is not None  # noqa: S101 - the description is valid
        self.assertEqual(manifest.network, ("api.north.example.org", "api.south.example.org"))
        self.assertEqual(manifest.regions, ("DE", "AT"))

    def test_search_and_fetch_go_to_the_chosen_provider(self) -> None:
        self.assertEqual(self.state().message, "Choose a stop.")
        (hit,) = self.manager.search("rides", "stop", "markt")
        self.assertEqual(hit, {"value": "north:markt", "label": "Markt (north)"})
        shown = self.state(stop=hit)
        self.assertEqual(
            shown.data, {"provider": "north", "departures": ["line 1 from north:markt"]}
        )

    def test_another_provider_fetches_at_once_and_asks_for_a_stop_of_its_own(self) -> None:
        self.state(stop={"value": "north:markt", "label": "Markt"})
        changed = self.state(provider="south")
        self.assertEqual((changed.status, changed.data), ("setup", None))
        (hit,) = self.manager.search("rides", "stop", "dom")
        self.assertEqual(hit["value"], "south:dom")
        self.assertEqual((self.state(stop=hit).data or {})["provider"], "south")

    def test_auto_follows_the_country_of_the_frame(self) -> None:
        self.rig.context["country"] = "AT"
        (hit,) = self.manager.search("rides", "stop", "dom")
        self.assertEqual(hit["value"], "south:dom")

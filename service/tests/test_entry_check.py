"""The check of a new entry of a list with `check` (own feeds) before it is stored."""

from __future__ import annotations

import unittest
from typing import Any

from service.frame_service.plugins.errors import EntryRefusedError, SearchError, UnknownPluginError
from service.frame_service.plugins.manager import PluginManager
from service.frame_service.plugins.values import InvalidValueError
from service.tests.plugin_support import JournalCase, ManagerRig, parsed, write_plugin

CHECKING = """
    def fetch(request):
        return {"data": {}}

    def check(request):
        entry = dict(request["entry"])
        if entry["name"] == "refuse":
            return {"refused": "no_feed"}
        if entry["name"] == "unknown":
            return {"refused": "nothing_said"}
        if entry["name"] == "move":
            return {"entry": {**entry, "address": "https://elsewhere.example.org/"}}
        if entry["name"] == "broken":
            raise RuntimeError("the check failed")
        return {"entry": {**entry, "name": entry["name"] or "Gefunden"}}
"""
FIELDS = [
    {"key": "address", "type": "url", "network": True},
    {"key": "name", "type": "text"},
]
SETTINGS = [
    {"key": "feeds", "type": "list", "max": 5, "check": True, "fields": FIELDS},
    {"key": "plain", "type": "list", "max": 5, "fields": FIELDS},
]
MESSAGES = {"no_feed": {"de": "Dort ist kein Feed.", "en": "There is no feed there."}}
ADDRESS = "https://blog.example.org/feed.xml"


class EntryCheck(JournalCase):
    """What the manager makes of `check`: the answer is checked like any value of the setting."""

    def setUp(self) -> None:
        """Write the plugin `own` with a checked list and one without check."""
        super().setUp()
        self.rig = ManagerRig(self)
        write_plugin(self.rig.plugins, "own", CHECKING, settings=SETTINGS, messages=MESSAGES)
        self.manager: PluginManager = self.rig.build()

    def check(self, name: str = "", address: str = ADDRESS, key: str = "feeds") -> Any:
        """Check one entry of `feeds` (or of `key`)."""
        return self.manager.check("own", key, {"address": address, "name": name})

    def test_a_good_entry_comes_back_completed(self) -> None:
        self.assertEqual(self.check(), {"address": ADDRESS, "name": "Gefunden"})
        self.assertEqual(self.check("Mein Blog")["name"], "Mein Blog")
        self.assertEqual(
            self.check(address="blog.example.org")["address"], "https://blog.example.org/"
        )

    def test_the_run_may_reach_the_host_of_the_entry_and_nothing_stored(self) -> None:
        self.manager.configure(
            {"own": {"settings": {"feeds": [{"address": "https://old.example.net/", "name": "x"}]}}}
        )
        self.check()
        job = self.rig.executor.jobs[-1]
        self.assertEqual((job.function, job.own_hosts), ("check", ("blog.example.org",)))
        self.assertEqual(job.request["entry"], {"address": ADDRESS, "name": ""})

    def test_a_fetch_may_reach_the_hosts_of_the_stored_entries(self) -> None:
        stored = [
            {"address": ADDRESS, "name": ""},
            {"address": "https://n.example.net/a", "name": ""},
        ]
        plain = [{"address": "https://plain.example.com/", "name": ""}]
        self.manager.configure(
            {"own": {"enabled": True, "settings": {"feeds": stored, "plain": plain}}}
        )
        self.rig.step("own")
        fetches = [job for job in self.rig.executor.jobs if job.function == "fetch"]
        expected = ("blog.example.org", "n.example.net", "plain.example.com")
        self.assertEqual(fetches[-1].own_hosts, expected, "network marks the field, not the list")

    def test_a_refusal_names_a_sentence_of_the_plugin(self) -> None:
        with self.assertRaises(EntryRefusedError) as caught:
            self.check("refuse")
        self.assertEqual(caught.exception.setup, "no_feed")

    def test_what_the_plugin_must_not_answer(self) -> None:
        for name in ("unknown", "move", "broken"):
            with self.assertRaises(SearchError, msg=name) as caught:
                self.check(name)
            self.assertNotIsInstance(caught.exception, EntryRefusedError, name)

    def test_addresses_are_refused_before_the_plugin_runs(self) -> None:
        cases = {
            "http://blog.example.org/": "not_https",
            "ftp://blog.example.org/": "not_https",
            "https://localhost/": "not_allowed",
            "https://192.168.1.1/": "not_allowed",
            "https://blog.example.org:8443/": "not_allowed",
            "https://user@blog.example.org/": "not_allowed",
        }
        for address, reason in cases.items():
            with self.assertRaises(InvalidValueError, msg=address) as caught:
                self.check(address=address)
            self.assertEqual((caught.exception.key, caught.exception.reason), ("feeds", reason))
        self.assertEqual(self.rig.executor.jobs, [])

    def test_only_a_list_with_check(self) -> None:
        for identifier, key in (("own", "plain"), ("own", "nothing"), ("none", "feeds")):
            with self.assertRaises(UnknownPluginError, msg=key):
                self.manager.check(identifier, key, {"address": ADDRESS, "name": ""})


class FollowsLanguage(unittest.TestCase):
    """`follows_language`: a choice field of a list starts with the language of the frame."""

    def test_only_on_a_choice_field_of_a_list(self) -> None:
        choice = {"key": "language", "type": "choice", "options": ["de", "en"]}

        def listed(field: dict[str, Any]) -> dict[str, Any]:
            return {"key": "k", "type": "list", "max": 2, "fields": [field]}

        following = parsed(settings=[listed({**choice, "follows_language": True})])
        self.assertIs(following.settings[0].fields[0].follows_language, True)
        plain = parsed(settings=[listed(choice)])
        self.assertIs(plain.settings[0].fields[0].follows_language, False)
        only, flag = "follows_language is only for a choice field", "must be true or false"
        refused = (
            ({**choice, "follows_language": True}, only),
            (listed({"key": "t", "type": "text", "follows_language": True}), only),
            (listed({**choice, "follows_language": "yes"}), flag),
        )
        for setting, message in refused:
            with self.assertRaisesRegex(ValueError, message):
                parsed(settings=[setting])

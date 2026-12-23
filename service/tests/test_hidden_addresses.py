"""Secret addresses (`"secret": true` on a `url` field): stored and used, never given out."""

from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path
from typing import Any

from service.frame_service.plugins import addresses, hidden, values
from service.frame_service.plugins.manifest import ManifestError
from service.frame_service.plugins.values import InvalidValueError
from service.tests.api_support import ApiCase
from service.tests.plugin_support import JournalCase, ManagerRig, parsed, write_plugin
from tests.lib.waiting import wait_until

FIELDS = [
    {"key": "address", "type": "url", "network": True, "secret": True},
    {"key": "name", "type": "text"},
]
SETTINGS: list[dict[str, Any]] = [
    {
        "key": "calendars",
        "type": "list",
        "max": 3,
        "check": True,
        "item": "{name}",
        "fields": FIELDS,
    },
    {"key": "city", "type": "text"},
]
SOURCE = """
    def fetch(request):
        return {"data": {"count": len(request["settings"]["calendars"])}}

    def check(request):
        entry = dict(request["entry"])
        if entry["name"] == "refuse":
            return {"refused": "nothing"}
        if entry["name"] == "broken":
            raise RuntimeError("the check failed")
        return {"entry": {**entry, "name": entry["name"] or "Gefunden"}}
"""
TOKEN = "private-4711abcdef"  # noqa: S105 - invented, the secret this test follows
ADDRESS = f"https://cal.example.org/{TOKEN}/basic.ics?key={TOKEN}"
OTHER = "https://other.example.net/b.ics"


def entry(address: str = ADDRESS, name: str = "Familie") -> dict[str, str]:
    """Return one entry as a surface sends it."""
    return {"address": address, "name": name}


class HiddenAddressTest(JournalCase):
    """What the manager stores, gives to the data part and shows."""

    def setUp(self) -> None:
        """Write the plugin `cal` with a list of secret addresses."""
        super().setUp()
        self.rig = ManagerRig(self)
        messages = {"nothing": {"de": "Dort ist nichts."}}
        write_plugin(self.rig.plugins, "cal", SOURCE, settings=SETTINGS, messages=messages)
        self.manager = self.rig.build()

    def store(self, *entries: Any) -> None:
        self.manager.configure({"cal": {"enabled": True, "settings": {"calendars": list(entries)}}})

    def held(self) -> Any:
        return self.rig.secrets.of_plugin("cal").get("calendars")

    def shown(self) -> list[dict[str, str]]:
        view = self.manager.view("cal")
        manifest = view.entry.manifest
        shown = values.public(manifest, view.settings) if manifest else {}
        found: list[dict[str, str]] = shown["calendars"]
        return found

    def test_the_whole_list_lies_with_the_secrets(self) -> None:
        self.store(entry())
        self.assertEqual(self.held(), [entry()])
        self.assertNotIn(TOKEN, self.rig.paths.settings_file.read_text(encoding="utf-8"))
        self.assertNotIn("calendars", self.rig.store.get()["plugins"]["cal"].get("settings", {}))
        self.assertEqual(self.rig.paths.secrets_file.stat().st_mode & 0o777, 0o600)

    def test_a_surface_sees_a_handle_that_is_no_address(self) -> None:
        self.store(entry(), entry(OTHER, "Arbeit"))
        shown = self.shown()
        self.assertEqual([one["name"] for one in shown], ["Familie", "Arbeit"])
        self.assertNotIn("example", json.dumps(shown))
        for one in shown:
            with self.assertRaises(addresses.AddressError):
                addresses.checked(one["address"])

    def test_the_data_part_gets_the_address_and_reaches_its_host(self) -> None:
        self.store(entry())
        self.rig.step("cal")
        job = self.rig.executor.jobs[-1]
        self.assertEqual(job.own_hosts, ("cal.example.org",))
        self.assertEqual(job.request["settings"]["calendars"], [entry()])

    def test_handles_carry_the_address_through_moving_renaming_and_removing(self) -> None:
        self.store(entry(), entry(OTHER, "Arbeit"))
        first, second = self.shown()
        self.store(second, {**first, "name": "Zuhause"})
        self.assertEqual(self.held(), [entry(OTHER, "Arbeit"), entry(name="Zuhause")])
        self.store(self.shown()[1])
        self.assertEqual(self.held(), [entry(name="Zuhause")])
        with self.assertRaises(InvalidValueError):
            self.store(second)  # its address was removed: the handle leads nowhere any more
        self.assertEqual(self.held(), [entry(name="Zuhause")])
        self.store()
        self.assertEqual((self.held(), self.shown()), ([], []))

    def test_other_settings_leave_the_list_alone(self) -> None:
        self.store(entry())
        self.manager.configure({"cal": {"settings": {"city": "Musterstadt"}}})
        self.assertEqual(self.held(), [entry()])

    def test_the_same_address_typed_beside_its_handle_is_a_duplicate(self) -> None:
        self.store(entry())
        with self.assertRaises(InvalidValueError) as caught:
            self.store(*self.shown(), entry(name="Nochmal"))
        self.assertEqual(caught.exception.reason, addresses.DUPLICATE)

    def test_an_unknown_handle_or_nonsense_stores_nothing(self) -> None:
        self.store(entry())
        for wrong in (entry("kept:" + "0" * 32), entry(""), {"name": "x"}, "kept:", None, {}):
            with self.assertRaises(InvalidValueError, msg=repr(wrong)):
                self.store(wrong)
        self.assertEqual(self.held(), [entry()])

    def test_a_handle_is_read_with_the_list_that_holds_when_it_is_stored(self) -> None:
        """Two surfaces at once: a handle whose address the write before removed is refused."""
        self.store(entry())
        handle, inside, go_on = self.shown()[0], threading.Event(), threading.Event()
        refused: list[InvalidValueError] = []

        def removing(document: Any) -> None:
            inside.set()
            go_on.wait(5)
            document["plugins"]["cal"]["calendars"] = []

        def renaming() -> None:
            try:
                self.store({**handle, "name": "Neu"})
            except InvalidValueError as error:
                refused.append(error)

        first = threading.Thread(target=self.rig.secrets.change, args=(removing,))
        second = threading.Thread(target=renaming)
        first.start()
        self.assertTrue(inside.wait(5))
        second.start()
        second.join(0.2)  # it had time to read the list too early
        go_on.set()
        first.join(5)
        second.join(5)
        self.assertEqual((len(refused), self.held()), (1, []))

    def test_a_check_of_a_renamed_entry_answers_with_the_handle(self) -> None:
        self.store(entry())
        renamed = {**self.shown()[0], "name": "Neu"}
        self.assertEqual(self.manager.check("cal", "calendars", renamed), renamed)
        job = self.rig.executor.jobs[-1]
        self.assertEqual(job.request["entry"], entry(name="Neu"))
        self.assertEqual(job.own_hosts, ("cal.example.org",))
        typed = self.manager.check("cal", "calendars", entry(OTHER, ""))
        self.assertEqual(typed, entry(OTHER, "Gefunden"), "typed just now it is no news")

    def test_without_a_network_a_plugin_with_own_hosts_waits(self) -> None:
        self.manager.online = lambda: False
        self.store(entry())
        self.rig.step("cal")
        self.assertEqual(self.rig.executor.jobs, [])
        self.store()
        self.rig.step("cal")
        self.assertEqual(len(self.rig.executor.jobs), 1, "nothing to reach: it may say so")


class ChangedDescriptionTest(JournalCase):
    """An update of a plugin makes a field of its list a secret, or no secret any more."""

    def rig(self, secret: bool, **more: Any) -> tuple[ManagerRig, Any]:
        """Return a manager whose plugin `cal` declares the address as a secret or not."""
        rig = ManagerRig(self)
        self.describe(rig, secret, **more)
        return rig, rig.build()

    @staticmethod
    def describe(rig: ManagerRig, secret: bool, **more: Any) -> None:
        address: dict[str, Any] = {
            "key": "address",
            "type": "url",
            "network": True,
            "secret": secret,
        }
        described: dict[str, Any] = {**SETTINGS[0], "fields": [address, FIELDS[1]], **more}
        settings = [described]
        messages = {"nothing": {"de": "Dort ist nichts."}}
        shutil.rmtree(rig.plugins / "cal", ignore_errors=True)
        write_plugin(rig.plugins, "cal", SOURCE, settings=settings, messages=messages)

    @staticmethod
    def shown(manager: Any) -> list[dict[str, str]]:
        view = manager.view("cal")
        found: list[dict[str, str]] = values.public(view.entry.manifest, view.settings)["calendars"]
        return found

    def updated(self, before: bool, after: bool) -> tuple[ManagerRig, Any]:
        rig, manager = self.rig(before)
        entries = [entry(), entry(OTHER, "Arbeit")]
        manager.configure({"cal": {"settings": {"calendars": entries}}})
        self.describe(rig, after)
        return rig, rig.build()

    def test_a_list_that_became_secret_is_hidden_at_once_and_can_be_changed(self) -> None:
        rig, manager = self.updated(before=False, after=True)
        shown = self.shown(manager)
        self.assertNotIn(TOKEN, json.dumps(shown))
        renamed = {**shown[0], "name": "Neu"}
        self.assertEqual(manager.check("cal", "calendars", renamed), renamed)
        manager.configure({"cal": {"settings": {"calendars": [renamed]}}})
        self.assertEqual(rig.secrets.of_plugin("cal")["calendars"], [entry(name="Neu")])

    def test_written_again_it_leaves_the_settings_file(self) -> None:
        rig, manager = self.updated(before=False, after=True)
        self.assertIn(TOKEN, rig.paths.settings_file.read_text(encoding="utf-8"))
        manager.configure({"cal": {"settings": {"calendars": self.shown(manager)}}})
        self.assertNotIn(TOKEN, rig.paths.settings_file.read_text(encoding="utf-8"))
        self.assertEqual(len(self.shown(manager)), 2)

    def test_a_list_that_is_no_secret_any_more_shows_nothing_of_before(self) -> None:
        rig, manager = self.updated(before=True, after=False)
        self.assertEqual(self.shown(manager), [])
        manager.configure({"cal": {"settings": {"calendars": [entry(OTHER)]}}})
        self.assertEqual(self.shown(manager), [entry(OTHER)], "typed again it counts")
        self.assertNotIn("calendars", rig.secrets.of_plugin("cal"))
        self.describe(rig, True)
        self.assertEqual(len(self.shown(rig.build())), 1, "a secret again: the new list counts")

    def test_an_entry_of_the_default_can_be_renamed(self) -> None:
        plain = {"key": "address", "type": "url", "secret": True}
        rig, manager = self.rig(True, fields=[plain, FIELDS[1]], default=[entry()], check=False)
        renamed = {**self.shown(manager)[0], "name": "Neu"}
        manager.configure({"cal": {"settings": {"calendars": [renamed]}}})
        self.assertEqual(rig.secrets.of_plugin("cal")["calendars"], [entry(name="Neu")])


class RunningServiceTest(ApiCase):
    """In a running service the address is found nowhere but in the file of the secrets."""

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        """Put the plugin `cal` among the plugins of the user."""
        messages = {"nothing": {"de": "Dort ist nichts."}}
        folder = data_dir / "data/plugins"
        write_plugin(folder, "cal", SOURCE, settings=SETTINGS, messages=messages)

    def test_no_answer_no_file_and_no_log_line_holds_it(self) -> None:
        path = "/api/v2/plugins/cal"
        answers: list[Any] = []
        answers.append(self.post(path, {"settings": {"calendars": [entry()]}, "enabled": True}))
        self.assertEqual(answers[0][0], 200)
        kept = self.plugin("cal")["settings"]["calendars"][0]
        for name, expected in (("Neu", 200), ("refuse", 422), ("broken", 502)):
            asked = {"key": "calendars", "entry": {**kept, "name": name}}
            answers.append(self.post(f"{path}/check", asked))
            self.assertEqual(answers[-1][0], expected, name)
        twice = {"settings": {"calendars": [kept, entry(name="x")]}}
        answers.append(self.post(path, twice))
        self.assertEqual(answers[-1][1]["error"]["code"], "address_duplicate")
        answers.append(self.post(path, {"settings": {"calendars": [entry("http" + ADDRESS[5:])]}}))
        self.assertEqual(answers[-1][1]["error"]["code"], "address_not_https")
        self.assertTrue(wait_until(lambda: self.plugin("cal")["data"] == {"count": 1}, timeout=30))
        answers += [self.get("/api/v2/state"), self.get(f"{path}/describe")]
        self.assertNotIn(TOKEN, repr(answers))
        self.assertNotIn(TOKEN, json.dumps(self.stored_settings()))
        self.assertNotIn(TOKEN, self.stack.log())
        self.assertIn(TOKEN, json.dumps(self.stored_secrets()), "there it lies")


class DeclarationTest(JournalCase):
    """`secret` stands on an address, and the row of the entry never names that field."""

    def test_only_on_a_url_field(self) -> None:
        field = {"key": "name", "type": "text", "secret": True}
        with self.assertRaises(ManifestError):
            parsed(settings=[{"key": "k", "type": "list", "max": 2, "fields": [field]}])

    def test_the_row_must_not_name_it(self) -> None:
        for item in ({"item": "{name} {address}"}, {}):  # without a pattern: the first field
            setting = {"key": "k", "type": "list", "max": 2, "fields": FIELDS, **item}
            with self.assertRaises(ManifestError, msg=str(item)):
                parsed(settings=[setting])

    def test_a_plain_list_stays_as_it_is(self) -> None:
        plain = [{"key": "a", "type": "url", "network": True}]
        spec = parsed(settings=[{"key": "k", "type": "list", "max": 2, "fields": plain}]).settings[
            0
        ]
        self.assertFalse(hidden.is_hidden(spec))
        self.assertEqual(hidden.masked(spec, [{"a": OTHER}]), [{"a": OTHER}])

    def test_calendar_links_are_https(self) -> None:
        for given in ("webcal://cal.example.org/a.ics", "WEBCALS://cal.example.org/a.ics"):
            self.assertEqual(addresses.checked(given), "https://cal.example.org/a.ics")
        with self.assertRaises(addresses.AddressError):
            addresses.checked("webcal://192.168.1.1/a.ics")

"""Photos for plugins: the list a data part gets, what it costs and when it causes a fetch."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.app import App
from service.frame_service.paths import Paths
from service.frame_service.photos.library import CARD, INTERNAL
from service.frame_service.photos.store import PhotoStore
from service.frame_service.plugins import photo_access
from service.frame_service.plugins.photo_access import Access, PhotoAccess
from service.frame_service.plugins.worker import Inputs
from service.frame_service.presence import Presence
from service.tests import photo_samples as samples
from service.tests.photo_samples import BERLIN, BERLIN_DEGREES, tiff_block
from service.tests.plugin_support import CONTROLLED, GOOD, JournalCase, ManagerRig, write_plugin
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

TAKEN = "2024:05:06 10:11"
KEYS = {"id", "taken", "place", "lat", "lon"}
# A data part that tells how many photos it got and what the last one was.
COUNTING = """
    def fetch(request):
        photos = request["photos"]
        return {"data": {"count": len(photos), "last": photos[-1] if photos else None}}
"""
# A data part that takes its time, so that changes can pile up while it runs.
# Runs until the test lays the file `go` into its directory (at most ten seconds).
SLOW = """
    import os, time

    def fetch(request):
        for _ in range(1000):
            if os.path.exists("go"):
                break
            time.sleep(0.01)
        return {"data": {"count": len(request["photos"])}}
"""
SEARCHING = """
    def search(request):
        return {"results": [{"value": str(len(request["photos"])), "label": "photos"}]}
"""


def unix(text: str) -> int:
    """Return the Unix time of a local moment written `YYYY-MM-DD HH:MM`."""
    return int(time.mktime(time.strptime(text, "%Y-%m-%d %H:%M")))


def allowed(*names: str) -> Inputs:
    """Return inputs of a plugin that has these permissions."""
    return Inputs(True, {}, {}, "", names)


class FixedAccess(Access):
    """Photos a test decides: a version and a list for every plugin that may have them."""

    def __init__(self, count: int = 2) -> None:
        """Start with `count` invented photos in version 1."""
        self.number = 1
        self.entries = [
            {"id": f"{index:024x}", "taken": 1_700_000_000 + index, "place": "Brandenburger Tor",
             "lat": 52.51627, "lon": 13.37770}
            for index in range(count)
        ]  # fmt: skip

    def version(self, allowed: tuple[str, ...]) -> str:
        """Return the version for a plugin that may read the photos."""
        return str(self.number) if "photos" in allowed else ""

    def extras(self, inputs: Inputs) -> dict[str, Any]:
        """Return the list for a plugin that may read the photos."""
        return {"photos": self.entries if "photos" in inputs.allowed else []}


class ListCase(JournalCase):
    """A photo store with two photos on the card and one uploaded photo with a caption."""

    def setUp(self) -> None:
        super().setUp()
        self.root = temp_dir(self)
        self.paths = samples.paths_below(self.root)
        self.places = samples.RecordingPlaces(self.root, "Berlin")
        window = samples.open_window()
        self.store = PhotoStore(self.paths, samples.SIZES, window, self.places)
        for folder in (self.paths.card, self.paths.internal_photos, self.paths.metadata):
            folder.mkdir(parents=True)
        located = samples.jpeg_file(tiff=tiff_block(taken=TAKEN, position=BERLIN))
        (self.paths.card / "a.jpg").write_bytes(located)
        (self.paths.card / "b.png").write_bytes(samples.png_file(4, 3))
        self.upload("20240101-000000-000-x.jpg", {"place": "Am See", "date": "2020-02-29"})
        self.access = PhotoAccess(self.store, Presence(lambda: False))

    def upload(self, name: str, metadata: dict[str, Any]) -> None:
        (self.paths.internal_photos / name).write_bytes(samples.JPEG_START)
        (self.paths.metadata / f"{name}.json").write_text(json.dumps(metadata))
        self.store.details.clear()
        self.store.library.internal_changed()

    def reads(self) -> mock.Mock:
        """Count from now on how often the data of a photo is read from its file."""
        details = self.store.details
        patch = mock.patch.object(details, "raw", mock.Mock(wraps=details.raw))
        self.addCleanup(patch.stop)
        return patch.start()


class ListingTest(ListCase):
    """What the list says about a photo, and what it never says."""

    def test_every_photo_with_time_place_and_position_and_nothing_else(self) -> None:
        listed = self.access.listing()
        library = self.store.library
        photos = library.state().photos
        self.assertEqual(
            [entry["id"] for entry in listed], [library.photo_id(photo) for photo in photos]
        )
        self.assertTrue(all(set(entry) == KEYS for entry in listed))
        by_hand, located, bare = listed
        self.assertEqual(
            (by_hand["taken"], by_hand["place"], by_hand["lat"], by_hand["lon"]),
            (unix("2020-02-29 12:00"), "Am See", None, None),
        )
        self.assertEqual((located["taken"], located["place"]), (unix("2024-05-06 10:11"), "Berlin"))
        self.assertEqual((located["lat"], located["lon"]), BERLIN_DEGREES)
        self.assertEqual({bare[key] for key in KEYS - {"id"}}, {None})
        text = json.dumps(listed)
        for secret in (str(self.root), "a.jpg", "b.png", "20240101-000000"):
            self.assertNotIn(secret, text)

    def test_same_id_time_and_place_as_the_photo_list_of_the_api(self) -> None:
        details = self.store.details
        for photo, entry in zip(self.store.library.state().photos, self.access.listing()):
            caption = details.caption(photo, wait_s=0)
            self.assertEqual(
                (entry["taken"], entry["place"]), (caption.moment(), caption.place or None)
            )

    def test_place_names_are_never_waited_for(self) -> None:
        self.places.name = ""
        located = self.access.listing()[1]
        self.assertEqual((located["place"], located["lat"]), (None, BERLIN_DEGREES[0]))
        self.assertEqual({wait for _, _, wait in self.places.asked}, {0})
        self.places.name = "Berlin"
        self.assertEqual(self.access.listing()[1]["place"], "Berlin", "known later: there later")

    def test_position_that_is_no_position_is_left_out(self) -> None:
        for number, (latitude, longitude) in enumerate(((91, 0), (0, 181), ("north", 1))):
            name = f"20240102-00000{number}-000-x.jpg"
            self.upload(name, {"lat": latitude, "lon": longitude})
            entry = self.access.listing()[1]
            self.assertEqual((entry["lat"], entry["lon"], entry["place"]), (None, None, None))
            self.store.delete([name])
        self.upload("20240103-000000-000-x.jpg", {"lat": float("nan"), "lon": 1})
        self.assertIsNone(self.access.listing()[1]["lat"])

    def test_photo_that_went_while_listing_is_left_out(self) -> None:
        self.store.library.state()
        (self.paths.card / "b.png").unlink()
        self.assertEqual(len(self.access.listing()), 2)
        self.assertEqual(self.journal.getvalue(), "")


class CostTest(ListCase):
    """The list is built once per version. A new version reads only what is new."""

    def test_unchanged_list_reads_no_file_again(self) -> None:
        reads = self.reads()
        first = self.access.listing()
        self.assertEqual(reads.call_count, 3)
        self.assertEqual(self.access.listing(), first)
        self.assertEqual(reads.call_count, 3)

    def test_new_list_reads_only_new_and_newly_captioned_photos(self) -> None:
        self.access.listing()
        reads = self.reads()
        self.upload("20240104-000000-000-y.jpg", {"place": "Neu"})
        self.assertEqual(len(self.access.listing()), 4)
        read = [Path(call.args[0][1]).name for call in reads.call_args_list]
        self.assertEqual(read, ["20240104-000000-000-y.jpg"])
        self.store.label(["20240101-000000-000-x.jpg"], "Am Meer", "")
        self.assertEqual(self.access.listing()[0]["place"], "Am Meer")
        self.assertEqual(reads.call_count, 2)
        self.store.delete(["20240104-000000-000-y.jpg"])
        self.assertEqual(len(self.access.listing()), 3)
        self.assertEqual(reads.call_count, 2, "a photo that went needs no reading")

    def test_above_the_upper_bound_the_first_photos_are_listed(self) -> None:
        with mock.patch.object(photo_access, "MAX_LISTED", 2):
            listed = self.access.listing()
        library = self.store.library
        photos = library.state().photos
        self.assertEqual(
            [entry["id"] for entry in listed], [library.photo_id(photo) for photo in photos[:2]]
        )
        self.assertEqual((photos[0][0], photos[1][0]), (INTERNAL, CARD), "uploaded photos first")
        self.assertIn("plugins get the first 2 of 3 photos", self.journal.getvalue())

    def test_version_and_list_only_with_the_permission(self) -> None:
        version = self.store.library.state().version
        self.assertEqual(self.access.version(("photos",)), version)
        self.assertEqual(self.access.version(("slideshow",)), "")
        self.assertEqual(len(self.access.extras(allowed("photos"))["photos"]), 3)
        reads = self.reads()
        nothing: dict[str, Any] = {"photos": [], "current_photo": None}
        self.assertEqual(self.access.extras(allowed("current_photo")), nothing)
        self.assertEqual(Access().extras(allowed("photos", "current_photo")), nothing)
        self.assertEqual(reads.call_count, 0)


class RequestTest(JournalCase):
    """What the manager hands the data parts, and when the photo list makes it fetch."""

    def setUp(self) -> None:
        super().setUp()
        self.rig = ManagerRig(self)
        write_plugin(self.rig.plugins, "album", CONTROLLED, uses=["photos"])
        write_plugin(self.rig.plugins, "plain", CONTROLLED)
        (self.rig.plugins / "album" / "answer.json").write_text(json.dumps(GOOD))
        (self.rig.plugins / "plain" / "answer.json").write_text(json.dumps(GOOD))
        self.manager = self.rig.build()
        self.access = self.manager.access = FixedAccess()
        self.manager.configure({"album": {"enabled": True}, "plain": {"enabled": True}})

    def test_photos_only_for_a_plugin_that_names_them_and_may_have_them(self) -> None:
        self.rig.step("album")
        self.rig.step("plain")
        self.assertEqual(self.rig.seen("album")["photos"], self.access.entries)
        self.assertEqual(self.rig.seen("plain")["photos"], [])
        self.manager.configure({"album": {"allow": {"photos": False}}})
        self.rig.step("album")
        self.assertEqual(self.rig.seen("album")["photos"], [])

    def test_without_anything_wired_the_key_is_there_and_empty(self) -> None:
        self.manager.access = Access()
        self.rig.step("album")
        self.assertEqual(self.rig.seen("album")["photos"], [])

    def test_changed_list_is_a_changed_input_for_those_who_get_it(self) -> None:
        self.rig.step("album")
        self.rig.step("plain")
        self.access.number += 1
        self.manager.reconsider()
        self.rig.step("album")
        self.rig.step("plain")
        self.assertEqual([job.directory.name for job in self.rig.executor.jobs].count("album"), 2)
        self.assertEqual([job.directory.name for job in self.rig.executor.jobs].count("plain"), 1)
        self.assertTrue(self.rig.seen("album")["changed"])
        self.rig.step("album")
        self.assertEqual(len(self.rig.executor.jobs), 3, "the same list: no further fetch")

    def test_search_gets_the_photos_too(self) -> None:
        settings = [{"key": "pick", "type": "search"}]
        write_plugin(self.rig.plugins, "finder", SEARCHING, uses=["photos"], settings=settings)
        manager = self.rig.build()
        manager.access = FixedAccess(3)
        self.assertEqual(manager.search("finder", "pick", "any")[0]["value"], "3")


class BurstTest(JournalCase):
    """Many changes of the list in a row: one fetch at a time, the rest collapse into one."""

    def test_changes_during_a_fetch_cause_one_more_fetch(self) -> None:
        rig = ManagerRig(self)
        write_plugin(rig.plugins, "album", SLOW, uses=["photos"])
        manager = rig.build()
        access = manager.access = FixedAccess()
        manager.configure({"album": {"enabled": True}})
        worker = manager._workers["album"]
        running = threading.Thread(target=worker.run, daemon=True)
        running.start()
        self.assertTrue(wait_until(lambda: len(rig.executor.jobs) == 1, timeout=10))
        for _ in range(8):  # eight uploads while the first fetch is still running
            access.number += 1
            manager.reconsider()
            time.sleep(0.02)
        self.assertEqual(len(rig.executor.jobs), 1, "one fetch runs at a time")
        (worker.files_dir / "go").write_text("")
        self.assertTrue(wait_until(lambda: len(rig.executor.jobs) == 2, timeout=10))
        self.assertTrue(wait_until(lambda: worker.state.status == "ok", timeout=10))
        time.sleep(1.0)
        self.assertEqual(len(rig.executor.jobs), 2, "eight changes, one fetch for all of them")


class StarterTest(JournalCase):
    """The longest list passes through the starter within its limits."""

    def test_list_of_the_upper_bound_reaches_the_data_part(self) -> None:
        rig = ManagerRig(self)
        write_plugin(rig.plugins, "album", COUNTING, uses=["photos"])
        manager = rig.build()
        access = manager.access = FixedAccess(photo_access.MAX_LISTED)
        size = len(json.dumps(access.entries))
        self.assertGreater(size, 2_000_000, "the order is larger than any answer may be")
        manager.configure({"album": {"enabled": True}})
        rig.step("album")
        state = manager.view("album").state
        self.assertEqual((state.status, self.journal.getvalue()), ("ok", ""))
        self.assertEqual(state.data, {"count": photo_access.MAX_LISTED, "last": access.entries[-1]})


class WiringTest(JournalCase):
    """The service as a whole: a change of the photos reaches the plugin that reads them."""

    def setUp(self) -> None:
        super().setUp()
        root = temp_dir(self)
        plugins = root / "plugins"
        write_plugin(plugins, "album", COUNTING, uses=["photos"])
        with mock.patch.dict(
            os.environ, {"ALUDRA_TEST": str(root), "ALUDRA_PLUGINS": str(plugins)}
        ):
            self.app = App(Paths.from_environment())
        self.app.paths.internal_photos.mkdir(parents=True)
        self.app.plugins.configure({"album": {"enabled": True}})
        self.worker = self.app.plugins._workers["album"]

    def count(self) -> int:
        data = self.worker.state.data
        return int(data["count"]) if data else -1

    def test_upload_and_deletion_are_fetched_without_waiting_for_the_interval(self) -> None:
        self.worker.step()
        self.assertEqual(self.count(), 0)
        name = "20240101-000000-000-x.jpg"
        (self.app.paths.internal_photos / name).write_bytes(samples.JPEG_START)
        self.app.photos.label([name], "Am See", "")
        self.assertTrue(self.worker._pace._wake.is_set(), "the worker is told to look")
        self.worker.step()
        self.assertEqual(self.count(), 1)
        last = (self.worker.state.data or {})["last"]
        self.assertEqual((last["place"], set(last)), ("Am See", KEYS))
        self.app.photos.delete([name])
        self.worker.step()
        self.assertEqual(self.count(), 0)

"""Place names arrive in the background, from a mock of the source."""

from __future__ import annotations

import contextlib
import io
import json
import threading
import time
import unittest
from typing import Any, Callable, ClassVar, TypeVar
from unittest import mock

from service.frame_service import journal
from service.frame_service.photos import place_requests
from service.frame_service.photos import places as places_module
from service.frame_service.photos.details import PhotoDetails
from service.frame_service.photos.library import INTERNAL
from service.frame_service.photos.places import Pace, PlaceNames
from service.frame_service.write_window import WriteWindow
from tests.lib.mock_sources import PLACE_NAME, MockSources
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

Result = TypeVar("Result")
# A caller that may wait is told to wait up to PATIENT_S. "At once" means it was not kept
# waiting, so far less than that. WAIT_S is what the caption of a photo waits for a name.
PATIENT_S = 8.0
AT_ONCE = 4.0
WAIT_S = 1.8


def timed(call: Callable[[], Result]) -> tuple[Result, float]:
    """Return the result of `call` and how many seconds it took."""
    started = time.monotonic()
    result = call()
    return result, time.monotonic() - started


class PlacesCase(unittest.TestCase):
    """A cache of place names with its worker, asking a mock source."""

    retry_base_s: ClassVar[float] = 3.0
    # The tests of the waiting take a second between requests. The frame itself takes far more.
    spacing_s: ClassVar[float] = 1.0
    per_day: ClassVar[int] = 1000
    worker: ClassVar[bool] = True

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        journal._last_note.clear()
        # these tests read the file right after each answer (the writing together has its own)
        patch = mock.patch.object(places_module, "SAVE_AFTER_S", 0.0)
        patch.start()
        self.addCleanup(patch.stop)
        self.mock = MockSources()
        self.addCleanup(self.mock.close)
        self.store = self.folder / "data" / "place-names.json"
        self.count_store = self.store.with_name("place-requests.json")
        self.places = self.new_places()
        if self.worker:
            self.start_worker(self.places)

    def new_places(self) -> PlaceNames:
        window = WriteWindow(active=False)
        source = f"{self.mock.url}/nominatim"
        pace = Pace(self.spacing_s, self.per_day, self.retry_base_s)
        return PlaceNames(self.store, self.count_store, window, source, pace, lambda: ("de", "de"))

    def start_worker(self, places: PlaceNames) -> None:
        # the worker is an endless loop that ends with the process
        threading.Thread(target=places.run, daemon=True).start()

    def lookups(self) -> int:
        return len(self.mock.requests("/nominatim"))

    def answer(self, **address: str) -> None:
        """Let the source answer with this address from now on."""
        self.mock.replaced = {"/nominatim": json.dumps({"address": address}).encode()}

    def stored(self) -> dict[str, str]:
        if not self.store.exists():
            return {}
        content: dict[str, str] = json.loads(self.store.read_text(encoding="utf-8"))
        return content


class PlaceNameTest(PlacesCase):
    """Place names never block the caller for long."""

    def test_unknown_then_known(self) -> None:
        name, seconds = timed(lambda: self.places.name_for(52.52, 13.4))
        self.assertEqual(name, "", "unknown place without waiting")
        self.assertLess(seconds, AT_ONCE)
        name, seconds = timed(lambda: self.places.name_for(52.52, 13.4, PATIENT_S))
        self.assertEqual(name, PLACE_NAME, "with waiting: the name comes from the background")
        self.assertLess(seconds, PATIENT_S)
        name, seconds = timed(lambda: self.places.name_for(52.5201, 13.4002))
        self.assertEqual(name, PLACE_NAME, "the same region afterwards from memory")
        self.assertLess(seconds, AT_ONCE)
        expected = {"52.52,13.40": PLACE_NAME}
        wait_until(lambda: self.stored() == expected, timeout=5)
        self.assertEqual(self.stored(), expected)
        self.assertEqual([path.name for path in self.store.parent.glob(".*")], [])
        self.assertEqual(self.lookups(), 1)

    def test_slow_source(self) -> None:
        self.mock.slow = ["/nominatim"]
        metadata = self.folder / "meta"
        metadata.mkdir()
        raw = {"lat": 48.14, "lon": 11.58, "taken": "2024:05:06 10:11"}
        (metadata / "x.jpg.json").write_text(json.dumps(raw))
        details = PhotoDetails(metadata, self.places)
        photo = (INTERNAL, "/somewhere/x.jpg")
        caption, seconds = timed(lambda: details.caption(photo))
        self.assertTrue(1.5 < seconds < 8, f"waits about 1.8 s for a slow place ({seconds:.2f})")
        self.assertEqual(caption.place, "")
        self.assertEqual(
            time.strftime("%d.%m.%Y %H:%M", caption.taken or time.gmtime(0)), "06.05.2024 10:11"
        )
        wait_until(lambda: self.places.name_for(48.14, 11.58), timeout=10)
        caption, seconds = timed(lambda: details.caption(photo))
        self.assertEqual(caption.place, PLACE_NAME, "the next time the photo is shown")
        self.assertLess(seconds, AT_ONCE)

    def test_many_at_once(self) -> None:
        names: list[str] = []

        def ask(number: int) -> None:
            names.append(self.places.name_for(10.0 + number, 20.0, WAIT_S))

        threads = [threading.Thread(target=ask, args=(number,)) for number in range(6)]
        started = time.monotonic()
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertLess(time.monotonic() - started, 5, "everyone is back after 1.8 s at most")
        self.assertEqual(len(names), 6)
        wait_until(lambda: self.lookups() >= 6, timeout=20)
        time.sleep(1.5)  # a seventh lookup would show up now
        times = [seconds for seconds, _ in self.mock.requests("/nominatim")]
        gaps = [round(later - earlier, 2) for earlier, later in zip(times, times[1:])]
        self.assertEqual(len(times), 6, "one request per region")
        self.assertGreaterEqual(min(gaps), 0.9, f"the requests keep their distance: {gaps}")
        known = [self.places.name_for(10.0 + number, 20.0) for number in range(6)]
        self.assertEqual(known, [PLACE_NAME] * 6)
        self.assertEqual(len(self.stored()), 6)

    def test_callers_return_after_their_waiting_time(self) -> None:
        self.mock.slow = ["/nominatim"]
        durations: list[float] = []

        def ask(number: int) -> None:
            durations.append(timed(lambda: self.places.name_for(10.0 + number, 20.0, WAIT_S))[1])

        threads = [threading.Thread(target=ask, args=(number,)) for number in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertLess(max(durations), 5, durations)

    def test_failure_is_remembered(self) -> None:
        self.mock.broken = ["/nominatim"]
        output = io.StringIO()

        def seconds_for(latitude: float) -> float:
            return timed(lambda: self.places.name_for(latitude, 30.0, PATIENT_S))[1]

        with contextlib.redirect_stdout(output):
            name = self.places.name_for(30.0, 30.0, PATIENT_S)
            durations = [seconds_for(31.0 + number) for number in range(20)]
        self.assertEqual(name, "")
        self.assertLess(max(durations), AT_ONCE, "after a failure nobody waits")
        self.assertEqual(self.lookups(), 1, "... and nothing is asked")
        self.assertEqual(output.getvalue().count("place name: "), 1)
        self.assertEqual(self.stored(), {})
        self.mock.broken = []
        found = wait_until(lambda: self.places.name_for(30.0, 30.0, PATIENT_S) == PLACE_NAME, 10)
        self.assertTrue(found, "after the pause the source is asked again")

    def test_names_of_the_source(self) -> None:
        self.answer(
            village="Musterdorf", county="Kreis Muster", country_code="de", country="Deutschland"
        )
        self.assertEqual(self.places.name_for(1.0, 1.0, 5), "Musterdorf")
        self.answer(town="Petiteville", country_code="fr", country="Frankreich")
        self.assertEqual(self.places.name_for(2.0, 2.0, 5), "Petiteville, Frankreich")
        self.answer(road="Feldweg", country_code="de", country="Deutschland")
        self.assertEqual(self.places.name_for(3.0, 3.0, 5), "", "no place in the answer")
        wait_until(lambda: len(self.stored()) == 3, timeout=5)
        name, seconds = timed(lambda: self.places.name_for(3.0, 3.0, 5))
        self.assertEqual(
            (name, self.lookups()), ("", 3), "a region without a name is not asked again"
        )
        self.assertLess(seconds, AT_ONCE)

    def test_store_that_cannot_be_written(self) -> None:
        self.store.parent.write_text("a file where the directory should be")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            name = self.places.name_for(52.52, 13.4, 5)
            wait_until(lambda: "store place names: " in output.getvalue(), timeout=5)
            self.assertEqual(name, PLACE_NAME, "the name is valid until the restart anyway")
            self.assertIn("store place names: ", output.getvalue())
            self.store.parent.unlink()
            self.places.close()
        self.assertEqual(list(self.stored().values()), [PLACE_NAME], "written when it can be")


class PaceTest(PlacesCase):
    """A large collection is read in slowly: far apart, and only so many requests a day."""

    spacing_s: ClassVar[float] = 30.0

    def test_pace_of_the_frame_keeps_the_policy_of_the_source(self) -> None:
        # At most 4 requests per minute for what runs long or regularly (docs/data-sources.md).
        self.assertGreaterEqual(places_module.REQUEST_SPACING_S, 60 / 4)
        self.assertEqual(Pace().spacing_s, places_module.REQUEST_SPACING_S)
        asking_s = Pace().per_day * places_module.REQUEST_SPACING_S
        self.assertLess(asking_s, 3 * 3600, "a day of requests is a matter of a few hours")

    def test_nobody_waits_for_a_request_that_is_not_due_in_time(self) -> None:
        self.assertEqual(self.places.name_for(1.0, 1.0, PATIENT_S), PLACE_NAME, "the first at once")
        name, seconds = timed(lambda: self.places.name_for(2.0, 2.0, PATIENT_S))
        self.assertEqual(name, "", "the next request is half a minute away")
        self.assertLess(seconds, AT_ONCE)
        self.assertIn("2.00,2.00", self.places._waiting, "it is queued all the same")
        time.sleep(1.5)  # a second lookup would show up now
        self.assertEqual(self.lookups(), 1)


class DailyLimitTest(PlacesCase):
    """The requests of a day are limited. What is left over follows on the next day."""

    spacing_s: ClassVar[float] = 0.05
    per_day: ClassVar[int] = 2

    def setUp(self) -> None:
        super().setUp()
        self.day = "2026-06-24"
        patches: tuple[Any, ...] = (
            mock.patch.object(place_requests, "_today", lambda: self.day),
            mock.patch.object(places_module, "DAY_USED_UP_PAUSE_S", 0.2),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def names(self, places: PlaceNames) -> list[str]:
        return [places.name_for(float(number), 0.0, 1.0) for number in range(4)]

    def test_limit_of_a_day_and_the_rest_on_the_next(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(self.names(self.places), [PLACE_NAME, PLACE_NAME, "", ""])
            time.sleep(0.6)  # further lookups would show up now
            self.assertEqual(self.lookups(), 2)
            self.assertEqual(self.places._waiting, {}, "nothing piles up for tomorrow")
        self.assertEqual(output.getvalue().count("requests of today are used up"), 1)
        self.day = "2026-06-25"
        found = wait_until(lambda: self.places.name_for(2.0, 0.0, 1.0) == PLACE_NAME, 5)
        self.assertTrue(found, "a new day, new requests")
        self.assertEqual(self.places.name_for(0.0, 0.0), PLACE_NAME, "what is known stays")
        self.assertEqual(self.lookups(), 3)

    def test_count_of_the_day_survives_a_restart(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.names(self.places)
            wait_until(lambda: self.lookups() == 2, timeout=5)
            self.assertEqual(
                json.loads(self.count_store.read_text()), {"day": self.day, "count": 2}
            )
            restarted = self.new_places()
            self.start_worker(restarted)
            self.assertEqual(self.names(restarted), [PLACE_NAME, PLACE_NAME, "", ""])
            time.sleep(0.6)
        self.assertEqual(self.lookups(), 2, "the restarted frame does not begin its day anew")

    def test_failed_requests_count(self) -> None:
        self.mock.broken = ["/nominatim"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.places.name_for(1.0, 1.0, 1.0)
            wait_until(self.count_store.exists, timeout=5)
            self.places.close()
        self.assertEqual(json.loads(self.count_store.read_text())["count"], 1)

    def test_unusable_count_file_begins_at_zero(self) -> None:
        self.store.parent.mkdir(exist_ok=True)
        for content in ('{"day": "2026-06-24", "count": "viele"}', '{"day": 5, "count": -3}', "[1"):
            self.count_store.write_text(content)
            window = WriteWindow(active=False)
            with contextlib.redirect_stdout(io.StringIO()):
                count = place_requests.DailyCount(self.count_store, window, 2)
                self.assertFalse(count.used_up(), content)


class ChoiceTest(PlacesCase):
    """The user can switch the lookup off and name another service."""

    spacing_s: ClassVar[float] = 0.05

    def test_switched_off_nothing_is_asked_and_known_names_stay(self) -> None:
        self.assertEqual(self.places.name_for(1.0, 1.0, PATIENT_S), PLACE_NAME)
        self.places.enabled = False
        name, seconds = timed(lambda: self.places.name_for(2.0, 2.0, PATIENT_S))
        self.assertEqual(name, "")
        self.assertLess(seconds, AT_ONCE, "nobody waits for a name that is not asked for")
        time.sleep(0.4)  # a request would show up now
        self.assertEqual((self.lookups(), self.places._waiting), (1, {}))
        self.assertEqual(self.places.name_for(1.0, 1.0), PLACE_NAME, "known names are shown")
        self.places.enabled = True
        self.assertEqual(self.places.name_for(2.0, 2.0, PATIENT_S), PLACE_NAME)

    def test_switched_off_while_regions_wait(self) -> None:
        slow = self.new_places()  # no worker yet: the regions pile up
        for number in range(3):
            slow.name_for(float(number), 5.0)
        slow.enabled = False
        self.start_worker(slow)
        self.assertTrue(wait_until(lambda: not slow._waiting, timeout=5))
        self.assertEqual(self.lookups(), 0)

    def test_another_service_is_asked_instead(self) -> None:
        self.mock.replaced = {
            "/eigener-dienst": json.dumps({"address": {"town": "Eigenort"}}).encode()
        }
        self.places.service = f"{self.mock.url}/eigener-dienst"
        self.assertEqual(self.places.name_for(3.0, 3.0, PATIENT_S), "Eigenort")
        self.places.service = ""
        self.assertEqual(self.places.name_for(4.0, 4.0, PATIENT_S), PLACE_NAME)
        self.assertEqual(len(self.mock.requests("/eigener-dienst")), 1)
        self.assertEqual(self.lookups(), 1)


class ResumeTest(PlacesCase):
    """The pause after a failure ends early when the network is back."""

    retry_base_s: ClassVar[float] = 600.0

    def test_resume(self) -> None:
        self.mock.broken = ["/nominatim"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.places.name_for(30.0, 30.0, 5), "")
        self.mock.broken = []
        name, seconds = timed(lambda: self.places.name_for(30.0, 30.0, 5))
        self.assertEqual(name, "", "the pause of ten minutes is still running")
        self.assertLess(seconds, AT_ONCE)
        self.places.resume()
        self.assertEqual(self.places.name_for(30.0, 30.0, 5), PLACE_NAME)
        self.assertEqual(self.lookups(), 2)


class OfflineTest(PlacesCase):
    """Without a way into the network nothing is asked and nothing reported."""

    def test_waits_for_the_network(self) -> None:
        self.places.online = lambda: False
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            name, seconds = timed(lambda: self.places.name_for(30.0, 30.0, 5))
            time.sleep(0.3)  # a request would show up now
        self.assertEqual((name, self.lookups(), output.getvalue()), ("", 0, ""))
        self.assertLess(seconds, AT_ONCE)
        self.places.online = lambda: True
        self.assertEqual(self.places.name_for(30.0, 30.0, 5), PLACE_NAME)


class StoredNamesTest(PlacesCase):
    """What the cache does without its worker: reading the file and queueing."""

    worker: ClassVar[bool] = False

    def test_stored_names_need_no_request(self) -> None:
        self.store.parent.mkdir()
        recent = time.time() - 3600
        stored = {"10.00,20.00": "Altort", "1.00,1.00": recent, "2.00,2.00": "x" * 500}
        self.store.write_text(json.dumps(stored))
        places = self.new_places()
        self.assertEqual(places.name_for(10.004, 19.996, 5), "Altort")
        self.assertEqual(places.name_for(1.0, 1.0), "", "nothing found an hour ago")
        self.assertEqual(len(places.name_for(2.0, 2.0)), places_module.NAME_MAX)
        self.assertEqual((self.lookups(), places._waiting), (0, {}))

    def test_damaged_store_counts_as_empty(self) -> None:
        self.store.parent.mkdir()
        self.store.write_text('{"10.00,20.00": "Alt')
        with contextlib.redirect_stdout(io.StringIO()):
            name, seconds = timed(lambda: self.new_places().name_for(10.0, 20.0, 0.3))
        self.assertEqual(name, "")
        self.assertTrue(0.3 <= seconds < 0.3 + AT_ONCE, seconds)

    def test_queue_is_limited(self) -> None:
        with mock.patch.object(places_module, "MAX_WAITING", 3):
            for number in range(5):
                self.assertEqual(self.places.name_for(float(number), 0.0), "")
            name, seconds = timed(lambda: self.places.name_for(4.0, 0.0, 5))
        self.assertEqual(sorted(self.places._waiting), ["0.00,0.00", "1.00,0.00", "2.00,0.00"])
        self.assertEqual(name, "")
        self.assertLess(seconds, AT_ONCE, "a full queue is no reason to wait")

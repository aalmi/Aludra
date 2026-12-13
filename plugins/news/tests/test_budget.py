"""The interface of tagesschau.de is asked at most `hourly_limit` times an hour, come what may."""

from __future__ import annotations

import contextlib
import io
import json
import os
import unittest
from typing import Any

from plugins.news import budget, catalog, source, state
from plugins.news.tests import support
from plugins.news.tests.support import BBC, FRANCE24, HEISE

TAGESSCHAU = "https://www.tagesschau.de/api2u/"
LIMIT_OF_THE_TERMS = 60
SECTIONS_PER_RUN = len(support.TAGESSCHAU)
MAX_PER_HOUR = catalog.by_id()["tagesschau-headlines"].operator.hourly_limit or 0
DESCRIPTION = json.loads(catalog.FILE.with_name("plugin.json").read_text(encoding="utf-8"))
MOST_CHOSEN = next(entry["max"] for entry in DESCRIPTION["settings"] if entry["key"] == "sources")


class BudgetTest(support.NewsCase):
    """Runs that come far too often (a fault, a service that restarts them) stay within the hour."""

    def asked(self) -> int:
        return sum(url.startswith(TAGESSCHAU) for url in self.net.requests)

    def run_fresh(self, seconds_later: int = 0) -> dict[str, Any]:
        """Run without anything from before, as if the service had lost its state."""
        self.clock.unix += seconds_later
        return self.fetch()

    def use_up(self) -> None:
        for _ in range(MAX_PER_HOUR // SECTIONS_PER_RUN):
            self.run_fresh(seconds_later=30)
            self.assertEqual(self.asked(), SECTIONS_PER_RUN)

    def test_limit_leaves_room_below_the_terms(self) -> None:
        # One restart of the device forgets the note. Its first run asks every section once.
        # The user chooses at most MOST_CHOSEN sources, all of them sections of tagesschau.de.
        sections = MOST_CHOSEN
        self.assertLessEqual(MAX_PER_HOUR + sections, LIMIT_OF_THE_TERMS)
        regular = sections * 3600 // state.REFRESH_S
        self.assertGreaterEqual(MAX_PER_HOUR, 2 * regular, "room for repeated requests")

    def test_no_request_beyond_the_limit_within_an_hour(self) -> None:
        self.use_up()
        result = self.run_fresh(seconds_later=30)
        self.assertEqual(self.asked(), 0, "the hour is used up")
        feeds = [HEISE, BBC, FRANCE24]
        self.assertEqual(self.net.source_requests(), feeds, "the feeds go on")
        self.assertNotIn("incomplete", result, "nothing to repeat soon")
        self.assertTrue(result["data"]["categories"]["tech"])
        headlines = result["data"]["categories"]["headlines"]
        self.assertNotIn("tagesschau", {item["source"] for item in headlines})

    def test_asked_again_when_the_oldest_request_is_an_hour_old(self) -> None:
        self.use_up()
        first_request = int(self.clock.unix) - 30 * (MAX_PER_HOUR // SECTIONS_PER_RUN - 1)
        result = self.run_fresh(seconds_later=30)
        data = result["data"]
        wait = first_request + budget.HOUR_S - int(self.clock.unix)
        self.assertEqual(result["next_s"], min(wait, state.REFRESH_S))
        self.clock.unix += wait - 1
        self.fetch(data)
        self.assertEqual(self.asked(), 0, "one second too early")
        self.clock.unix += 1
        self.fetch(data)
        self.assertEqual(
            self.asked(), SECTIONS_PER_RUN, "the requests of the first run are an hour old"
        )

    def test_failed_requests_count_as_well(self) -> None:
        self.net.fail_all_sources()
        for _ in range(MAX_PER_HOUR // SECTIONS_PER_RUN):
            with self.assertRaises(source.NewsError):
                self.run_fresh(seconds_later=30)
            self.assertEqual(self.asked(), SECTIONS_PER_RUN)
        with self.assertRaises(source.NewsError):
            self.run_fresh(seconds_later=30)
        self.assertEqual(self.asked(), 0)

    @unittest.skipIf(os.geteuid() == 0, "root writes into every folder")
    def test_a_request_that_cannot_be_noted_is_not_made_and_the_feeds_go_on(self) -> None:
        self.files_dir.chmod(0o500)
        self.addCleanup(self.files_dir.chmod, 0o700)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            result = self.fetch()
        self.assertEqual(self.asked(), 0, "not noted, not asked")
        self.assertIn("not noted, so not made", said.getvalue())
        self.assertTrue(
            any(url.startswith(HEISE) for url in self.net.requests), "the feeds are read"
        )
        self.assertTrue(result["data"]["categories"]["tech"], "the news of the feeds are there")

    def test_note_survives_the_tidying_of_the_pictures(self) -> None:
        self.fetch()
        noted = json.loads((self.files_dir / support.BUDGET_FILE).read_text())
        self.assertEqual(noted, [support.now()] * SECTIONS_PER_RUN)

    def test_regular_operation_never_touches_the_limit(self) -> None:
        chosen = (*support.TAGESSCHAU, "tagesschau-regional-be", "tagesschau-regional-hh")
        data = self.fetch(sources=chosen)["data"]
        for _ in range(12):  # four hours, every 20 minutes
            self.clock.unix += state.REFRESH_S
            data = self.fetch(data, sources=chosen)["data"]
            self.assertEqual(self.asked(), SECTIONS_PER_RUN + 2)


class NoteTest(support.NewsCase):
    """What the note of the requests may hold, and what counts."""

    def write(self, content: object) -> None:
        (self.files_dir / support.BUDGET_FILE).write_text(json.dumps(content))

    def free(self) -> int:
        counter = budget.Budget(self.files_dir, support.now(), "tagesschau", MAX_PER_HOUR)
        return sum(counter.take(support.now()) for _ in range(MAX_PER_HOUR + 5))

    def test_without_a_note_the_whole_hour_is_free(self) -> None:
        self.assertEqual(self.free(), MAX_PER_HOUR)

    def test_only_the_last_hour_counts(self) -> None:
        now = support.now()
        self.write([now - 3600, now - 3599, now - 1, now])
        self.assertEqual(self.free(), MAX_PER_HOUR - 3)

    def test_times_ahead_of_the_clock_count_for_an_hour_from_now(self) -> None:
        now = support.now()
        self.write([now + 86_400] * MAX_PER_HOUR)
        counter = budget.Budget(self.files_dir, now, "tagesschau", MAX_PER_HOUR)
        self.assertFalse(counter.take(now))
        self.assertEqual(counter.wait_s(now), budget.HOUR_S)

    def test_unusable_notes_count_as_none(self) -> None:
        for content in ({"a": 1}, "text", [True, "7", None, 1.5], []):
            with self.subTest(content=content):
                self.write(content)
                self.assertEqual(self.free(), MAX_PER_HOUR)
        (self.files_dir / support.BUDGET_FILE).write_bytes(b"\xff{")
        self.assertEqual(self.free(), MAX_PER_HOUR)

    def test_more_entries_than_the_limit_grant_nothing(self) -> None:
        self.write([support.now() - 5] * 500)
        self.assertEqual(self.free(), 0)


class OperatorTest(unittest.TestCase):
    """The limit belongs to the operator: every one of its sources counts against the same hour."""

    def test_sources_of_one_operator_share_its_limit(self) -> None:
        limits = {(s.operator.id, s.operator.hourly_limit) for s in catalog.sources()}
        self.assertEqual(len(limits), len({operator for operator, _ in limits}))
        self.assertEqual(budget.file_name("tagesschau"), "tagesschau-requests.json")

    def test_the_most_sources_a_user_may_choose_fit_into_the_hour_of_every_operator(self) -> None:
        for known in catalog.sources():
            limit = known.operator.hourly_limit
            if limit is not None:
                regular = MOST_CHOSEN * 3600 // state.REFRESH_S
                self.assertGreaterEqual(limit, 2 * regular, known.operator.id)

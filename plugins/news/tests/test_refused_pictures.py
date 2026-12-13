"""Pictures that may not be stored are remembered and not downloaded at every run."""

from __future__ import annotations

import json

from plugins.news import pictures, refused
from plugins.news.tests import support
from tests.lib import plugin_testing

NO_PICTURE = b"<html>Nicht gefunden</html>"
TOO_LARGE = b"\xff\xd8\xff" + bytes(pictures.MAX_BYTES)


class RefusedTest(support.NewsCase):
    """What arrived and was refused is asked for again after hours, or never."""

    def later(self, previous: dict[str, object], seconds: int) -> list[str]:
        """Run again that much later with the same news. Return the requests for pictures."""
        self.clock.unix += seconds
        self.fetch(previous)
        return self.net.picture_requests()

    def noted(self) -> dict[str, int]:
        noted: dict[str, int] = json.loads((self.files_dir / refused.FILE_NAME).read_text())
        return noted

    def test_a_refused_picture_is_not_downloaded_again_at_the_next_run(self) -> None:
        self.net.pictures = NO_PICTURE
        first = self.fetch()
        asked = self.net.picture_requests()
        self.assertTrue(asked)
        self.assertEqual(set(self.noted()), {pictures.file_name(address) for address in asked})
        self.assertEqual(self.later(first["data"], 600), [])
        self.assertEqual(self.later(first["data"], 600), [], "the list outlives a run")

    def test_it_is_asked_for_again_after_some_hours(self) -> None:
        self.net.pictures = NO_PICTURE
        first = self.fetch()
        asked = self.net.picture_requests()
        self.net.pictures = support.JPEG
        self.assertEqual(self.later(first["data"], refused.RETRY_AFTER_S - 60), [])
        self.assertEqual(sorted(self.later(first["data"], 120)), sorted(asked))
        self.assertEqual(self.noted(), {}, "stored now")

    def test_a_picture_beyond_the_size_limit_is_never_asked_for_again(self) -> None:
        self.net.pictures = TOO_LARGE
        first = self.fetch()
        self.assertNotIn("incomplete", first, "asking again soon would bring the same")
        self.assertTrue(self.net.picture_requests())
        self.assertEqual(self.later(first["data"], 10 * refused.RETRY_AFTER_S), [])

    def test_a_picture_too_large_for_the_room_that_is_left_is_not_refused(self) -> None:
        self.net.pictures = TOO_LARGE
        room = pictures.STORE_LIMIT_BYTES - 1000
        (self.files_dir / refused.FILE_NAME).write_bytes(b" " * room)  # kept, and takes room
        first = self.fetch()
        self.assertTrue(first.get("incomplete"))
        self.assertTrue(self.later(first["data"], 600), "asked again")

    def test_failures_are_not_remembered(self) -> None:
        for answer in (404, plugin_testing.offline(), TimeoutError()):
            self.net.pictures = answer
            first = self.fetch()
            self.assertTrue(first.get("incomplete"), answer)
            self.assertFalse((self.files_dir / refused.FILE_NAME).exists(), answer)

    def test_pictures_of_news_that_are_gone_are_forgotten(self) -> None:
        self.net.pictures = NO_PICTURE
        self.fetch()
        self.net.answers[support.HOME] = support.tagesschau_answer([])
        self.net.answers[support.SECTIONS] = support.tagesschau_answer([])
        before = self.noted()
        self.clock.unix += 3600
        self.fetch()
        self.assertLess(len(self.noted()), len(before))

    def test_a_damaged_list_counts_as_empty(self) -> None:
        for content in (b"", b"[1]", b"{" * 100_000, b'{"a.jpg": "x", "b.jpg": true}'):
            (self.files_dir / refused.FILE_NAME).write_bytes(content)
            kept = refused.Refused(self.files_dir, {"a.jpg", "b.jpg"}, 1000)
            self.assertNotIn("a.jpg", kept)
            self.assertNotIn("b.jpg", kept)

    def test_a_time_ahead_of_the_clock_counts_from_now(self) -> None:
        (self.files_dir / refused.FILE_NAME).write_text(json.dumps({"a.jpg": 9000}))
        kept = refused.Refused(self.files_dir, {"a.jpg"}, 1000)
        self.assertIn("a.jpg", kept)
        self.assertEqual(json.loads(kept.unsaved() or b"{}"), {"a.jpg": 1000})

"""When the data part of `nightsky` asks to run again: just after the card changes by the clock."""

from __future__ import annotations

from plugins.nightsky import source
from plugins.nightsky.tests import support
from plugins.nightsky.tests.support import PERSEIDS_2026


class NextCall(support.NightCase):
    """The display decides from its clock, which rests while the card is out of view."""

    def test_the_afternoon_the_night_comes_into_view(self) -> None:
        show_from = self.data()["night"]["show_from"]
        self.at(show_from - 1800)
        self.assertEqual(self.fetch()["next_s"], 1800 + source.AFTER_S)

    def test_an_announcement_reports_itself_begins_and_ends(self) -> None:
        self.at(PERSEIDS_2026, kp=7)
        meteors = self.data()["meteors"]
        for moment in (meteors["alert_at"], meteors["from"], meteors["until"]):
            with self.subTest(moment=moment):
                self.at(moment - 600, kp=7)
                self.assertEqual(self.fetch()["next_s"], 600 + source.AFTER_S)

    def test_nothing_within_the_hour_leaves_the_interval(self) -> None:
        show_from = self.data()["night"]["show_from"]
        self.at(show_from - source.INTERVAL_S)
        self.assertNotIn("next_s", self.fetch())
        self.at(show_from + 60)  # the night is in view and announces nothing
        self.assertNotIn("next_s", self.fetch())

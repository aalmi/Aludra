"""When the card reports itself, with and without the night rest of the frame in the way."""

from __future__ import annotations

from plugins.nightsky import alerts
from plugins.nightsky.tests.support import HOUR_S, REST, NightCase, utc

HALF_HOUR_S = 1800
# Times of day in Berlin on the evening of 26 November 2026 and the morning after (UTC+1).
EVENING_9 = utc(2026, 11, 26, 20)
REST_BEGINS = utc(2026, 11, 26, 22)
NIGHT_2 = utc(2026, 11, 27, 1)
REST_ENDS = utc(2026, 11, 27, 6)


class Alerts(NightCase):
    """The clock of the device is Berlin's. The frame rests from 23:00 to 7:00."""

    def test_half_an_hour_ahead_while_the_frame_is_awake(self) -> None:
        self.assertEqual(alerts.alert_at(EVENING_9, REST), EVENING_9 - HALF_HOUR_S)
        self.assertEqual(alerts.alert_at(REST_ENDS, REST), REST_ENDS - HALF_HOUR_S)

    def test_an_hour_before_the_rest_for_what_begins_during_it(self) -> None:
        for begins in (REST_BEGINS, NIGHT_2, REST_ENDS - 1):
            with self.subTest(begins=begins):
                self.assertEqual(alerts.alert_at(begins, REST), REST_BEGINS - HOUR_S)

    def test_never_later_than_half_an_hour_ahead(self) -> None:
        short_rest = {"enabled": True, "from": "21:15", "until": "21:30"}
        begins = utc(2026, 11, 26, 20, 20)
        self.assertEqual(alerts.alert_at(begins, short_rest), begins - HOUR_S - 5 * 60)
        late_rest = {"enabled": True, "from": "02:00", "until": "02:10"}
        self.assertEqual(alerts.alert_at(NIGHT_2, late_rest), NIGHT_2 - HOUR_S)

    def test_rest_within_one_day(self) -> None:
        nap = {"enabled": True, "from": "01:00", "until": "05:00"}
        self.assertEqual(alerts.rest_holding(NIGHT_2, nap), utc(2026, 11, 27, 0))
        self.assertIsNone(alerts.rest_holding(EVENING_9, nap))
        self.assertIsNone(alerts.rest_holding(utc(2026, 11, 27, 4), nap), "5:00 is its end")

    def test_rest_on_the_nights_the_clock_is_put_back_and_forward(self) -> None:
        # 25 October 2026: 3:00 summer time becomes 2:00. The rest lasts nine hours that night.
        autumn_6_30 = utc(2026, 10, 25, 5, 30)  # 6:30 on the clock, winter time again
        self.assertEqual(alerts.rest_holding(autumn_6_30, REST), utc(2026, 10, 24, 21))
        # 29 March 2026: 2:00 winter time becomes 3:00. The rest ends at 7:00 summer time.
        spring_7_30 = utc(2026, 3, 29, 5, 30)  # 7:30 on the clock
        self.assertIsNone(alerts.rest_holding(spring_7_30, REST), "the frame is awake again")
        spring_6_30 = utc(2026, 3, 29, 4, 30)
        self.assertEqual(alerts.rest_holding(spring_6_30, REST), utc(2026, 3, 28, 22))

    def test_without_a_usable_rest_the_frame_counts_as_awake(self) -> None:
        for rest in (
            None,
            {},
            "23:00",
            {"enabled": False, "from": "23:00", "until": "07:00"},
            {"enabled": "yes", "from": "23:00", "until": "07:00"},
            {"enabled": True, "from": "25:00", "until": "07:00"},
            {"enabled": True, "from": "23:00", "until": 7},
            {"enabled": True, "from": "23:00"},
            {"enabled": True, "from": "23:00", "until": "23:00"},
        ):
            with self.subTest(rest=rest):
                self.assertEqual(alerts.alert_at(NIGHT_2, rest), NIGHT_2 - HALF_HOUR_S)

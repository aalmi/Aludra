"""The day `astro.sun_times` answers for is the day of the device, also far from Greenwich."""

from __future__ import annotations

import datetime
import os
import time
import unittest
from unittest import mock

from frame_kit import astro

DAY = datetime.date(2026, 11, 25)
HOUR_S = 3600
# Zones far from the solar time of Greenwich, with a town in them. East of the date line,
# UTC+13 and +14 are more than 12 hours ahead of the sun there.
PLACES = (
    ("Pacific/Apia", (-13.83, -171.76)),
    ("Pacific/Tongatapu", (-21.14, -175.2)),
    ("Pacific/Kiritimati", (1.87, -157.4)),
    ("Pacific/Pago_Pago", (-14.28, -170.7)),
    ("Pacific/Fiji", (-18.14, 178.44)),
    ("America/Anchorage", (61.2, -149.9)),
    ("Europe/Berlin", (52.52, 13.405)),
)


class SunTimesOfTheLocalDay(unittest.TestCase):
    """Sunrise and sunset fall on the calendar day asked for, in the zone of the device."""

    def in_zone(self, zone: str) -> None:
        patch = mock.patch.dict(os.environ, {"TZ": zone})
        patch.start()
        self.addCleanup(time.tzset)
        self.addCleanup(patch.stop)
        time.tzset()

    def test_rise_and_set_on_the_day_asked_for(self) -> None:
        for zone, place in PLACES:
            with self.subTest(zone=zone):
                self.in_zone(zone)
                times = astro.sun_times(*place, DAY)
                self.assertIsNotNone(times)
                for moment in times or ():
                    self.assertEqual(datetime.date.fromtimestamp(moment), DAY)

    def test_noon_of_the_sun_is_near_noon_of_the_clock(self) -> None:
        # Within the zones above the sun stands highest between about 11 and 15 o'clock.
        for zone, place in PLACES:
            with self.subTest(zone=zone):
                self.in_zone(zone)
                rise, down = astro.sun_times(*place, DAY) or (0.0, 0.0)
                local_noon = datetime.datetime(DAY.year, DAY.month, DAY.day, 12).timestamp()
                self.assertLess(abs((rise + down) / 2 - local_noon), 3 * HOUR_S)

    def test_next_day_is_a_day_later(self) -> None:
        self.in_zone("Pacific/Apia")
        place = PLACES[0][1]
        today = astro.sun_times(*place, DAY) or (0.0, 0.0)
        tomorrow = astro.sun_times(*place, DAY + datetime.timedelta(days=1)) or (0.0, 0.0)
        self.assertAlmostEqual(tomorrow[0] - today[0], 24 * HOUR_S, delta=120)


if __name__ == "__main__":
    unittest.main()

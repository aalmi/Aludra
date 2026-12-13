"""The astronomy of the kit for data parts.

The first half holds values recorded from `plugins/sky/astronomy.py` before it moved into
the kit: the move and every later change must leave them as they are. One change was meant:
the sun times of Apia, asked for a day of Berlin's zone, were those of the next day (the
sun's noon of the Greenwich day falls on the next day there). They are now a day earlier
(test_kit_astro_day.py). The second half tests what the kit added, against known astronomy.
"""

from __future__ import annotations

import calendar
import datetime
import os
import time
import unittest
from unittest import mock

from frame_kit import astro

BERLIN = (52.52, 13.405)
LONGYEARBYEN = (78.2, 15.6)  # polar day and polar night
SYDNEY = (-33.87, 151.21)  # southern hemisphere
QUITO = (-0.18, -78.47)  # equator
TAVEUNI = (-16.8, 179.99)  # just west of the date line
APIA = (-13.83, -171.76)  # just east of it
ANGLE_DELTA = 1e-9
# Sun times come out of Julian dates, which a float resolves to 0.00004 s.
SUN_TIME_DELTA_S = 1e-3
MINUTE_S = 60

SUN_TIMES = (
    (BERLIN, (2024, 2, 29), (1709186090.0135503, 1709224997.6713524)),
    (BERLIN, (2026, 3, 20), (1773983381.7054079, 1774027091.5324554)),
    (BERLIN, (2026, 6, 21), (1782009781.6619306, 1782070386.9996696)),
    (BERLIN, (2026, 11, 25), (1795589096.9794571, 1795618921.23169)),
    (BERLIN, (2026, 12, 15), (1797318641.6319118, 1797346334.0238109)),
    (LONGYEARBYEN, (2024, 2, 29), (1709192051.819475, 1709217982.4057624)),
    (LONGYEARBYEN, (2026, 3, 20), (1773982405.1020145, 1774027014.7626042)),
    (LONGYEARBYEN, (2026, 6, 21), None),
    (LONGYEARBYEN, (2026, 11, 25), None),
    (LONGYEARBYEN, (2026, 12, 15), None),
    (SYDNEY, (2024, 2, 29), (1709149334.1042056, 1709195615.9076467)),
    (SYDNEY, (2026, 3, 20), (1773950267.442374, 1773994073.6041234)),
    (SYDNEY, (2026, 6, 21), (1781989193.0473118, 1782024819.8681116)),
    (SYDNEY, (2026, 11, 25), (1795545549.542959, 1795596308.3363996)),
    (SYDNEY, (2026, 12, 15), (1797273509.9484444, 1797325297.9214163)),
    (QUITO, (2024, 2, 29), (1709205783.251734, 1709249398.521097)),
    (QUITO, (2026, 3, 20), (1774005481.8486617, 1774049081.89445)),
    (QUITO, (2026, 6, 21), (1782040338.272412, 1782083936.6160169)),
    (QUITO, (2026, 11, 25), (1795604233.634913, 1795647893.9780207)),
    (QUITO, (2026, 12, 15), (1797332708.772026, 1797376381.1796024)),
    (TAVEUNI, (2024, 2, 29), (1709143172.842674, 1709187964.57019)),
    (TAVEUNI, (2026, 3, 20), (1773943425.6565511, 1773987103.952086)),
    (TAVEUNI, (2026, 6, 21), (1781980073.926547, 1782020122.6361365)),
    (TAVEUNI, (2026, 11, 25), (1795540630.4939613, 1795587410.101582)),
    (TAVEUNI, (2026, 12, 15), (1797268878.0479193, 1797316110.9642863)),
    (APIA, (2024, 2, 29), (1709141303.622316, 1709185874.3054464)),
    (APIA, (2026, 3, 20), (1773941454.0854707, 1773985116.3719997)),
    (APIA, (2026, 6, 21), (1781977762.827073, 1782018473.1758013)),
    (APIA, (2026, 11, 25), (1795538943.9483716, 1795585135.822226)),
    (APIA, (2026, 12, 15), (1797267232.7259645, 1797313795.0089946)),
)
MOON_PHASES = (
    ((2024, 2, 29, 23, 59), 239.4206253552111),
    ((2026, 3, 20, 14, 46), 20.550381170163746),
    ((2026, 6, 21, 8, 25), 83.43268221360631),
    ((2026, 11, 25, 12, 0), 192.10487723955885),
    ((2026, 12, 15, 3, 30), 66.2917346952745),
)
MOON_ALTITUDES = (
    (BERLIN, (2026, 3, 20, 14, 46), 39.70039174349335),
    (BERLIN, (2026, 6, 21, 8, 25), -19.233145311087245),
    (BERLIN, (2026, 11, 25, 12, 0), -10.288205820899101),
    (LONGYEARBYEN, (2026, 3, 20, 14, 46), 20.276115222194434),
    (LONGYEARBYEN, (2026, 6, 21, 8, 25), -5.3686902824905625),
    (LONGYEARBYEN, (2026, 11, 25, 12, 0), 15.371767127084773),
    (SYDNEY, (2026, 3, 20, 14, 46), -66.63339642364275),
    (SYDNEY, (2026, 6, 21, 8, 25), 52.72188637827351),
    (SYDNEY, (2026, 11, 25, 12, 0), 18.934174457283426),
    (QUITO, (2026, 3, 20, 14, 46), 32.57520870164358),
    (QUITO, (2026, 6, 21, 8, 25), -54.17700636973477),
    (QUITO, (2026, 11, 25, 12, 0), -2.4439908481023362),
    (TAVEUNI, (2026, 3, 20, 14, 46), -68.14837466625903),
    (TAVEUNI, (2026, 6, 21, 8, 25), 44.35153788180296),
    (TAVEUNI, (2026, 11, 25, 12, 0), 44.88445432418684),
    (APIA, (2026, 3, 20, 14, 46), -60.57382590160845),
    (APIA, (2026, 6, 21, 8, 25), 37.46401423873185),
    (APIA, (2026, 11, 25, 12, 0), 48.71738250639604),
)
# Days of Berlin's time zone, whatever the place: the day is the one of the device.
MOON_TIMES = (
    (BERLIN, (2026, 3, 20), (1773984052.5878906, 1774035631.3476562)),
    (BERLIN, (2026, 6, 21), (1782038650.4882812, 1781995282.6171875)),
    (BERLIN, (2026, 11, 25), (1795618926.2695312, 1795594697.3144531)),
    (BERLIN, (2026, 12, 15), (1797331147.265625, 1797370156.9335938)),
    (LONGYEARBYEN, (2026, 3, 20), (1773975948.6328125, None)),
    (LONGYEARBYEN, (2026, 6, 21), (1782037814.0625, 1781997490.5761719)),
    (LONGYEARBYEN, (2026, 11, 25), (None, None)),
    (LONGYEARBYEN, (2026, 12, 15), (1797339638.671875, 1797362161.5234375)),
    (SYDNEY, (2026, 3, 20), (1774044296.0449219, 1773995655.0292969)),
    (SYDNEY, (2026, 6, 21), (1782005145.9960938, 1782049176.5625)),
    (SYDNEY, (2026, 11, 25), (1795600026.2695312, 1795634889.2578125)),
    (SYDNEY, (2026, 12, 15), (1797292029.0527344, 1797339892.6757812)),
    (QUITO, (2026, 3, 20), (1774009691.015625, 1773964926.7089844)),
    (QUITO, (2026, 6, 21), (1782061457.5195312, 1782016901.5136719)),
    (QUITO, (2026, 11, 25), (1795562284.1308594, 1795607309.765625)),
    (QUITO, (2026, 12, 15), (1797350722.1191406, 1797306242.7246094)),
    (TAVEUNI, (2026, 3, 20), (1774035858.1054688, 1773989439.84375)),
    (TAVEUNI, (2026, 6, 21), (1781997809.1796875, 1782041995.4589844)),
    (TAVEUNI, (2026, 11, 25), (1795589956.640625, 1795630550.8300781)),
    (TAVEUNI, (2026, 12, 15), (1797375302.9296875, 1797332010.2050781)),
    (APIA, (2026, 3, 20), (1774033621.2890625, 1773987528.6621094)),
    (APIA, (2026, 6, 21), (1781995731.7382812, 1782039949.6582031)),
    (APIA, (2026, 11, 25), (1795587469.6289062, 1795628903.6132812)),
    (APIA, (2026, 12, 15), (1797373349.5605469, 1797329851.9042969)),
)
NEXT_PHASES = (
    ((2024, 2, 29, 23, 59), 0, 1710060521.25),
    ((2024, 2, 29, 23, 59), 90, 1710648446.25),
    ((2024, 2, 29, 23, 59), 180, 1711350390.0),
    ((2024, 2, 29, 23, 59), 270, 1709480471.25),
    ((2026, 11, 25, 12, 0), 0, 1796777887.5),
    ((2026, 11, 25, 12, 0), 90, 1797486412.5),
    ((2026, 11, 25, 12, 0), 180, 1798076475.0),
    ((2026, 11, 25, 12, 0), 270, 1796105925.0),
)
# Berlin on 25 November 2026 and on the longest day: dawn and dusk per height of the sun.
BERLIN_TWILIGHT = (
    (astro.CIVIL_DEG, (2026, 11, 25), (1795586733.2374601, 1795621284.973687)),
    (astro.NAUTICAL_DEG, (2026, 11, 25), (1795584169.471684, 1795623848.739463)),
    (astro.ASTRONOMICAL_DEG, (2026, 11, 25), (1795581721.7575417, 1795626296.4536057)),
    (astro.CIVIL_DEG, (2026, 6, 21), (1782006767.2095225, 1782073401.4520779)),
    (astro.NAUTICAL_DEG, (2026, 6, 21), (1782001758.1140206, 1782078410.5475798)),
    (astro.ASTRONOMICAL_DEG, (2026, 6, 21), None),
)


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> int:
    """Return a moment of UTC as Unix seconds."""
    return calendar.timegm((year, month, day, hour, minute, 0))


class AsBeforeTheMove(unittest.TestCase):
    """What `plugins/sky` calculated with its own file, number by number."""

    def setUp(self) -> None:
        zone = mock.patch.dict(os.environ, {"TZ": "Europe/Berlin"})
        zone.start()
        time.tzset()
        self.addCleanup(time.tzset)
        self.addCleanup(zone.stop)

    def assert_pair(self, found: tuple[float, float] | None, expected: object) -> None:
        if not isinstance(expected, tuple) or found is None:
            self.assertEqual(found, expected)
            return
        for moment, known in zip(found, expected):
            self.assertAlmostEqual(moment, known, delta=SUN_TIME_DELTA_S)

    def test_sun_times(self) -> None:
        for place, day, expected in SUN_TIMES:
            with self.subTest(place=place, day=day):
                self.assert_pair(astro.sun_times(*place, datetime.date(*day)), expected)

    def test_moon_phase(self) -> None:
        for moment, expected in MOON_PHASES:
            with self.subTest(moment=moment):
                self.assertAlmostEqual(
                    astro.moon_phase_deg(utc(*moment)), expected, delta=ANGLE_DELTA
                )

    def test_moon_altitude(self) -> None:
        for place, moment, expected in MOON_ALTITUDES:
            with self.subTest(place=place, moment=moment):
                found = astro.moon_altitude_deg(utc(*moment), *place)
                self.assertAlmostEqual(found, expected, delta=ANGLE_DELTA)

    def test_moon_times(self) -> None:
        for place, day, expected in MOON_TIMES:
            with self.subTest(place=place, day=day):
                self.assertEqual(astro.moon_times(*place, datetime.date(*day)), expected)

    def test_moon_times_follow_days_of_23_and_25_hours(self) -> None:
        def rising_at(moment: float) -> object:
            return lambda seconds, _lat, _lon: 1.0 if seconds >= moment else -1.0

        long_day, short_day = datetime.date(2026, 10, 25), datetime.date(2026, 3, 29)
        late = time.mktime(datetime.datetime(2026, 10, 25, 23, 30).timetuple())
        with mock.patch.object(astro, "moon_altitude_deg", rising_at(late)):
            rise, _down = astro.moon_times(52.52, 13.405, long_day)
        self.assertAlmostEqual(rise or 0, late, delta=60, msg="the 25th hour belongs to the day")
        tomorrow = time.mktime(datetime.datetime(2026, 3, 30, 0, 30).timetuple())
        with mock.patch.object(astro, "moon_altitude_deg", rising_at(tomorrow)):
            self.assertEqual(astro.moon_times(52.52, 13.405, short_day), (None, None))

    def test_next_phase(self) -> None:
        for moment, target, expected in NEXT_PHASES:
            with self.subTest(moment=moment, target=target):
                found = astro.next_phase(utc(*moment), target)
                self.assertEqual(found, expected)
                # Narrowed down within the hour: the angle is the target to a hundredth of a
                # degree (about a minute of the moon), not up to half a degree past it.
                distance = (astro.moon_phase_deg(found) - target + 180) % 360 - 180
                self.assertLess(abs(distance), 0.01)

    def test_phase_never_reached_is_an_error(self) -> None:
        stuck = mock.patch.object(astro, "moon_phase_deg", return_value=90.0)
        with stuck, self.assertRaisesRegex(ValueError, "not reached within 31 days"):
            astro.next_phase(0.0, 180)

    def test_illuminated_fraction(self) -> None:
        self.assertEqual(astro.illuminated_fraction(0), 0.0)
        self.assertEqual(astro.illuminated_fraction(180), 1.0)
        self.assertAlmostEqual(astro.illuminated_fraction(90), 0.5, delta=ANGLE_DELTA)
        self.assertAlmostEqual(astro.illuminated_fraction(270), 0.5, delta=ANGLE_DELTA)
        # What `sky` showed as percent on 25 November 2026 at noon.
        self.assertEqual(round(astro.illuminated_fraction(192.10487723955885) * 100), 99)


class Twilight(unittest.TestCase):
    """`sun_times` for another height of the sun."""

    def test_default_is_rise_and_set(self) -> None:
        day = datetime.date(2026, 11, 25)
        explicit = astro.sun_times(*BERLIN, day, astro.SUN_HORIZON_DEG)
        self.assertEqual(astro.sun_times(*BERLIN, day), explicit)
        self.assertEqual(astro.sun_times(*BERLIN, day, horizon_deg=-0.833), explicit)

    def test_dawn_and_dusk_in_berlin(self) -> None:
        for horizon, day, expected in BERLIN_TWILIGHT:
            with self.subTest(horizon=horizon, day=day):
                found = astro.sun_times(*BERLIN, datetime.date(*day), horizon)
                if expected is None or found is None:
                    self.assertEqual(found, expected)
                    continue
                self.assertAlmostEqual(found[0], expected[0], delta=SUN_TIME_DELTA_S)
                self.assertAlmostEqual(found[1], expected[1], delta=SUN_TIME_DELTA_S)

    def test_the_sun_stands_at_the_asked_height(self) -> None:
        # Checked with the independent formula for the height at a moment.
        day = datetime.date(2026, 11, 25)
        heights = (astro.CIVIL_DEG, astro.NAUTICAL_DEG, astro.ASTRONOMICAL_DEG)
        cases = [(height, place) for height in heights for place in (BERLIN, SYDNEY, QUITO, APIA)]
        for horizon, place in cases:
            times = astro.sun_times(*place, day, horizon)
            self.assertIsNotNone(times, (horizon, place))
            for moment in times or ():
                height = astro.sun_altitude_deg(moment, *place)
                self.assertAlmostEqual(height, horizon, delta=0.25, msg=(horizon, place))

    def test_twilights_lie_around_each_other(self) -> None:
        heights = (astro.ASTRONOMICAL_DEG, astro.NAUTICAL_DEG, astro.CIVIL_DEG)
        day = datetime.date(2026, 11, 25)
        pairs = [astro.sun_times(*BERLIN, day, height) for height in heights]
        pairs.append(astro.sun_times(*BERLIN, day))
        dawns = [pair[0] for pair in pairs if pair]
        dusks = [pair[1] for pair in pairs if pair]
        self.assertEqual(len(dawns), 4)
        self.assertEqual(dawns, sorted(dawns))
        self.assertEqual(dusks, sorted(dusks, reverse=True))
        # Civil twilight lasts a good half hour in Berlin in late November.
        self.assertAlmostEqual(dawns[3] - dawns[2], 39 * MINUTE_S, delta=3 * MINUTE_S)

    def test_height_that_is_not_crossed(self) -> None:
        polar_night = datetime.date(2026, 11, 25)
        self.assertIsNone(astro.sun_times(*LONGYEARBYEN, polar_night))
        self.assertIsNone(astro.sun_times(*LONGYEARBYEN, polar_night, astro.CIVIL_DEG))
        # ... but at noon the sky still brightens to nautical twilight.
        self.assertIsNotNone(astro.sun_times(*LONGYEARBYEN, polar_night, astro.NAUTICAL_DEG))
        # The short nights of June never get fully dark in Berlin.
        self.assertIsNone(
            astro.sun_times(*BERLIN, datetime.date(2026, 6, 21), astro.ASTRONOMICAL_DEG)
        )


class SunAtAMoment(unittest.TestCase):
    """Subsolar point, ecliptic longitude and height of the sun."""

    def test_subsolar_point_at_the_probes_of_the_design(self) -> None:
        # The probes of the design of the plugin earth, computed by hand: equinox, solstice and a
        # day in November.
        self.assertAlmostEqual(astro.subsolar_point(utc(2026, 3, 20, 14, 46))[0], 0.0, delta=0.005)
        self.assertAlmostEqual(astro.subsolar_point(utc(2026, 6, 21, 8, 25))[0], 23.44, delta=0.005)
        latitude, longitude = astro.subsolar_point(utc(2026, 11, 25, 12))
        self.assertAlmostEqual(latitude, -20.80, delta=0.005)
        self.assertAlmostEqual(longitude, -3.26, delta=0.005)

    def test_subsolar_longitude_stays_within_half_a_turn(self) -> None:
        start = utc(2026, 1, 1)
        longitudes = [astro.subsolar_point(start + hour * 3600)[1] for hour in range(48)]
        self.assertTrue(all(-180 <= longitude < 180 for longitude in longitudes))
        # The sun moves west by 15 degrees an hour.
        self.assertAlmostEqual((longitudes[0] - longitudes[1]) % 360, 15.0, delta=0.01)

    def test_sun_longitude_at_the_seasons(self) -> None:
        equinox = astro.sun_longitude_deg(utc(2026, 3, 20, 14, 46))
        self.assertLess(min(equinox, 360 - equinox), 0.02)
        self.assertAlmostEqual(astro.sun_longitude_deg(utc(2026, 6, 21, 8, 25)), 90.0, delta=0.02)
        self.assertAlmostEqual(astro.sun_longitude_deg(utc(2026, 9, 23, 0, 5)), 180.0, delta=0.02)
        for moment in (0, utc(2000, 1, 1), utc(2040, 7, 1)):
            self.assertTrue(0 <= astro.sun_longitude_deg(moment) < 360)

    def test_sun_is_overhead_at_the_subsolar_point(self) -> None:
        for moment in (utc(2026, 3, 20, 14, 46), utc(2026, 11, 25, 12), utc(2026, 6, 21, 23)):
            latitude, longitude = astro.subsolar_point(moment)
            self.assertAlmostEqual(
                astro.sun_altitude_deg(moment, latitude, longitude), 90.0, delta=1e-4
            )
            # ... and under the feet on the other side of the earth.
            below = astro.sun_altitude_deg(moment, -latitude, longitude + 180)
            self.assertAlmostEqual(below, -90.0, delta=1e-4)

    def test_sun_height_at_rise_and_at_noon(self) -> None:
        rise, down = astro.sun_times(*BERLIN, datetime.date(2026, 11, 25)) or (0.0, 0.0)
        for moment in (rise, down):
            height = astro.sun_altitude_deg(moment, *BERLIN)
            self.assertAlmostEqual(height, astro.SUN_HORIZON_DEG, delta=0.25)
        # At noon the sun stands at 90 - latitude + declination: 90 - 52.52 - 20.8.
        noon = astro.sun_altitude_deg((rise + down) / 2, *BERLIN)
        self.assertAlmostEqual(noon, 16.68, delta=0.1)


class FixedPointOfTheSky(unittest.TestCase):
    """`altitude_deg` for a point named by right ascension and declination."""

    def test_the_celestial_pole_stands_at_the_latitude(self) -> None:
        for moment in (utc(2026, 11, 25, 12), utc(2026, 6, 1, 3)):
            for place in (BERLIN, SYDNEY, QUITO, TAVEUNI):
                height = astro.altitude_deg(moment, *place, 0.0, 90.0)
                self.assertAlmostEqual(height, place[0], delta=1e-9)

    def test_a_point_passes_the_zenith_where_its_declination_is_the_latitude(self) -> None:
        # Radiant of the Geminids (right ascension 112, declination 33), seen from 33 north.
        start = utc(2026, 12, 14)
        heights = [
            astro.altitude_deg(start + minute * 60, 33.0, 0.0, 112.0, 33.0)
            for minute in range(1440)
        ]
        self.assertAlmostEqual(max(heights), 90.0, delta=0.1)
        self.assertAlmostEqual(min(heights), 33.0 + 33.0 - 90.0, delta=0.1)

    def test_same_formula_as_the_height_of_the_sun(self) -> None:
        moment = utc(2026, 11, 25, 12)
        latitude, longitude = astro.subsolar_point(moment)
        # The sun's own place in the sky follows from the point below it.
        right_ascension = longitude + 280.46061837 + 360.98564736629 * (moment / 86400 - 10957.5)
        height = astro.altitude_deg(moment, *BERLIN, right_ascension, latitude)
        self.assertAlmostEqual(height, astro.sun_altitude_deg(moment, *BERLIN), delta=1e-6)


class GeomagneticLatitude(unittest.TestCase):
    """The latitude that decides whether an aurora can be seen."""

    def test_cities_of_the_design(self) -> None:
        # Computed by hand for the design of the plugin nightsky, with the geomagnetic pole at about
        # 80.7 N, 72.7 W.
        cities = {
            "Berlin": (52.52, 13.405, 52.2),
            "Hamburg": (53.55, 9.99, 53.7),
            "München": (48.14, 11.58, 48.2),
            "Oslo": (59.91, 10.75, 59.7),
            "Tromsø": (69.65, 18.96, 67.5),
        }
        for name, (latitude, longitude, expected) in cities.items():
            found = astro.geomagnetic_latitude_deg(latitude, longitude)
            self.assertAlmostEqual(found, expected, delta=0.15, msg=name)

    def test_poles_and_the_southern_hemisphere(self) -> None:
        pole = (astro.GEOMAGNETIC_POLE_LAT_DEG, astro.GEOMAGNETIC_POLE_LON_DEG)
        self.assertEqual(
            (astro.GEOMAGNETIC_POLE_LAT_DEG, astro.GEOMAGNETIC_POLE_LON_DEG), (80.7, -72.7)
        )
        self.assertAlmostEqual(astro.geomagnetic_latitude_deg(*pole), 90.0, delta=1e-5)
        opposite = astro.geomagnetic_latitude_deg(-pole[0], pole[1] + 180)
        self.assertAlmostEqual(opposite, -90.0, delta=1e-5)
        self.assertAlmostEqual(astro.geomagnetic_latitude_deg(90, 0), 80.7, delta=1e-9)
        self.assertLess(astro.geomagnetic_latitude_deg(*SYDNEY), -30)


if __name__ == "__main__":
    unittest.main()

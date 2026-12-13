"""The time zone of the device (`system/time_zone.py`): the zones on offer and applying one."""

from __future__ import annotations

import os
import time
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service import journal, settings
from service.frame_service.system import time_zone
from service.frame_service.system.time_zone import TimeZone
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir

ZONEINFO = Path("/usr/share/zoneinfo")


class Zones(unittest.TestCase):
    """One zone per region and city, without the old aliases and the technical names."""

    def test_regions_and_cities(self) -> None:
        found = time_zone.zones()
        for name in ("Europe/Berlin", "America/New_York", "Asia/Tokyo", "Australia/Sydney"):
            self.assertIn(name, found)
        self.assertEqual(list(found), sorted(found))
        self.assertFalse([name for name in found if name.split("/")[0] not in time_zone.REGIONS])

    def test_what_is_no_zone_on_offer(self) -> None:
        for value in ("Etc/UTC", "posixrules", "Europe/Atlantis", "", "../../etc/passwd", 5, None):
            self.assertFalse(time_zone.is_zone(value), value)
        self.assertTrue(time_zone.is_zone("Europe/Berlin"))

    def test_the_setting_takes_zones_on_offer_only(self) -> None:
        self.assertEqual(settings.checked("time_zone", "Asia/Tokyo"), "Asia/Tokyo")
        with self.assertRaises(ValueError):
            settings.checked("time_zone", "Mars/Olympus_Mons")
        self.assertEqual(settings.defaults(0)["time_zone"], "Europe/Berlin")


class Apply(unittest.TestCase):
    """The zone goes where programs read it. The service reads it anew at once."""

    def setUp(self) -> None:
        self.addCleanup(time.tzset)
        environment = mock.patch.dict(os.environ, {"TZ": "Europe/Berlin"})
        environment.start()
        self.addCleanup(environment.stop)

    def test_in_test_mode_the_zone_goes_to_tz(self) -> None:
        TimeZone(True, WriteWindow(False)).apply("America/New_York")
        self.assertEqual((os.environ["TZ"], time_zone.current()), ("America/New_York",) * 2)
        january = time.localtime(1_800_000_000).tm_gmtoff
        self.assertEqual(january, -5 * 3600, "read anew")

    def test_on_the_device_link_and_file_are_replaced(self) -> None:
        folder = temp_dir(self)
        localtime, named = folder / "localtime", folder / "timezone"
        localtime.symlink_to(ZONEINFO / "Europe/Berlin")
        del os.environ["TZ"]
        window = mock.MagicMock()
        with (
            mock.patch.object(time_zone, "LOCALTIME", localtime),
            mock.patch.object(time_zone, "TIMEZONE_FILE", named),
        ):
            TimeZone(False, window).apply("Asia/Tokyo")
            self.assertEqual(time_zone.current(), "Asia/Tokyo")
        self.assertEqual(localtime.readlink(), ZONEINFO / "Asia/Tokyo")
        self.assertEqual(named.read_text(encoding="utf-8"), "Asia/Tokyo\n")
        window.__enter__.assert_called_once()
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["localtime", "timezone"])

    def test_on_a_sealed_system_the_zone_goes_where_etc_points(self) -> None:
        """The links in /etc stay, the data area gets the zone, also when it is new (reset)."""
        folder = temp_dir(self)
        etc, zone = folder / "etc", folder / "data/time-zone"
        etc.mkdir()
        zone.parent.mkdir()
        localtime, named = etc / "localtime", etc / "timezone"
        localtime.symlink_to(zone / "localtime")
        named.symlink_to(zone / "timezone")
        del os.environ["TZ"]
        with (
            mock.patch.object(time_zone, "LOCALTIME", localtime),
            mock.patch.object(time_zone, "TIMEZONE_FILE", named),
            mock.patch.object(time_zone, "ZONE_FOLDER", zone),
        ):
            self.assertEqual(time_zone.current(), "", "no zone before the first start")
            TimeZone(False, WriteWindow(False)).apply("Asia/Tokyo")
            self.assertEqual(time_zone.current(), "Asia/Tokyo")
        self.assertEqual(
            (localtime.readlink(), named.readlink()), (zone / "localtime", zone / "timezone")
        )
        self.assertEqual((zone / "localtime").readlink(), ZONEINFO / "Asia/Tokyo")
        self.assertEqual((zone / "timezone").read_text(encoding="utf-8"), "Asia/Tokyo\n")
        self.assertEqual(sorted(path.name for path in zone.iterdir()), ["localtime", "timezone"])

    def test_a_link_elsewhere_is_replaced_not_followed(self) -> None:
        """Only a link into the data area is followed: never written through to another place."""
        folder = temp_dir(self)
        elsewhere = folder / "elsewhere"
        elsewhere.write_text("Europe/Berlin\n", encoding="utf-8")
        localtime, named = folder / "localtime", folder / "timezone"
        localtime.symlink_to(ZONEINFO / "Europe/Berlin")
        named.symlink_to(elsewhere)
        del os.environ["TZ"]
        with (
            mock.patch.object(time_zone, "LOCALTIME", localtime),
            mock.patch.object(time_zone, "TIMEZONE_FILE", named),
        ):
            TimeZone(False, WriteWindow(False)).apply("Asia/Tokyo")
        self.assertEqual(localtime.readlink(), ZONEINFO / "Asia/Tokyo")
        self.assertEqual(named.read_text(encoding="utf-8"), "Asia/Tokyo\n")
        self.assertFalse(named.is_symlink())
        self.assertEqual(elsewhere.read_text(encoding="utf-8"), "Europe/Berlin\n")

    def test_nothing_is_written_when_the_zone_is_the_same_or_none(self) -> None:
        window = mock.MagicMock()
        zone = TimeZone(False, window)
        zone.apply("Europe/Berlin")
        zone.apply("Mars/Olympus_Mons")
        window.__enter__.assert_not_called()

    def test_a_failure_is_noted(self) -> None:
        del os.environ["TZ"]
        missing = temp_dir(self) / "gone/localtime"
        with (
            mock.patch.object(time_zone, "LOCALTIME", missing),
            mock.patch.object(journal, "note") as noted,
        ):
            TimeZone(False, mock.MagicMock()).apply("Asia/Tokyo")
        self.assertIn("time zone Asia/Tokyo", [call.args[0] for call in noted.call_args_list])


if __name__ == "__main__":
    unittest.main()

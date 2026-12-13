"""The description of the plugin names no more hosts than the data part asks."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from frame_kit import net

from plugins.waste import source
from plugins.waste.tests.fake import BASE

PLUGIN = Path(__file__).parent.parent
# All names whose first part ends with "-abfallapp" (`network` in plugin.json).
CALENDARS = "*-abfallapp.regioit.de"


class DescriptionTest(unittest.TestCase):
    """`plugin.json` and the data part agree."""

    def test_only_the_hosts_of_the_waste_calendars(self) -> None:
        # The operator runs many other hosts under the same domain. None of them is asked.
        description = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(description["network"], [CALENDARS])

    def test_every_calendar_the_setting_can_name_is_such_a_host(self) -> None:
        addresses = [source.BASE_URL.format(provider=name) for name in ("a", "kreis-muster")]
        for address in (BASE, *addresses, source.BASE_URL.format(provider="x" * 24)):
            host = net.host_of(address)
            self.assertTrue(host.endswith(CALENDARS[1:]), address)
            self.assertNotIn(".", host[: -len(CALENDARS[1:])], address)

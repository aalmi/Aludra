"""Limits of the units beyond tests/system/test_units.py, and the rules of udev that start them.

A oneshot unit has no time limit of its own: one that hangs (the mount of a dying card) would
hold back every unit ordered after it. The rules of udev start the units again when a drive or
a Wi-Fi interface appears later. The service gives up system calls nothing of it makes.
"""

from __future__ import annotations

import re
import subprocess

from tests.lib.paths import ROOTFS
from tests.system.shell_case import ShellCase
from tests.system.test_units import SERVICE, UNITS, unit

RULES = ROOTFS / "etc/udev/rules.d/90-aludra.rules"
# The units the display and the Wi-Fi start after. A minute and a half at most for each.
WAITING = ("aludra-display.service", "aludra-wifi.service")
LONGEST_S = 90
CARD = "aludra-card.service"
WIFI = "aludra-wifi.service"


def rules() -> list[dict[str, str]]:
    """Return each rule of the file as {key with operator: value}."""
    lines = RULES.read_text(encoding="utf-8").splitlines()
    return [
        dict(re.findall(r'([A-Z_]+(?:\{[A-Z_]+\})?[=!+]?=)"([^"]*)"', line))
        for line in lines
        if line.strip() and not line.startswith("#")
    ]


class WaitedForTest(ShellCase):
    """Every oneshot unit ordered before the display or the Wi-Fi has a time limit."""

    def test_oneshot_units_before_display_and_wifi_end_in_time(self) -> None:
        before = {after for name in WAITING for after in unit(name)["Unit"]["After"].split()}
        before |= {
            path.name
            for path in UNITS.glob("*.service")
            if set(unit(path.name)["Unit"].get("Before", "").split()) & set(WAITING)
        }
        oneshot = sorted(
            name
            for name in before
            if (UNITS / name).is_file() and unit(name)["Service"].get("Type") == "oneshot"
        )
        self.check(
            "the card and the clock rates among them",
            {CARD, "aludra-clocks.service"} <= set(oneshot),
            oneshot,
        )
        for name in oneshot:
            limit = unit(name)["Service"].get("TimeoutStartSec", "")
            self.check(
                f"{name}: a time limit of {LONGEST_S} s at most",
                limit.isdigit() and 0 < int(limit) <= LONGEST_S,
                limit,
            )

    def test_the_card_unit_waits_longer_than_its_script(self) -> None:
        script = (ROOTFS / "usr/local/bin/aludra-mount-card").read_text(encoding="utf-8")
        found = re.search(r"TRIES=(\d+)\n", script.split("-lt 60 ]")[1])
        longest_wait = int(found[1]) if found else 0
        self.check("the wait at boot is found", longest_wait > 0)
        limit = int(unit(CARD)["Service"]["TimeoutStartSec"])
        self.check("a card that is just slow is still mounted", limit > 2 * longest_wait, limit)


class CardRuleTest(ShellCase):
    """A card change mounts again, also after a mount that hung past its time."""

    def changed(self, state: str) -> list[str]:
        """Run what udev runs for a card change while the card unit is in this state."""
        rule = next(rule for rule in rules() if rule.get("ENV{ALUDRA_CARD_EVENT}==") == "1")
        command = rule["RUN+="].replace("/usr/bin/systemctl", f"{self.root}/bin/systemctl")
        self.executable(
            "bin/systemctl",
            "#!/bin/sh\n" + self.log + f'[ "$1 $2" != "-q is-failed" ] || [ "{state}" = failed ]\n',
        )
        self.calls.write_text("")
        prefix = "/bin/sh -c "
        self.check("udev runs one shell command", command.startswith(prefix), command)
        script = command.removeprefix(prefix).strip("'")
        subprocess.run(["sh", "-c", script], check=True)
        return [call for call in self.recorded() if "is-failed" not in call]

    def test_many_card_changes_do_not_reach_the_start_limit(self) -> None:
        self.check(
            "the card unit has no start limit (udev starts it on every block event)",
            unit(CARD)["Unit"].get("StartLimitIntervalSec") == "0",
            unit(CARD)["Unit"],
        )

    def test_restarted_only_when_it_ran(self) -> None:
        marked = {
            rule["ACTION=="]: rule
            for rule in rules()
            if rule.get("SUBSYSTEM==") == "block" and rule.get("ENV{ALUDRA_CARD_EVENT}=") == "1"
        }
        self.check(
            "a drive with a file system put in or out",
            marked.get("add|remove", {}).get("ENV{ID_FS_USAGE}==") == "filesystem",
            marked,
        )
        self.check(
            "a medium changed in a card reader, and only that kind of change",
            marked.get("change", {}).get("ENV{DISK_MEDIA_CHANGE}==") == "1",
            marked,
        )
        self.check(
            "a unit that ran or runs: started anew if it is running",
            self.changed("active") == [f"systemctl --no-block try-restart {CARD}"],
            self.recorded(),
        )
        self.check(
            "a unit that failed (its mount hung): started again",
            self.changed("failed") == [f"systemctl --no-block restart {CARD}"],
            self.recorded(),
        )


class WifiRuleTest(ShellCase):
    """An interface that appears after the starter gave up still brings the Wi-Fi up."""

    def test_an_interface_that_appears_starts_the_wifi(self) -> None:
        wanted = [rule for rule in rules() if rule.get("SUBSYSTEM==") == "net"]
        self.check("one rule for network interfaces", len(wanted) == 1, wanted)
        rule = wanted[0] if wanted else {}
        self.check(
            "a Wi-Fi interface that is added",
            rule.get("ACTION==") == "add" and rule.get("ENV{DEVTYPE}==") == "wlan",
            rule,
        )
        self.check(
            "... makes systemd start the Wi-Fi unit",
            rule.get("TAG+=") == "systemd" and rule.get("ENV{SYSTEMD_WANTS}+=") == WIFI,
            rule,
        )
        self.check("... which exists", (UNITS / WIFI).is_file())
        # Needed: without an interface the starter ends with 0, and Restart=on-failure does not
        # start it again (service/tests/test_wifi_start.py tests the starter).
        self.check(
            "the unit itself starts again only on failure",
            unit(WIFI)["Service"]["Restart"] == "on-failure",
        )


class ServiceSystemCallsTest(ShellCase):
    """aludra.service refuses the groups of system calls nothing it starts makes."""

    def test_refused_groups(self) -> None:
        service = unit(SERVICE)["Service"]
        refused = service.get("SystemCallFilter", "")
        self.check(
            "a list of what is refused, not of what is allowed (that needs the device)",
            refused.startswith("~")
            and set(refused[1:].split()) == {"@cpu-emulation", "@debug", "@obsolete", "@swap"},
            refused,
        )
        self.check(
            "... refused with an error, the process lives on",
            service.get("SystemCallErrorNumber") == "EPERM",
        )

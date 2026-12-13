"""The first start of an image is an ordinary start: no machine ID of the build, no questions.

What systemd does: an empty /etc/machine-id is
not a "first boot". A missing file or "uninitialized" is, and then systemd-firstboot asks at the
console and a preset run switches units on. The part of build.sh that decides this runs here
against a fake image root.
"""

from __future__ import annotations

import fnmatch

from tests.build.script_case import BUILD_SCRIPT, FAKE_CHROOT, ScriptCase, build_code
from tests.lib.checks import CheckCase
from tests.lib.paths import ROOTFS

PRESETS = ROOTFS / "etc/systemd/system-preset"
FIRST = "rm -f $R/etc/machine-id"
LAST = "chroot $R systemctl mask systemd-firstboot.service >/dev/null"
# Debian ships its presets with numbers from 90 up. The first rule that matches decides.
DEBIAN_PRESET = "90-systemd.preset"


def preset_rules() -> list[tuple[str, str]]:
    """Return the rules of the image's own preset files in the order systemd reads them."""
    rules = []
    for path in sorted(PRESETS.glob("*.preset"), key=lambda found: found.name):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                action, pattern = line.split(maxsplit=1)
                rules.append((action, pattern.strip()))
    return rules


def preset_for(unit: str) -> str:
    """Return what a preset run does with `unit`: the action of the first matching rule."""
    return next(
        (action for action, pattern in preset_rules() if fnmatch.fnmatchcase(unit, pattern)),
        "enable",  # systemd.preset(5): no rule matches -> enable
    )


class MachineIdTest(ScriptCase):
    """The lines of build.sh about the machine ID, run against a fake image root."""

    def setUp(self) -> None:
        super().setUp()
        self.stand_in("chroot", FAKE_CHROOT)
        lines = BUILD_SCRIPT.read_text(encoding="utf-8").splitlines()
        start, end = lines.index(FIRST), lines.index(LAST)
        self.part = self.work / "machine-id.sh"
        self.part.write_text("set -euo pipefail\n" + "\n".join(lines[start : end + 1]) + "\n")
        (self.image / "etc").mkdir()

    def test_the_image_holds_an_empty_machine_id(self) -> None:
        # What debootstrap or an earlier build left there
        (self.image / "etc/machine-id").write_text("0123456789abcdef0123456789abcdef\n")
        (self.image / "var/lib/dbus").mkdir(parents=True)
        (self.image / "var/lib/dbus/machine-id").write_text("0123456789abcdef0123456789abcdef\n")
        status = self.run_bash(self.part, R=str(self.image))
        self.check("the part runs", status == 0, self.output)
        machine_id = self.image / "etc/machine-id"
        self.check("the file is there and empty", machine_id.read_text() == "", machine_id)
        self.check("... read-only, as systemd makes it", machine_id.stat().st_mode & 0o777 == 0o444)
        dbus = self.image / "var/lib/dbus/machine-id"
        self.check(
            "D-Bus has no ID of its own: its file is the one of systemd",
            dbus.is_symlink() and str(dbus.readlink()) == "/etc/machine-id",
        )
        mask = f"chroot {self.image} systemctl mask systemd-firstboot.service"
        self.check("systemd-firstboot is masked", mask in self.recorded(), self.recorded())

    def test_a_second_run_gives_the_same(self) -> None:
        for _ in range(2):
            self.check("the part runs", self.run_bash(self.part, R=str(self.image)) == 0)
        dbus = self.image / "var/lib/dbus/machine-id"
        self.check("still a link", dbus.is_symlink(), self.output)


# Why build.sh is read here: only its text shows that no other line does it.
NO_OTHER_LINE = "only the text shows that no other line of build.sh does it"


class FirstStartTest(CheckCase):
    """Nothing else gives the image an ID or switches units on."""

    def test_no_other_line_writes_a_machine_id(self) -> None:
        code = [line for line in build_code() if "machine-id" in line]
        expected = [
            FIRST,
            ": > $R/etc/machine-id",
            "chmod 444 $R/etc/machine-id",
            "ln -sfn /etc/machine-id $R/var/lib/dbus/machine-id",
        ]
        self.check_text(
            "only the empty file and the link of D-Bus", code == expected, code, why=NO_OTHER_LINE
        )
        self.check_text(
            "the build makes no ID",
            not any("machine-id-setup" in line or "uuidgen" in line for line in build_code()),
            why=NO_OTHER_LINE,
        )

    def test_no_preset_switches_a_unit_on(self) -> None:
        names = sorted(path.name for path in PRESETS.glob("*.preset"))
        self.check("the image has a preset file of its own", names == ["00-aludra.preset"], names)
        self.check("... read before those of Debian", names[0] < DEBIAN_PRESET, names)
        self.check("its rules", preset_rules() == [("disable", "*")], preset_rules())
        for unit in ("ssh.service", "aludra-ssh-host-keys.service", "aludra.service"):
            self.check(
                f"a preset run leaves {unit} as the build set it", preset_for(unit) == "disable"
            )
        self.check_text(
            "the build itself runs no presets",
            not any("systemctl preset" in line for line in build_code()),
            why=NO_OTHER_LINE,
        )

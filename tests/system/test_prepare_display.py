"""aludra-prepare-display: touch arrives unrotated, and the start waits for a screen."""

from __future__ import annotations

import re

from tests.lib.paths import REPO
from tests.system.shell_case import ShellCase

PLAIN_RULE = (
    'ACTION=="add|change", SUBSYSTEM=="input", ENV{ID_INPUT_TOUCHSCREEN}=="1", '
    'ENV{LIBINPUT_CALIBRATION_MATRIX}="1 0 0 0 1 0"\n'
)
UDEV_CALLS = [
    "udevadm control --reload",
    "udevadm trigger --action=change --subsystem-match=input",
    "udevadm settle --timeout=10",
]


class PrepareScriptTest(ShellCase):
    """The script that runs as root right before the display starts."""

    def setUp(self) -> None:
        super().setUp()
        self.executable("bin/udevadm", "#!/bin/sh\n" + self.log)
        self.executable("bin/sleep", "#!/bin/sh\n" + self.log)
        self.owned = self.root / "owned"
        self.executable("bin/chown", f'#!/bin/sh\necho "$@" >> "{self.owned}"\n')
        self.script = self.device_script("aludra-prepare-display", **{"/dev/dri": "dev/dri"})
        self.rules = self.root / "run/udev/rules.d"

    def screen(self, status: str) -> None:
        connector = self.root / "sys/class/drm/card0-DSI-1"
        connector.mkdir(parents=True, exist_ok=True)
        (connector / "status").write_text(status + "\n")
        (self.root / "dev/dri").mkdir(parents=True, exist_ok=True)
        (self.root / "dev/dri/card0").touch()

    def test_touch_rule(self) -> None:
        self.screen("connected")
        self.rules.mkdir(parents=True)
        (self.rules / "91-aludra-touch.rules").write_text("turned by something else\n")
        (self.rules / "91-aludra-other.rules").write_text("left by an older version\n")
        (self.rules / "70-other.rules").write_text("not ours\n")
        result = self.run_script(self.script)
        self.check("ends with success", result.returncode == 0, result)
        left = sorted(path.name for path in self.rules.iterdir())
        self.check(
            "only one touch rule of the frame is left; foreign rules stay",
            left == ["70-other.rules", "91-aludra-touch.rules"],
            left,
        )
        rule = (self.rules / "91-aludra-touch.rules").read_text()
        self.check("... and it leaves touch unrotated", rule == PLAIN_RULE, rule)
        self.check(
            "udev reads the rule and applies it; no waiting with a screen there",
            self.recorded() == UDEV_CALLS,
            self.recorded(),
        )

    def test_a_place_that_outlives_the_display(self) -> None:
        self.screen("connected")
        aborts = self.root / "run/aludra-display-aborts"
        self.run_script(self.script)
        self.check("made for the display alone", aborts.stat().st_mode & 0o777 == 0o700)
        owner = self.owned.read_text().split()
        self.check("and given to it", owner == ["aludra:aludra", str(aborts)], owner)
        (aborts / "aborts").write_text("1 file:///plugin/Card.qml\n")
        self.run_script(self.script)
        self.check("the next start leaves what is in it", (aborts / "aborts").is_file())
        unit = (REPO / "rootfs/etc/systemd/system/aludra-display.service").read_text()
        named = re.search(r"^Environment=ALUDRA_ABORTS_FILE=(\S+)$", unit, re.MULTILINE)
        self.check(
            "the unit names a file in it",
            named is not None and named[1] == "/run/aludra-display-aborts/aborts",
            named,
        )

    def test_waits_for_the_screen_but_not_for_ever(self) -> None:
        self.screen("disconnected")
        result = self.run_script(self.script)
        sleeps = self.recorded().count("sleep 0.5")
        self.check(
            "without a screen: waits 60 s, says so and lets the display start anyway",
            result.returncode == 0 and sleeps == 120 and "No screen found" in result.stdout,
            (result, sleeps),
        )

    def test_logo_and_its_turn_for_the_display(self) -> None:
        self.screen("connected")
        frame = self.root / "frame"
        (frame / "data/configuration").mkdir(parents=True)
        (frame / "data/configuration/settings.json").write_text('{"core": {"rotation": 90}}')
        sysfs = frame / "sys/class/graphics/fb0"
        sysfs.mkdir(parents=True)
        values = {"name": "i915drmfb", "virtual_size": "800,1280", "bits_per_pixel": "32"}
        values.update(stride="3200", pan="0,0")
        for key, value in values.items():
            (sysfs / key).write_text(value + "\n")
        (frame / "dev").mkdir()
        (frame / "dev/fb0").write_bytes(b"")
        result = self.run_script(self.script)
        self.check("ends with success", result.returncode == 0, result)
        self.check(
            "the logo is on the screen, turned as the picture",
            "start logo: shown (800x1280, 32 bits, turned 90)" in result.stdout
            and (frame / "dev/fb0").stat().st_size == 800 * 1280 * 4,
            result.stdout,
        )
        written = (self.root / "run/aludra-display/start.env").read_text()
        self.check(
            "the display learns the turn and how long the start takes (none measured: 20 s)",
            written == "ALUDRA_TURN=90\nALUDRA_START_EXPECTED_MS=20000\n",
            written,
        )

    def test_without_logo_the_display_starts_all_the_same(self) -> None:
        self.screen("connected")
        (self.root / "run/aludra-display/start.env.new").mkdir(parents=True)  # not writable
        result = self.run_script(self.script)
        self.check(
            "says so and ends with success",
            result.returncode == 0 and "No logo before the display" in result.stdout,
            result,
        )

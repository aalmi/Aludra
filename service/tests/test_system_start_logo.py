"""The logo and its bar in the framebuffer before the display runs (start_logo.py, 0029)."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from service.frame_service import device, paths, script_support
from service.frame_service.system import start_duration, start_logo
from service.frame_service.system import start_picture as picture
from service.frame_service.system.start_picture import Framebuffer
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir


class SysfsTest(unittest.TestCase):
    """Size, depth, line length and pan of the framebuffer come from sysfs."""

    def test_read_from_sysfs(self) -> None:
        sysfs = temp_dir(self)
        values = {"virtual_size": "800,2560", "bits_per_pixel": "32", "stride": "3328"}
        values.update(pan="4,1280", modes="U:800x1280p-0\nU:640x480p-0")
        for key, value in values.items():
            (sysfs / key).write_text(value + "\n")
        expected = Framebuffer(800, 1280, 32, 3328, 1280 * 3328 + 16)
        self.assertEqual(start_logo.framebuffer(sysfs), expected)
        (sysfs / "modes").unlink()
        self.assertEqual(start_logo.framebuffer(sysfs).height, 2560)


class ProgressTest(unittest.TestCase):
    """The bar fills with the time since the kernel started, against the last starts."""

    def test_expected_from_the_last_starts(self) -> None:
        data = temp_dir(self)
        self.assertEqual(start_logo.expected_s(data), 20.0, "none measured")
        (data / start_duration.FILE).write_text('{"ready_s": [18.5, 30, 19.5, 400, "x"]}')
        self.assertEqual(start_logo.expected_s(data), 19.5, "the median of the usable ones")
        (data / start_duration.FILE).write_text("damaged")
        self.assertEqual(start_logo.expected_s(data), 20.0)

    def test_never_past_the_cap(self) -> None:
        values = [start_logo.progress(seconds, 20) for seconds in (0, 7, 18, 30)]
        self.assertEqual(values, [0, 0.35, 0.9, 0.9])

    def test_names_as_the_service(self) -> None:
        self.assertEqual(start_logo.DURATIONS, start_duration.FILE)
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": "/x"}):
            self.assertEqual(start_logo.places()[2], paths.Paths.from_environment().data)
            configuration = paths.Paths.from_environment().configuration
            self.assertEqual(start_logo.places()[1], configuration)
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": ""}):
            self.assertEqual(start_logo.places()[2], paths.DATA)


class TurnTest(unittest.TestCase):
    """The turn follows the same rule as the scripts' question to the package."""

    def test_same_as_script_support(self) -> None:
        stored = [{"rotation": 90}, {"rotation": 0}, {"rotation": 45}, {"rotation": True}, {}, None]
        for core in stored:
            with self.subTest(core=core):
                folder = temp_dir(self)
                (folder / "data/configuration").mkdir(parents=True)
                if core is not None:
                    settings = folder / "data/configuration/settings.json"
                    settings.write_text(json.dumps({"core": core}))
                with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(folder)}):
                    expected = script_support.rotation(paths.Paths.from_environment())
                    self.assertEqual(start_logo.turn(start_logo.places()[1]), expected)

    def test_names_as_the_package(self) -> None:
        self.assertEqual(start_logo.DEFAULT_DEVICE, device.DEFAULT_DEVICE)
        self.assertEqual(start_logo.ROTATIONS, device.ROTATIONS)
        self.assertEqual(start_logo.CONFIGURATION, paths.CONFIGURATION)
        self.assertEqual(start_logo.DEVICES, paths.Paths.from_environment().devices)


class FakePainter(start_logo.Painter):
    """A framebuffer whose name follows a timeline. Notes what was painted when, on which."""

    def __init__(self, clock: list[float], timeline: list[tuple[float, str | None]]) -> None:
        super().__init__(Path("/nonexistent"), 0)
        self.clock, self.timeline = clock, timeline
        self.painted: list[tuple[float, str]] = []
        self.bars: list[float] = []
        self.refused = (0.0, 0.0)  # from, until

    def name(self) -> str | None:
        return [name for since, name in self.timeline if since <= self.clock[0]][-1]

    def paint(self, filled: float) -> str:
        if self.refused[0] <= self.clock[0] < self.refused[1]:
            raise OSError("no such device")
        self.painted.append((round(self.clock[0], 2), str(self.name())))
        self.bars.append(filled)
        return "800x1280, 32 bits, turned 270"

    def paint_bar(self, filled: float) -> None:
        self.bars.append(filled)


class FollowTest(unittest.TestCase):
    """At once on the firmware's framebuffer, again as soon as the driver's takes its place."""

    def follow(self, painter: FakePainter, clock: list[float]) -> bool:
        def sleep(seconds: float) -> None:
            clock[0] += seconds

        def filled() -> float:
            return start_logo.progress(clock[0], 20)

        with redirect_stdout(io.StringIO()):
            return start_logo.follow(painter, filled, sleep, lambda: clock[0])

    def test_firmware_then_driver(self) -> None:
        clock = [0.0]
        timeline = [(0.0, "EFI VGA"), (6.0, None), (6.3, "i915drmfb")]
        painter = FakePainter(clock, timeline)
        painter.refused = (6.3, 6.34)  # the new device node comes a moment after its sysfs folder
        self.assertTrue(self.follow(painter, clock))
        on = [name for _, name in painter.painted]
        self.assertEqual(painter.painted[0], (0.0, "EFI VGA"), "at once, without waiting")
        self.assertEqual(on.count("EFI VGA"), 1)
        first = next(when for when, name in painter.painted if name == "i915drmfb")
        self.assertLessEqual(first, 6.36, "within a poll of the device being there")
        repaints = int(start_logo.SETTLE_S / start_logo.REPAINT_S)
        self.assertGreaterEqual(on.count("i915drmfb"), repaints, "again while the driver sets up")

    def test_bar_moves_on_and_never_back(self) -> None:
        clock = [0.0]
        painter = FakePainter(clock, [(0.0, "EFI VGA"), (9.6, "i915drmfb")])
        self.follow(painter, clock)
        self.assertEqual(painter.bars, sorted(painter.bars), "never back")
        self.assertEqual(painter.bars[-1], start_logo.BAR_CAP)
        steps = [later - earlier for earlier, later in zip(painter.bars, painter.bars[1:])]
        self.assertLessEqual(max(steps), 0.03, "a little at a time")
        self.assertGreaterEqual(clock[0], 18, "until the bar stands at its end")
        self.assertLess(clock[0], 19)

    def test_firmware_only(self) -> None:
        clock = [0.0]
        painter = FakePainter(clock, [(0.0, "EFI VGA")])
        self.assertTrue(self.follow(painter, clock))
        self.assertEqual(painter.painted, [(0.0, "EFI VGA")])
        self.assertGreaterEqual(clock[0], start_logo.FOLLOW_S)

    def test_without_framebuffer(self) -> None:
        clock = [0.0]
        painter = FakePainter(clock, [(0.0, None)])
        self.assertFalse(self.follow(painter, clock))
        self.assertEqual(painter.painted, [])


class CommandTest(unittest.TestCase):
    """`show` and `console` against an imitated framebuffer."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        (self.root / "data/configuration").mkdir(parents=True)
        (self.root / "data/configuration/settings.json").write_text('{"core": {"rotation": 180}}')
        patcher = mock.patch.dict(os.environ, {"ALUDRA_TEST": str(self.root)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def framebuffer(self, bits: int, name: str = "i915drmfb") -> Path:
        sysfs = self.root / start_logo.SYSFS
        sysfs.mkdir(parents=True)
        values = {"name": name, "modes": "U:800x1280p-0", "virtual_size": "800,1280"}
        values.update(bits_per_pixel=str(bits), stride=str(800 * 4), pan="0,0")
        for key, value in values.items():
            (sysfs / key).write_text(value + "\n")
        (self.root / "dev").mkdir()
        target = self.root / start_logo.FRAMEBUFFER
        target.write_bytes(b"")
        return target

    def run_main(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            status = start_logo.main(list(arguments))
        return status, output.getvalue()

    def expected(self, filled: float | None) -> bytes:
        screen = start_logo.framebuffer(self.root / start_logo.SYSFS)
        logo, strips = picture.read_png(start_logo.LOGO), picture.read_png(start_logo.STRIPS)
        shown, bar_at = picture.layout(screen, logo, strips, 180)
        glyphs = [shown]
        if filled is not None:
            empty = picture.bar(strips, filled)
            glyphs.append(picture.placed(empty, screen.width, screen.height, 180, bar_at))
        return picture.frame(screen, glyphs)

    def test_shows_logo_and_bar_and_tells_the_display(self) -> None:
        target = self.framebuffer(32)
        (self.root / "data" / start_duration.FILE).write_text('{"ready_s": [12.5]}')
        start_file = self.root / "run/aludra-display/start.env"
        with mock.patch("time.monotonic", return_value=5.0):
            status, output = self.run_main("show", "--now", "--start-file", str(start_file))
        self.assertEqual(status, 0, output)
        self.assertIn("shown (800x1280, 32 bits, turned 180)", output)
        self.assertIn("the console stays as it is", output)  # no console in the test
        self.assertEqual(target.read_bytes(), self.expected(0.4))
        expected_file = "ALUDRA_TURN=180\nALUDRA_START_EXPECTED_MS=12500\n"
        self.assertEqual(start_file.read_text(), expected_file)

    def test_logo_only(self) -> None:
        target = self.framebuffer(32)
        status, output = self.run_main("show", "--now", "--logo-only")
        self.assertEqual(status, 0, output)
        self.assertEqual(target.read_bytes(), self.expected(None))

    def test_only_the_bar_is_written_as_it_moves(self) -> None:
        target = self.framebuffer(32)
        painter = start_logo.Painter(self.root, 180)
        painter.paint(0.2)
        before = target.read_bytes()
        painter.paint_bar(0.6)
        self.assertEqual(target.read_bytes(), self.expected(0.6))
        changed = [index for index, (a, b) in enumerate(zip(before, target.read_bytes())) if a != b]
        rows = {index // 3200 for index in changed}
        self.assertLessEqual(len(rows), 6, "only the lines of the bar")

    def test_at_boot_on_the_firmware_framebuffer_at_once(self) -> None:
        target = self.framebuffer(32, name="EFI VGA")
        with mock.patch.object(start_logo, "FOLLOW_S", 0.2):
            status, output = self.run_main("show")
        self.assertEqual(status, 0, output)
        self.assertIn("start logo: shown on EFI VGA (800x1280, 32 bits, turned 180)", output)
        self.assertEqual(len(target.read_bytes()), 800 * 1280 * 4)

    def test_nothing_without_framebuffer(self) -> None:
        status, output = self.run_main("show", "--now")
        self.assertEqual((status, output), (0, "start logo: no framebuffer, nothing shown\n"))

    def test_an_unknown_format_is_left_alone(self) -> None:
        target = self.framebuffer(8)
        status, output = self.run_main("show", "--now")
        self.assertEqual(status, 0)
        self.assertIn("not shown, 800x1280, 8 bits per pixel", output)
        self.assertEqual(target.read_bytes(), b"")

    def test_misuse(self) -> None:
        for arguments in ([], ["show", "--start-file"], ["console", "--now"], ["draw"]):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.run_main(*arguments)[0], 2)

    def test_console_without_a_console_fails(self) -> None:
        status, output = self.run_main("console")
        self.assertEqual(status, 1, output)

    def test_starts_without_the_rest_of_the_package(self) -> None:
        probe = (
            "import sys, frame_service.system.start_logo; "
            "print(sorted(name for name in sys.modules if name.startswith('frame_service')))"
        )
        result = subprocess.run(
            [sys.executable, "-S", "-c", probe],
            cwd=REPO / "service",
            capture_output=True,
            text=True,
            check=True,
        )
        loaded = [
            "frame_service",
            "frame_service.system",
            "frame_service.system.start_logo",
            "frame_service.system.start_picture",
        ]
        self.assertEqual(result.stdout.strip(), str(loaded))

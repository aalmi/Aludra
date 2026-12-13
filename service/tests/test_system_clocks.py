"""The lowest clock rates: raised for a lit screen, the hardware minimum at rest (clocks.py)."""

from __future__ import annotations

import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from service.frame_service import journal
from service.frame_service.device import Performance
from service.frame_service.system.clocks import Clocks, main
from service.frame_service.system.screen import Screen
from service.tests import system_samples as samples
from tests.lib.temp import temp_dir

WANTED = Performance(cpu_min_khz=1333000, gpu_min_mhz=500)
# What the Atom Z3735F and its graphics report (kHz and MHz).
CPU_LIMITS = (500000, 1832000)
GPU_LIMITS = (167, 646)


class FakeSysfs:
    """Processors and graphics as files below a temporary directory."""

    def __init__(self, root: Path, cpus: int = 4, gpu: bool = True) -> None:
        self.cpu_root = root / "cpu"
        self.gpu = root / "card0"
        for number in range(cpus):
            policy = self.cpu_root / f"cpu{number}/cpufreq"
            policy.mkdir(parents=True)
            self.write(policy / "cpuinfo_min_freq", CPU_LIMITS[0])
            self.write(policy / "cpuinfo_max_freq", CPU_LIMITS[1])
            self.write(policy / "scaling_min_freq", CPU_LIMITS[0])
        (self.cpu_root / "cpuidle").mkdir(parents=True)
        if gpu:
            self.gpu.mkdir()
            self.write(self.gpu / "gt_RPn_freq_mhz", GPU_LIMITS[0])
            self.write(self.gpu / "gt_RP0_freq_mhz", GPU_LIMITS[1])
            self.write(self.gpu / "gt_min_freq_mhz", GPU_LIMITS[0])

    @staticmethod
    def write(path: Path, value: int) -> None:
        path.write_text(f"{value}\n")

    def floors(self) -> tuple[list[int], int | None]:
        """Return the floor of every processor and that of the graphics (None: no graphics)."""
        cpus = [
            int((policy / "scaling_min_freq").read_text())
            for policy in sorted(self.cpu_root.glob("cpu[0-9]*/cpufreq"))
        ]
        gpu = self.gpu / "gt_min_freq_mhz"
        return cpus, int(gpu.read_text()) if gpu.exists() else None

    def clocks(self, performance: Performance | None = WANTED) -> Clocks:
        return Clocks(performance, self.cpu_root, self.gpu)


class ClocksTest(unittest.TestCase):
    """Applying, resting, clamping and devices that lack something."""

    def setUp(self) -> None:
        self.sysfs = FakeSysfs(temp_dir(self))

    def test_apply_and_rest(self) -> None:
        clocks = self.sysfs.clocks()
        self.assertEqual(clocks.apply(), 5)
        self.assertEqual(self.sysfs.floors(), ([1333000] * 4, 500))
        self.assertEqual(clocks.rest(), 5)
        self.assertEqual(self.sysfs.floors(), ([CPU_LIMITS[0]] * 4, GPU_LIMITS[0]))

    def test_values_are_kept_within_what_the_hardware_allows(self) -> None:
        self.sysfs.clocks(Performance(cpu_min_khz=3000000, gpu_min_mhz=50)).apply()
        self.assertEqual(self.sysfs.floors(), ([CPU_LIMITS[1]] * 4, GPU_LIMITS[0]))
        self.sysfs.clocks(Performance(cpu_min_khz=100, gpu_min_mhz=9000)).apply()
        self.assertEqual(self.sysfs.floors(), ([CPU_LIMITS[0]] * 4, GPU_LIMITS[1]))

    def test_missing_files_are_skipped(self) -> None:
        other = FakeSysfs(temp_dir(self), cpus=2, gpu=False)
        (other.cpu_root / "cpu1/cpufreq/cpuinfo_max_freq").unlink()
        self.assertEqual(other.clocks().apply(), 1)
        self.assertEqual(other.floors(), ([1333000, CPU_LIMITS[0]], None))
        nothing = temp_dir(self)
        self.assertEqual(Clocks(WANTED, nothing / "cpu", nothing / "card0").apply(), 0)

    def test_a_device_without_values_is_left_alone(self) -> None:
        clocks = self.sysfs.clocks(None)
        self.assertEqual((clocks.apply(), clocks.rest()), (0, 0))
        clocks.follow(True)
        self.assertEqual(self.sysfs.floors(), ([CPU_LIMITS[0]] * 4, GPU_LIMITS[0]))

    def test_follow_writes_only_on_a_change(self) -> None:
        clocks = self.sysfs.clocks()
        written: list[Path] = []
        original = Path.write_text

        def recording(path: Path, text: str) -> int:
            written.append(path)
            return original(path, text)

        with mock.patch.object(Path, "write_text", recording):
            for on in (True, True, False, False, True):
                clocks.follow(on)
        self.assertEqual(len(written), 3 * 5, "three changes of five floors each")
        self.assertEqual(self.sysfs.floors(), ([1333000] * 4, 500))

    def test_a_failed_write_is_noted_once_and_stops_nothing(self) -> None:
        clocks = self.sysfs.clocks()
        failure = PermissionError(13, "read-only")
        with (
            mock.patch.object(Path, "write_text", side_effect=failure),
            mock.patch.object(journal, "note") as note,
        ):
            clocks.follow(True)
            clocks.follow(True)
        note.assert_called_once_with("clock rates", failure)


class ScreenTest(unittest.TestCase):
    """The screen moves the floor whenever it switches the backlight."""

    def setUp(self) -> None:
        root = temp_dir(self)
        self.sysfs = FakeSysfs(root / "clocks")
        light = root / "sys" / "backlight" / "intel_backlight"
        light.mkdir(parents=True)
        for name, value in (("max_brightness", "100"), ("brightness", "50"), ("bl_power", "0")):
            (light / name).write_text(value)
        settings = samples.settings_store(root)
        self.screen = Screen(samples.display_below(root), settings, self.sysfs.clocks())

    def test_the_states_of_the_screen(self) -> None:
        raised, low = ([1333000] * 4, 500), ([CPU_LIMITS[0]] * 4, GPU_LIMITS[0])
        self.screen.wake()
        self.assertEqual(self.sysfs.floors(), raised, "on")
        self.screen.sleep()
        self.assertEqual(self.sysfs.floors(), low, "resting (night)")
        self.screen.switch_on()
        self.assertEqual(self.sysfs.floors(), raised, "on again")
        self.screen.toggle()
        self.assertEqual(self.sysfs.floors(), low, "switched off with the button")
        self.screen.toggle()
        self.assertEqual(self.sysfs.floors(), raised, "switched on with the button")

    def test_a_failure_of_the_clocks_does_not_stop_the_screen(self) -> None:
        light = Path(self.screen.backlight() or "") / "bl_power"
        with mock.patch.object(Clocks, "_set", side_effect=OSError(5, "I/O error")):
            self.screen.sleep()
        self.assertEqual(light.read_text(), "4", "the backlight is off all the same")


class CommandTest(unittest.TestCase):
    """`python3 -m frame_service.system.clocks apply|rest` for the unit at boot."""

    def setUp(self) -> None:
        self.sysfs = FakeSysfs(temp_dir(self))

    def run_main(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"ALUDRA_TEST": str(temp_dir(self))}),
            redirect_stdout(output),
            redirect_stderr(output),
        ):
            os.environ.pop("ALUDRA_DEVICE", None)
            status = main(arguments, self.sysfs.cpu_root, self.sysfs.gpu)
        return status, output.getvalue()

    def test_apply_and_rest_with_the_values_of_the_device(self) -> None:
        self.assertEqual(self.run_main("apply"), (0, "clock rates: apply, 5 floors set\n"))
        self.assertEqual(self.sysfs.floors(), ([1333000] * 4, 500))
        self.assertEqual(self.run_main("rest")[0], 0)
        self.assertEqual(self.sysfs.floors(), ([CPU_LIMITS[0]] * 4, GPU_LIMITS[0]))

    def test_wrong_use_and_failure(self) -> None:
        for arguments in ((), ("up",), ("apply", "rest")):
            self.assertEqual(self.run_main(*arguments)[0], 2, arguments)
        (self.sysfs.gpu / "gt_RP0_freq_mhz").write_text("not a number\n")
        status, said = self.run_main("apply")
        self.assertEqual(status, 1)
        self.assertIn("clock rates: ValueError", said)


if __name__ == "__main__":
    unittest.main()

"""Lowest clock rates of processor and graphics: raised while the screen is on, low at rest.

Measured on the Winpad X9 by its owner: with the processor at 1333 MHz at least (instead of
500) and the graphics at 500 MHz at least (instead of 187) the frames over 33 ms in 20 s of
slideshow fell from 44 to 0 (news: 14 to 1), the load of the display from 36-46 % to 26-31 %,
at 59 degrees Celsius. The governor (`schedutil`) stays. Only its floor moves. The values
belong to the device and stand in its description (`performance`). A device without them is
left alone.

At boot `aludra-clocks.service` raises the floor before the display starts
(`python3 -m frame_service.system.clocks apply`). The service lowers it to the hardware
minimum while the screen rests (night rest, switched off) and raises it when the screen comes
on again (`Clocks.follow`, called by `Screen` on every change, writes only on a transition).
Files a device does not have are skipped: another processor or graphics.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from .. import journal
from ..device import DeviceError, Performance, load_device
from ..paths import Paths

CPU_ROOT = Path("/sys/devices/system/cpu")
GPU = Path("/sys/class/drm/card0")


def _number(path: Path) -> int | None:
    """Return the whole number in a sysfs file, or None if there is no such file."""
    try:
        return int(path.read_text().strip())
    except FileNotFoundError:
        return None


def _floor(path: Path, low: Path, high: Path, wanted: int | None) -> bool:
    """Set the floor in `path` to `wanted` (None: the lowest) within `low` and `high`.

    Returns False if the device has no such files. Raises OSError or ValueError if one
    cannot be read or written.
    """
    lowest, highest = _number(low), _number(high)
    if lowest is None or highest is None or not path.exists():
        return False
    value = lowest if wanted is None else max(lowest, min(highest, wanted))
    path.write_text(f"{value}\n")
    return True


class Clocks:
    """Moves the floor of the clock rates. Does nothing for a device without `performance`."""

    def __init__(
        self, performance: Performance | None, cpu_root: Path = CPU_ROOT, gpu: Path = GPU
    ) -> None:
        """Create the control. Nothing is written yet."""
        self._performance = performance
        self._cpu_root = cpu_root
        self._gpu = gpu
        self._raised: bool | None = None

    def apply(self) -> int:
        """Raise the floors to the values of the device. Return how many were set."""
        if self._performance is None:
            return 0
        return self._set(self._performance.cpu_min_khz, self._performance.gpu_min_mhz)

    def rest(self) -> int:
        """Lower the floors to the hardware minimum. Return how many were set."""
        if self._performance is None:
            return 0
        return self._set(None, None)

    def follow(self, on: bool) -> None:
        """Raise the floors for a lit screen, lower them for a dark one. Only on a change.

        A failure is noted in the journal and changes nothing else: the screen goes on
        or off all the same.
        """
        if self._performance is None or on == self._raised:
            return
        self._raised = on
        try:
            if on:
                self.apply()
            else:
                self.rest()
        except (OSError, ValueError) as error:
            journal.note("clock rates", error)

    def _set(self, cpu_khz: int | None, gpu_mhz: int | None) -> int:
        count = 0
        for policy in sorted(self._cpu_root.glob("cpu[0-9]*/cpufreq")):
            low, high = policy / "cpuinfo_min_freq", policy / "cpuinfo_max_freq"
            count += _floor(policy / "scaling_min_freq", low, high, cpu_khz)
        gpu = self._gpu
        low, high = gpu / "gt_RPn_freq_mhz", gpu / "gt_RP0_freq_mhz"
        return count + _floor(gpu / "gt_min_freq_mhz", low, high, gpu_mhz)


def main(arguments: Sequence[str], cpu_root: Path = CPU_ROOT, gpu: Path = GPU) -> int:
    """`apply` or `rest` for the device the service runs on. 0 on success, 1 on a failure."""
    if list(arguments) not in (["apply"], ["rest"]):
        print("usage: python3 -m frame_service.system.clocks apply|rest", file=sys.stderr)
        return 2
    try:
        performance = load_device(Paths.from_environment().devices).performance
        clocks = Clocks(performance, cpu_root, gpu)
        count = clocks.apply() if arguments[0] == "apply" else clocks.rest()
    except (DeviceError, OSError, ValueError) as error:
        print(f"clock rates: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    journal.log(f"clock rates: {arguments[0]}, {count} floors set")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

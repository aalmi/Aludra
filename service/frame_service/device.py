"""The description of the device the service runs on.

Everything that differs from tablet to tablet (where the backlight is, how large the
screen is, which key is the power button) stands in a JSON file under `service/devices/`,
not in the code. Supporting another device means writing another description.
"""

from __future__ import annotations

import glob
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_DEVICE = "odys-winpad-x9"
ROTATIONS = (0, 90, 180, 270)
# Held shorter, a press would be taken as long by mistake. Longer, the hardware of many
# tablets switches off by itself first (the Winpad X9 after 10 s).
LONG_PRESS_MS = (300, 5000)


class DeviceError(ValueError):
    """The device description is missing or malformed."""


@dataclass(frozen=True)
class Display:
    """The screen and its backlight.

    `default_rotation` turns the picture upright for the way the screen is built into the
    device (0, 90, 180 or 270, anticlockwise). It holds until the user chooses another.
    """

    width_px: int
    height_px: int
    default_rotation: int
    backlight: str
    power_on: str
    power_off: str

    def __post_init__(self) -> None:
        """Refuse a rotation the display cannot show."""
        if type(self.default_rotation) is not int or self.default_rotation not in ROTATIONS:
            raise DeviceError(f"display.default_rotation must be one of {ROTATIONS}")


@dataclass(frozen=True)
class PhotoSizes:
    """Longest edge of the shrunk photos, chosen for the resolution of the screen."""

    full_edge_px: int
    card_edge_px: int
    thumbnail_edge_px: int


@dataclass(frozen=True)
class PowerButton:
    """Where input devices are listed and which key code the power button sends.

    `long_press_ms`: how long the button has to be held to ask whether to switch off.
    `reports_release`: the driver reports letting go of the button as an event of its own.
    Without that, how long it was held cannot be told and a double press asks instead.
    """

    devices: str
    key_code: int
    long_press_ms: int
    reports_release: bool

    def __post_init__(self) -> None:
        """Refuse values a press cannot be judged by."""
        if (
            type(self.long_press_ms) is not int
            or not LONG_PRESS_MS[0] <= self.long_press_ms <= LONG_PRESS_MS[1]
        ):
            raise DeviceError(f"power_button.long_press_ms must lie in {LONG_PRESS_MS}")
        if type(self.reports_release) is not bool:
            raise DeviceError("power_button.reports_release must be true or false")


@dataclass(frozen=True)
class Performance:
    """Lowest clock rates of processor and graphics while the screen is on (`system/clocks.py`).

    Measured on the device: below them the slideshow and the large views stutter. They are
    raised to the limits the hardware allows. At rest the hardware minimum holds again.
    """

    cpu_min_khz: int
    gpu_min_mhz: int

    def __post_init__(self) -> None:
        """Refuse values that are no clock rate."""
        for name in ("cpu_min_khz", "gpu_min_mhz"):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise DeviceError(f"performance.{name} must be a positive whole number")


@dataclass(frozen=True)
class Device:
    """One supported device. `performance` is None where the description names no clock rates."""

    id: str
    name: str
    display: Display
    photos: PhotoSizes
    power_button: PowerButton
    battery: str
    hardware_clock: bool
    performance: Performance | None = None


def matches(pattern: str) -> list[Path]:
    """Return the paths matching an absolute pattern of a device description, sorted."""
    return [Path(found) for found in sorted(glob.glob(pattern))]  # noqa: PTH207 - absolute pattern


def _section(content: dict[str, Any], name: str, kind: type) -> Any:
    try:
        return kind(**content[name])
    except (KeyError, TypeError) as error:
        raise DeviceError(f"section '{name}': {error}") from error


def parse_device(content: dict[str, Any]) -> Device:
    """Build a device from the content of a description. Raises DeviceError if it is malformed."""
    try:
        return Device(
            id=str(content["id"]),
            name=str(content["name"]),
            display=_section(content, "display", Display),
            photos=_section(content, "photos", PhotoSizes),
            power_button=_section(content, "power_button", PowerButton),
            battery=str(content["battery"]),
            hardware_clock=bool(content["hardware_clock"]),
            performance=_section(content, "performance", Performance)
            if "performance" in content
            else None,
        )
    except KeyError as error:
        raise DeviceError(f"missing entry {error}") from error


def load_device(directory: Path) -> Device:
    """Load the description named by ALUDRA_DEVICE (a file or an id), by default the Winpad X9."""
    wanted = os.environ.get("ALUDRA_DEVICE", DEFAULT_DEVICE)
    path = Path(wanted) if wanted.endswith(".json") else directory / f"{wanted}.json"
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise DeviceError(f"{path}: {error}") from error
    if not isinstance(content, dict):
        raise DeviceError(f"{path}: not a JSON object")
    return parse_device(content)

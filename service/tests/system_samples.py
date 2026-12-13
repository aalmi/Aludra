"""Stand-ins for the hardware of the device, for the tests of the system modules."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path
from typing import Callable, TypeVar

from service.frame_service.device import Display
from service.frame_service.secret_store import SecretStore
from service.frame_service.settings import SettingsStore, defaults
from service.frame_service.system.commands import SystemManager
from service.frame_service.write_window import WriteWindow
from tests.lib.fixtures import CONFIGURATION

Result = TypeVar("Result")
# The core settings of a device whose screen needs no turning.
DEFAULTS = defaults(rotation=0)


def printed(action: Callable[[], Result]) -> tuple[Result, list[str]]:
    """Run `action`. Return its result and the lines it wrote to the journal."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        result = action()
    return result, output.getvalue().splitlines()


def open_window() -> WriteWindow:
    """Return a write window for a system that is writable anyway."""
    return WriteWindow(active=False)


def settings_store(root: Path) -> SettingsStore:
    """Return a settings store on a file below `root` (default values until changed)."""
    return SettingsStore(root / CONFIGURATION / "settings.json", open_window(), DEFAULTS)


def secret_store(root: Path) -> SecretStore:
    """Return a secret store on a file below `root` (empty until changed)."""
    return SecretStore(root / CONFIGURATION / "secrets.json", open_window())


def display_below(root: Path) -> Display:
    """Return the description of a screen whose backlight is looked up below `root`."""
    pattern = str(root / "sys" / "backlight" / "*")
    return Display(
        width_px=800,
        height_px=1280,
        default_rotation=0,
        backlight=pattern,
        power_on="0",
        power_off="4",
    )


def make_backlight(root: Path, maximum: str = "200") -> Path:
    """Create the directory of a backlight as the kernel shows it and return it."""
    backlight = root / "sys" / "backlight" / "intel_backlight"
    backlight.mkdir(parents=True)
    (backlight / "max_brightness").write_text(maximum + "\n")
    (backlight / "brightness").write_text("0\n")
    (backlight / "bl_power").write_text("0\n")
    return backlight


class RecordingManager(SystemManager):
    """A system manager that notes what it is asked to do instead of doing it."""

    def __init__(self) -> None:
        """Create the stand-in (in test mode, like the service under ALUDRA_TEST)."""
        super().__init__(test=True)
        self.calls: list[tuple[str, ...]] = []

    def control(self, *arguments: str) -> None:
        """Note the arguments."""
        self.calls.append(arguments)

"""An iPhone of the iOS Simulator for the Safari check of the page (remote/tools/safari_check.py).

Boots the iPhone (and shuts it down again if it was off), makes Mobile Safari on it reachable for
safaridriver (`safari:useSimulator`) and lets simulator_shots.mjs take a picture of each main
page in portrait. The iPhone reaches the service on this Mac under `localhost`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from types import TracebackType

from tests.lib.fixtures import MissingToolError

DEVICE = "iPhone 17"
SCRIPT = Path(__file__).with_name("simulator_shots.mjs")
# The time in the status bar of the pictures, so that pictures of two runs can be compared.
SHOWN_TIME = "9:41"


def simctl(*arguments: str) -> str:
    """Run `xcrun simctl` with these arguments and return what it printed."""
    if shutil.which("xcrun") is None:
        raise MissingToolError("xcrun is missing: install Xcode with an iOS Simulator runtime.")
    result = subprocess.run(
        ["xcrun", "simctl", *arguments], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise RuntimeError(f"simctl {' '.join(arguments)} failed: {result.stderr.strip()}")
    return result.stdout


def _version(runtime: str) -> tuple[int, ...]:
    """Return the version in the name of a runtime (`...SimRuntime.iOS-26-2` gives (26, 2))."""
    return tuple(int(part) for part in runtime.rsplit("-", 2)[-2:] if part.isdigit())


def find_device(name: str) -> dict[str, str]:
    """Return the simulator of this name with the newest iOS (udid, name, state, runtime)."""
    listed = json.loads(simctl("list", "devices", "available", "--json"))["devices"]
    found = [
        {**device, "runtime": runtime}
        for runtime, devices in sorted(listed.items(), key=lambda item: _version(item[0]))
        if ".iOS-" in runtime
        for device in devices
        if device["name"] == name
    ]
    if not found:
        raise MissingToolError(f"No simulator '{name}'. Choose one: xcrun simctl list devices")
    return found[-1]


class Simulator:
    """A booted iPhone. `udid` names it, `capabilities` open Mobile Safari on it for WebDriver."""

    def __init__(self, name: str = DEVICE) -> None:
        """Boot the iPhone if it is off and wait until it is ready."""
        device = find_device(name)
        self.udid = device["udid"]
        self.name = f"{device['name']} ({device['runtime'].rsplit('.', 1)[-1]})"
        self.booted_here = device["state"] != "Booted"
        if self.booted_here:
            simctl("boot", self.udid)
        try:
            simctl("bootstatus", self.udid, "-b")
            simctl("status_bar", self.udid, "override", "--time", SHOWN_TIME)
        except BaseException:
            # No `with` takes over yet: an iPhone booted here would stay on.
            if self.booted_here:
                simctl("shutdown", self.udid)
            raise
        self.capabilities = {
            "browserName": "Safari",
            "platformName": "iOS",
            "safari:useSimulator": True,
            "safari:deviceUDID": self.udid,
        }

    def close(self) -> None:
        """Give the status bar back and shut the iPhone down if it was booted here."""
        try:
            simctl("status_bar", self.udid, "clear")
        finally:
            if self.booted_here:
                simctl("shutdown", self.udid)

    def __enter__(self) -> Simulator:
        """Return the booted iPhone."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Clean up, also after a failure."""
        self.close()

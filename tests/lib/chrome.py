"""Finds and runs a headless Chrome for the browser tests."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import TracebackType

from tests.lib import fixtures
from tests.lib.stack import stop_process
from tests.lib.waiting import wait_until

MAC_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
)
COMMANDS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
# Names the pages are opened under: the frame's own name and an address as in a home network.
REMOTE_NAME = "aludra.local"
REMOTE_ADDRESS = "192.0.2.10"


def find_chrome() -> str:
    """Return the browser binary: $CHROME if set, otherwise a Chrome or Chromium found here."""
    configured = os.environ.get("CHROME")
    if configured:
        return configured
    candidates = [path for path in MAC_PATHS if Path(path).exists()]
    candidates += [found for found in map(shutil.which, COMMANDS) if found]
    if not candidates:
        raise fixtures.MissingToolError(
            "No Chrome or Chromium found. Install Google Chrome or set CHROME=/path/to/binary."
        )
    return candidates[0]


class Chrome:
    """A headless browser with its own profile directory and a DevTools port of its own."""

    def __init__(self) -> None:
        """Start the browser and wait until its DevTools port is known."""
        self.profile = Path(tempfile.mkdtemp(prefix="aludra-chrome-", dir=fixtures.temp_root()))
        resolver = f"MAP {REMOTE_NAME} 127.0.0.1, MAP {REMOTE_ADDRESS} 127.0.0.1"
        command = [
            find_chrome(),
            "--headless=new",
            "--remote-debugging-port=0",
            f"--user-data-dir={self.profile}",
            f"--host-resolver-rules={resolver}",
            "--window-size=1280,800",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-sync",
            "--disable-extensions",
            "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding",
            "--disable-backgrounding-occluded-windows",
        ]
        if os.environ.get("CI") or (hasattr(os, "geteuid") and os.geteuid() == 0):
            command += ["--no-sandbox", "--disable-dev-shm-usage"]
        self.process = subprocess.Popen(
            [*command, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        try:
            self.port = self._devtools_port()
        except BaseException:
            self.close()
            raise

    def _devtools_port(self) -> int:
        marker = self.profile / "DevToolsActivePort"
        if not wait_until(lambda: marker.exists() and marker.read_text().strip(), timeout=30):
            raise RuntimeError("Chrome did not open its DevTools port within 30 s.")
        return int(marker.read_text().split()[0])

    def close(self) -> None:
        """Stop the browser and delete its profile."""
        stop_process(self.process)
        shutil.rmtree(self.profile, ignore_errors=True)

    def __enter__(self) -> Chrome:
        """Return the running browser."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Clean up, also after a failure."""
        self.close()

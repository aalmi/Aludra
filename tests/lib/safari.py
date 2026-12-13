"""Runs safaridriver, the WebDriver server of Safari on macOS, for the Safari check of the page.

Safari has to allow remote automation once (`safaridriver --enable`, asks for the password of an
administrator). remote/tools/safari_check.py names that step if a session cannot be opened.
"""

from __future__ import annotations

import http.client
import json
import shutil
import subprocess
import sys
from types import TracebackType

from tests.lib import fixtures
from tests.lib.stack import free_port, stop_process
from tests.lib.waiting import wait_until

# The name the page is opened under: Safari cannot be told to resolve aludra.local to this
# machine, and the service accepts `localhost` as one of its own names.
SAFARI_REMOTE_NAME = "localhost"


def find_safaridriver() -> str:
    """Return the path of safaridriver, or stop with a note that it exists on macOS only."""
    found = shutil.which("safaridriver")
    on_macos = sys.platform == "darwin"  # a variable, so mypy checks both platforms alike
    if not on_macos or found is None:
        raise fixtures.MissingToolError(
            "safaridriver is part of Safari on macOS, and there is none here."
        )
    return found


class SafariDriver:
    """safaridriver on a port of its own. `address` is where WebDriver answers."""

    def __init__(self) -> None:
        """Start safaridriver and wait until it answers."""
        self.port = free_port()
        self.address = f"http://127.0.0.1:{self.port}"
        self.process = subprocess.Popen(
            [find_safaridriver(), "--port", str(self.port)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if not wait_until(self._ready, timeout=15):
            self.close()
            raise RuntimeError("safaridriver did not answer within 15 s.")

    def _ready(self) -> bool:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            connection.request("GET", "/status")
            return bool(json.load(connection.getresponse())["value"]["ready"])
        except (OSError, ValueError, KeyError):
            return False
        finally:
            connection.close()

    def close(self) -> None:
        """Stop safaridriver (Safari closes the window of the session with it)."""
        stop_process(self.process)

    def __enter__(self) -> SafariDriver:
        """Return the running driver."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Clean up, also after a failure."""
        self.close()

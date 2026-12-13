"""What the tests of update/check.py and update/card.py share: a web server, RAUC as a stand-in.

The server on the loopback stands in for GitHub and serves the channels. RAUC is a stand-in that
answers `rauc info` and `rauc install` as the test says. The real RAUC streams from such a
server in the VM (build/vm-check.sh signature).
"""

from __future__ import annotations

import contextlib
import http.server
import io
import json
import subprocess
import threading
import time
from typing import Any
from unittest import mock

from tests.lib.checks import CheckCase
from tests.lib.temp import temp_dir
from tests.system.test_update_grubenv import load

check = load("check")
NOW = time.time()
DAY = 86400.0


class Channels(http.server.BaseHTTPRequestHandler):
    """Answers the channels the test put into the server, 404 for anything else."""

    server: Any

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 # the name of the base
        """Say nothing."""

    def do_GET(self) -> None:
        """Send a channel."""
        self.server.asked.append(self.path)
        body = self.server.files.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class CheckSetup(CheckCase):
    """A device with its data area, a server with its channels, RAUC as a stand-in."""

    def setUp(self) -> None:
        """Lay out the device below a test directory and start the server."""
        folder = temp_dir(self)
        self.update = folder / "update"
        self.update.mkdir()
        self.synchronized = folder / "synchronized"
        self.synchronized.touch()
        (folder / "system.conf").write_text("[system]\ncompatible=aludra-baytrail\n")
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Channels)
        self.server.files, self.server.asked = {}, []  # type: ignore[attr-defined]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}/updates"
        (self.update / "own-source").write_text(self.address + "/\n")
        patches = {"SYNCHRONIZED": self.synchronized, "SOURCE": folder / "none"}
        patches |= {"SYSTEM_CONF": folder / "system.conf", "STREAMED": folder / "rauc/streamed"}
        patches["SYSTEM_VERSION"] = folder / "system-version"
        patches |= {"BUSY": folder / "run/update-busy.json", "LOCK": folder / "run/update.lock"}
        patches |= {"CARD": folder / "card", "CARD_NOTE": folder / "run/update-card.json"}
        (folder / "card").mkdir()
        self.folder = folder
        for name, value in patches.items():
            target = check.versions if name == "SYSTEM_VERSION" else check
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.bundle = {"compatible": "aludra-baytrail", "version": "1.3"}
        self.info_fails, self.install_fails = False, False
        self.calls: list[list[str]] = []

    def offer(self, channel: str = "stable", **changes: object) -> None:
        """Put a channel onto the server: version 1.3, valid for a week, with the changes."""
        content: dict[str, object] = {"version": "1.3", "url": "aludra-1.3.raucb"}
        content |= {"security": True, "notes": ["update.notes.1-3"], "min_version": "1.2"}
        content |= {"expires": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW + 7 * DAY))}
        content |= changes
        files = self.server.files  # type: ignore[attr-defined]
        files[f"/updates/{channel}.json"] = json.dumps(content).encode()

    def command(self, words: list[str], timeout: float = 0) -> subprocess.CompletedProcess[str]:
        """Answer as systemctl and RAUC would."""
        del timeout
        self.calls.append(words)
        status, printed, said = 0, "", ""
        if words[:2] == ["rauc", "info"]:
            status, printed = int(self.info_fails), json.dumps(self.bundle)
            said = "signature verification failed" if self.info_fails else ""
        elif words[:2] == ["rauc", "install"]:
            status, said = int(self.install_fails), "pre-install: refused" * self.install_fails
            self.streamed = check.STREAMED.read_text() if check.STREAMED.exists() else ""
        return subprocess.CompletedProcess(words, status, printed, said)

    def look(self, what: str = "daily") -> dict[str, Any]:
        """Run the check once. Return what it noted in check.json."""
        with contextlib.redirect_stdout(io.StringIO()):
            self.status = check.main(self.update, self.command, lambda: NOW, what)
        noted: dict[str, Any] = json.loads((self.update / "check.json").read_text())
        return noted

    def written(self) -> list[str]:
        """Return the bundle addresses RAUC was asked to write."""
        return [words[2] for words in self.calls if words[:2] == ["rauc", "install"]]

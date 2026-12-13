"""build/vm_http.py: the web server of the VM answers range requests and counts what it sent."""

from __future__ import annotations

import urllib.error
import urllib.request

from build.vm_http import serve
from tests.lib.checks import CheckCase
from tests.lib.temp import temp_dir


class RangeServerTest(CheckCase):
    """Whole files, ranges as RAUC asks for them, and what was sent."""

    def setUp(self) -> None:
        folder = temp_dir(self)
        (folder / "good.raucb").write_bytes(bytes(range(256)) * 16)
        self.server = serve(folder, 0)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def fetch(self, name: str, asked: str = "") -> tuple[int, dict[str, str], bytes]:
        headers = {"Range": asked} if asked else {}
        request = urllib.request.Request(f"{self.base}/{name}", headers=headers)  # noqa: S310
        with urllib.request.urlopen(request, timeout=5) as answer:  # noqa: S310 # the test server
            return answer.status, dict(answer.headers), answer.read()

    def test_a_range(self) -> None:
        status, headers, body = self.fetch("good.raucb", "bytes=256-511")
        self.check(
            "partial", status == 206 and headers["Content-Range"] == "bytes 256-511/4096", headers
        )
        self.check("the bytes asked for", body == bytes(range(256)))
        self.check("counted", self.server.sent == 256 and self.server.requests == 1)

    def test_the_whole_file_and_an_open_range(self) -> None:
        status, headers, body = self.fetch("good.raucb")
        self.check(
            "whole", status == 200 and len(body) == 4096 and headers["Accept-Ranges"] == "bytes"
        )
        _, _, tail = self.fetch("good.raucb", "bytes=4000-")
        self.check("to the end", len(tail) == 96)
        self.check("all counted", self.server.sent == 4096 + 96)

    def test_only_the_files_of_the_folder(self) -> None:
        try:
            self.fetch("../../etc/passwd")
        except urllib.error.HTTPError as error:
            self.check("not found", error.code == 404)
        else:
            self.fail("a path outside the folder was served")

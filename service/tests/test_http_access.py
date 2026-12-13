"""Who the running service answers: the device itself and the home network, no foreign page.

The rules are `server/access.py`. Here they are tried through
the open port, as a browser, a script and a foreign page would.
"""

from __future__ import annotations

from typing import Any

from service.tests.api_support import ApiCase
from tests.lib.client import JSON_HEADERS

FOREIGN = "http://boese.example"
JPEG_START = b"\xff\xd8\xff"
WAKE = b'{"action": "wake"}'
UPLOAD_TYPE = {"Content-Type": "application/octet-stream"}
PREFLIGHT = (
    b"OPTIONS /api/v2/device HTTP/1.1\r\nHost: localhost\r\nOrigin: http://boese.example\r\n"
    b"Access-Control-Request-Method: POST\r\n"
    b"Access-Control-Request-Headers: content-type\r\nConnection: close\r\n\r\n"
)
# what is tried, (path, body), headers, expected status
FOREIGN_POSTS: tuple[tuple[str, tuple[str, bytes], dict[str, str], int], ...] = (
    (
        "text/plain from a foreign page (sent without asking)",
        ("/api/v2/device", b'{"action": "shutdown"}'),
        {"Content-Type": "text/plain;charset=UTF-8", "Origin": FOREIGN},
        403,
    ),
    (
        "no JSON content type",
        ("/api/v2/photos/delete", b'{"all": true}'),
        {"Content-Type": "text/plain"},
        415,
    ),
    (
        "JSON with a foreign origin",
        ("/api/v2/photos/delete", b'{"ids": []}'),
        {**JSON_HEADERS, "Origin": FOREIGN},
        403,
    ),
    ("origin null", ("/api/v2/device", WAKE), {**JSON_HEADERS, "Origin": "null"}, 403),
    (
        "a photo from a foreign page, as a type it may send without asking",
        ("/api/v2/photos", JPEG_START + b"x" * 100),
        {"Content-Type": "image/jpeg", "Origin": FOREIGN},
        403,
    ),
    (
        "a photo from a foreign page",
        ("/api/v2/photos?name=a.jpg", JPEG_START + b"x" * 100),
        {**UPLOAD_TYPE, "Origin": FOREIGN},
        403,
    ),
)


class AccessCase(ApiCase):
    """Requests with full control over the Host and Origin headers."""

    def status(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        host: str | None = None,
    ) -> int:
        return self.client.request(method, path, body, headers, host)[0]

    def photo_ids(self) -> list[str]:
        photos: list[dict[str, Any]] = self.get("/api/v2/photos")[1]["photos"]
        return [photo["id"] for photo in photos]


class OwnSurfacesTest(AccessCase):
    """The display, the page under the frame's names and a script are answered."""

    def test_names_and_addresses_of_the_frame(self) -> None:
        port = self.client.port
        hosts = (self.client.authority, f"localhost:{port}", "aludra.local", "192.168.0.50")
        for host in hosts:
            self.assertEqual(self.status("GET", "/api/v2/state", host=host), 200, host)

    def test_posts_of_the_own_surfaces(self) -> None:
        own = self.client.authority
        answer = self.client.post("/api/v2/device", {"action": "wake"}, {"Origin": f"http://{own}"})
        self.assertEqual(answer, (200, {"ok": True}), "JSON with the origin of the host")
        headers = {**JSON_HEADERS, "Origin": "http://aludra.local"}
        status = self.status("POST", "/api/v2/device", WAKE, headers, host="aludra.local")
        self.assertEqual(status, 200, "the page under the name of the frame")
        headers = {"Content-Type": "application/json; charset=utf-8"}
        status = self.status("POST", "/api/v2/device", WAKE, headers)
        self.assertEqual(status, 200, "JSON with a charset and without an origin (a script)")

    def test_no_browser_needs_no_host(self) -> None:
        answer = self.client.raw(b"GET /api/v2/state HTTP/1.0\r\n\r\n")
        self.assertTrue(answer.startswith(b"HTTP/1.1 200"), answer[:60])


class ForeignPagesTest(AccessCase):
    """What a foreign page can make a browser send is refused."""

    def test_posts(self) -> None:
        before = self.photo_ids()
        for name, (path, body), headers, expected in FOREIGN_POSTS:
            self.assertEqual(self.status("POST", path, body, headers), expected, name)
        self.assertEqual(self.photo_ids(), before)
        self.assertEqual(list((self.stack.data_dir / "data").glob("photos/*")), [])

    def test_a_name_that_is_not_the_frames(self) -> None:
        status = self.status("GET", "/api/v2/state", host="boese.example")
        self.assertEqual(status, 403, "a foreign name bent to the frame's address")
        host = f"aludra.local.boese.example:{self.client.port}"
        self.assertEqual(self.status("GET", "/api/v2/state", host=host), 403, host)

    def test_gets_with_a_foreign_origin(self) -> None:
        path = f"/api/v2/photos/{self.photo_ids()[0]}/image?size=thumb"
        self.assertEqual(self.status("GET", path), 200)
        self.assertEqual(self.status("GET", path, headers={"Origin": FOREIGN}), 403)

    def test_an_origin_that_is_no_address_is_a_foreign_one(self) -> None:
        for origin in ("http://[", "http://[::1", "//[x]"):
            headers = {**JSON_HEADERS, "Origin": origin}
            status = self.status("POST", "/api/v2/device", WAKE, headers)
            self.assertEqual(status, 403, origin)
            self.assertEqual(self.status("GET", "/", headers={"Origin": origin}), 403, origin)

    def test_the_question_of_a_foreign_page_is_never_answered(self) -> None:
        answer = self.client.raw(PREFLIGHT, 5)
        self.assertTrue(answer.startswith(b"HTTP/1.1 501"), answer[:100])
        self.assertNotIn(b"Access-Control", answer)

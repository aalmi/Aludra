"""Delivery of the page for phone and computer.

The document names its files under the version of the files and forbids everything that
does not come from the frame.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import ClassVar

from service.frame_service.server.remote_page import CHECK_INTERVAL_S, RemotePage
from service.tests.api_support import ApiCase
from tests.lib import fixtures
from tests.lib.paths import REPO
from tests.lib.waiting import wait_until

PAGE = REPO / "remote/page"
ADDRESS = re.compile(r"/remote/([0-9a-f]{12})/([A-Za-z0-9_./-]+)")
KEPT_FOR_GOOD = "public, max-age=31536000, immutable"


def versions(document: str) -> set[str]:
    """Return the versions the addresses in a document carry."""
    return {version for version, _ in ADDRESS.findall(document)}


class Markup(HTMLParser):
    """Collects what a strict policy would refuse: inline code and inline styles."""

    def __init__(self) -> None:
        super().__init__()
        self.offences: list[str] = []
        self.inline: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        names = dict(attrs)
        self.offences += [f"<{tag} {name}>" for name in names if name.startswith("on")]
        self.offences += [f"<{tag} style>"] if "style" in names else []
        if tag == "style" or (tag == "script" and "src" not in names):
            self.inline = tag

    def handle_data(self, data: str) -> None:
        if self.inline and data.strip():
            self.offences.append(f"inline <{self.inline}>")

    def handle_endtag(self, tag: str) -> None:
        self.inline = None if tag == self.inline else self.inline


class DocumentTest(ApiCase):
    """`/` and the files below `/remote/<version>/`."""

    def document(self) -> tuple[dict[str, str], str]:
        status, headers, body = self.raw_get("/")
        self.assertEqual(status, 200)
        return headers, body.decode("utf-8")

    def version(self) -> str:
        return versions(self.document()[1]).pop()

    def test_document_and_its_headers(self) -> None:
        headers, text = self.document()
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(headers["Cache-Control"], "no-cache")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        policy = dict(part.split(" ", 1) for part in headers["Content-Security-Policy"].split("; "))
        self.assertEqual(policy["default-src"], "'none'")
        for kind in ("script-src", "style-src", "img-src", "font-src", "connect-src"):
            self.assertEqual(policy[kind], "'self'", kind)
        self.assertEqual(policy["frame-ancestors"], "'none'")
        self.assertNotIn("unsafe", headers["Content-Security-Policy"])
        self.assertNotIn("@version@", text)
        self.assertIn('<script type="module"', text)

    def test_the_document_holds_nothing_the_policy_refuses(self) -> None:
        markup = Markup()
        markup.feed(self.document()[1])
        self.assertEqual(markup.offences, [])

    def test_every_file_the_document_names_is_delivered_for_good(self) -> None:
        named = ADDRESS.findall(self.document()[1])
        self.assertGreater(len(named), 5)
        self.assertEqual(len({version for version, _ in named}), 1)
        types = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
        types.update({".svg": "image/svg+xml", ".ttf": "font/ttf", ".png": "image/png"})
        for version, name in named:
            status, headers, body = self.raw_get(f"/remote/{version}/{name}")
            self.assertEqual(status, 200, name)
            self.assertEqual(headers["Content-Type"], types[name[name.rindex(".") :]], name)
            self.assertEqual(headers["Cache-Control"], KEPT_FOR_GOOD, name)
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff", name)
            self.assertGreater(len(body), 0, name)

    def test_the_texts_are_delivered_as_json(self) -> None:
        status, headers, body = self.raw_get(f"/remote/{self.version()}/js/texts/de.json")
        self.assertEqual(
            (status, headers["Content-Type"]), (200, "application/json; charset=utf-8")
        )
        self.assertIn(b'"meta"', body)

    def test_modules_import_each_other_below_the_same_version(self) -> None:
        status, headers, _ = self.raw_get(f"/remote/{self.version()}/js/pages/photos.js")
        self.assertEqual((status, headers["Cache-Control"]), (200, KEPT_FOR_GOOD))

    def test_an_address_of_another_version_gets_the_file_uncached(self) -> None:
        status, headers, _ = self.raw_get("/remote/000000000000/js/main.js")
        self.assertEqual((status, headers["Cache-Control"]), (200, "no-cache"))

    def test_only_files_of_the_page_are_delivered(self) -> None:
        version = self.version()
        refused: tuple[str, ...] = (
            "index.html",
            "js/",
            "js/nothing.js",
            ".hidden.js",
            "js/.hidden.js",
        )
        refused += ("../paths.py", "js/../../README.md", "%2e%2e/README.md", "js//main.js")
        refused += ("fonts/Inter-LICENSE.txt", "fonts/../app.html", "a/b/c/d/e.js")
        for name in refused:
            self.assertEqual(self.get(f"/remote/{version}/{name}")[0], 404, name)
        self.assertEqual(self.get("/remote/kurz/js/main.js")[0], 404)

    def test_the_first_page_is_gone(self) -> None:
        self.assertEqual(self.raw_get("/kiosk")[0], 404)
        self.assertNotIn(b"/api/zustand", self.raw_get("/")[2])

    def test_a_browser_that_asks_for_an_icon_by_itself_gets_an_answer(self) -> None:
        status, headers, body = self.raw_get("/favicon.ico")
        self.assertEqual((status, body), (204, b""))
        self.assertIn("max-age", headers["Cache-Control"])

    def test_the_icons_of_the_page_are_the_logo(self) -> None:
        version = self.version()
        document = self.raw_get("/")[2].decode()
        for name, kind in (("icon.svg", "image/svg+xml"), ("apple-touch-icon.png", "image/png")):
            self.assertIn(f"/remote/{version}/{name}", document)
            status, headers, _ = self.raw_get(f"/remote/{version}/{name}")
            self.assertEqual((status, headers["Content-Type"].split(";")[0]), (200, kind), name)
        touch = self.raw_get(f"/remote/{version}/apple-touch-icon.png")[2]
        self.assertEqual(touch, (REPO / "branding/logo-tile-180.png").read_bytes())
        self.assertIn("<title>Aludra</title>", document)

    def test_called_under_a_foreign_name(self) -> None:
        status, headers, _ = self.client.request("GET", "/", host="tablet.fritz.box")
        self.assertEqual(status, 302)
        self.assertTrue(headers["Location"].endswith("/"))
        status, _, _ = self.client.request("GET", "/remote/x", host="boese.example")
        self.assertEqual(status, 403)


class VersionTest(ApiCase):
    """The version in the addresses follows the files."""

    copy: ClassVar[Path]

    @classmethod
    def setUpClass(cls) -> None:
        """Serve a copy of the page, so that the test can change a file."""
        holder = Path(tempfile.mkdtemp(prefix="aludra-page-", dir=fixtures.temp_root()))
        cls.addClassCleanup(shutil.rmtree, holder, ignore_errors=True)
        cls.copy = holder / "page"
        shutil.copytree(PAGE, cls.copy)
        cls.environment = {"ALUDRA_REMOTE": str(cls.copy)}
        super().setUpClass()

    def test_a_changed_file_changes_every_address(self) -> None:
        first = versions(self.raw_get("/")[2].decode())
        self.assertEqual(len(first), 1)
        (self.copy / "css/tokens.css").write_text(":root { --color-background: #000001; }\n")
        changed = wait_until(
            lambda: versions(self.raw_get("/")[2].decode()) != first,
            timeout=CHECK_INTERVAL_S + 5,
        )
        self.assertTrue(changed)
        self.assertEqual(len(versions(self.raw_get("/")[2].decode())), 1)


class ContentTest(unittest.TestCase):
    """The version follows the contents, and only the document is HTML."""

    def page(self, script: str) -> RemotePage:
        """A page with one script of this text, its size and time fixed."""
        root = Path(tempfile.mkdtemp(prefix="aludra-page-", dir=fixtures.temp_root()))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        (root / "js").mkdir()
        (root / "fonts").mkdir()
        (root / "index.html").write_text("<p>@version@</p>\n")
        (root / "js/main.js").write_text(script)
        for path in (root / "index.html", root / "js/main.js"):
            os.utime(path, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
        return RemotePage(root, root / "fonts")

    def test_same_size_and_time_other_content(self) -> None:
        # As an image build leaves them: every time set to that of the commit.
        first, second = self.page("let a = 1;\n"), self.page("let a = 2;\n")
        self.assertNotEqual(first.version(), second.version())
        self.assertEqual(first.version(), self.page("let a = 1;\n").version())

    def test_no_other_html_file(self) -> None:
        page = self.page("let a = 1;\n")
        (page.file("js/main.js") or Path()).with_name("help.html").write_text("<p>no policy</p>\n")
        self.assertIsNone(page.file("js/help.html"))
        self.assertIsNone(page.file("index.html"))
        self.assertIsNotNone(page.file("js/main.js"))

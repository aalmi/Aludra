"""What a settings page asks of update/check.py, and updates from the photo card (card.py)."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
from typing import Any

from tests.system.update_check_support import NOW, CheckSetup, check


class AskedTest(CheckSetup):
    """The looks a surface starts (aludra-update@<what>.service), one at a time."""

    def test_looking_now_with_automatic_updates_off_tells(self) -> None:
        self.offer()
        (self.update / "settings.json").write_text('{"automatic": "off"}')
        self.check("the timer: nothing", self.look()["result"] == "off")
        self.check("asked: told, not written", self.look("look")["result"] == "available")
        self.check("nothing written", self.written() == [])

    def test_install_what_was_only_told_of(self) -> None:
        self.offer()
        (self.update / "settings.json").write_text('{"automatic": "notify"}')
        self.check("written", self.look("install")["result"] == "installed", self.calls)

    def test_what_runs_is_told_and_forgotten(self) -> None:
        self.offer()
        seen: list[Any] = []
        stand_in = self.command

        def command(words: list[str], timeout: float = 0) -> subprocess.CompletedProcess[str]:
            if words[:2] == ["rauc", "install"]:
                seen.append(json.loads(check.BUSY.read_text()))
            return stand_in(words, timeout)

        self.command = command  # type: ignore[method-assign]
        self.look()
        self.check(
            "installing 1.3 from the web",
            seen[0]["what"] == "installing" and seen[0]["version"] == "1.3",
            seen,
        )
        self.check("forgotten at the end", not check.BUSY.exists())

    def test_one_at_a_time(self) -> None:
        self.offer()
        with check.alone() as free:
            self.check("the first holds the lock", free)
            with contextlib.redirect_stdout(io.StringIO()):
                status = check.main(self.update, self.command, lambda: NOW, "look")
            self.check("a second does nothing", status == 0 and self.calls == [])
        self.check("no check.json from it", not (self.update / "check.json").exists())

    def test_something_unknown(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.check("refused", check.main(self.update, self.command, lambda: NOW, "x") == 2)


class CardTest(CheckSetup):
    """Bundles at the top of the card, read with `rauc info` and written like those of the web."""

    def setUp(self) -> None:
        super().setUp()
        self.card = self.folder / "card"
        self.on_card: dict[str, dict[str, str]] = {}

    def put(self, name: str, version: str, compatible: str = "aludra-baytrail") -> None:
        """Put a bundle onto the card, with what RAUC reads of it."""
        (self.card / name).write_bytes(b"bundle")
        self.on_card[str(self.card / name)] = {"compatible": compatible, "version": version}

    def command(self, words: list[str], timeout: float = 0) -> subprocess.CompletedProcess[str]:
        """RAUC reads a bundle of the card as the test put it there."""
        if words[:2] == ["rauc", "info"] and words[-1] in self.on_card:
            self.calls.append(words)
            return subprocess.CompletedProcess(words, 0, json.dumps(self.on_card[words[-1]]), "")
        return super().command(words, timeout)

    def noted(self) -> dict[str, Any]:
        content: dict[str, Any] = json.loads(check.CARD_NOTE.read_text())
        return content

    def test_the_newest_for_this_device(self) -> None:
        self.put("a.raucb", "1.3")
        self.put("b.raucb", "1.4")
        self.put("c.raucb", "2.0", "aludra-other")
        (self.card / "notes.txt").write_text("not a bundle")
        with contextlib.redirect_stdout(io.StringIO()):
            check.main(self.update, self.command, lambda: NOW, "card-look")
        self.check(
            "1.4 is new",
            self.noted() == {"file": "b.raucb", "version": "1.4", "result": "available"},
            self.noted(),
        )
        self.check("check.json stays as it was", not (self.update / "check.json").exists())

    def test_known_versions(self) -> None:
        self.put("aludra-1.3.raucb", "1.3")
        (self.update / "highest-version").write_text("1.3\n")
        with contextlib.redirect_stdout(io.StringIO()):
            check.main(self.update, self.command, lambda: NOW, "card-look")
        self.check("installed already", self.noted()["result"] == "up_to_date")
        found = self.look("card")
        self.check("not written", found["result"] == "up_to_date" and self.written() == [])

    def test_written_from_the_card(self) -> None:
        self.put("aludra-1.3.raucb", "1.3")
        found = self.look("card")
        self.check(
            "written like one of the web",
            found == {"source": "card", "version": "1.3", "result": "installed", "at": int(NOW)},
            found,
        )
        self.check("from the card", self.written() == [str(self.card / "aludra-1.3.raucb")])
        self.check("the card note says it waits", self.noted()["result"] == "waiting")

    def test_a_bundle_rauc_refuses(self) -> None:
        (self.card / "fremd.raucb").write_bytes(b"x")
        self.info_fails = True
        found = self.look("card")
        self.check("refused", found["result"] == "refused" and self.written() == [], found)
        self.check("named on the page", self.noted()["file"] == "fremd.raucb")

    def test_writing_fails(self) -> None:
        self.put("aludra-1.3.raucb", "1.3")
        self.install_fails = True
        found = self.look("card")
        self.check("noted", found["result"] == "install_failed" and self.status == 1, found)
        self.check("the card note too", self.noted()["result"] == "refused")

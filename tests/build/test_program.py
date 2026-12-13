"""build/program.sh: service, shipped plugins and page reach a root, without their tests."""

from __future__ import annotations

import json
import re
import shutil

from tests.build.script_case import ScriptCase, build_code
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO

PROGRAM = "usr/local/lib/aludra"


class ProgramTest(ScriptCase):
    """The script copies the program of a stand-in project and replaces an older copy."""

    def setUp(self) -> None:
        super().setUp()
        for name in ("build/program.sh", "build/shipped-plugins.sh"):
            shutil.copy(REPO / name, self.project / name)
        self.place("service/frame_service/__init__.py")
        self.place("service/frame_service/tests/test_a.py")
        self.place("service/frame_service/__pycache__/x.pyc")
        self.place("service/devices/tablet.json")
        self.place("plugins/clock/plugin.json", '{"id": "clock"}\n')
        self.place("plugins/clock/tests/test_clock.py")
        self.place("plugins/example/plugin.json", '{"id": "example", "shipped": false}\n')
        self.place("remote/page/index.html")
        for folder in ("service/frame_service", "plugins/clock", "remote/page"):
            self.place(f"{folder}/.DS_Store")  # what a Mac leaves in folders
        self.place("LICENSE", "licence\n")
        self.place("NOTICE", "notice\n")
        self.place("LICENSES/Unicode-3.0.txt", "unicode\n")
        self.place("LICENSES/BSD-2-Clause.txt", "bsd\n")

    def place(self, name: str, content: str = "x\n") -> None:
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def placed(self) -> list[str]:
        root = self.image / PROGRAM
        return sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file())

    def test_the_program_is_placed_without_tests(self) -> None:
        (self.image / PROGRAM / "service/left-over").mkdir(parents=True)
        (self.image / PROGRAM / "display").mkdir()
        status = self.run_bash(
            self.project / "build/program.sh", str(self.project), str(self.image)
        )
        expected = [
            "plugins/clock/plugin.json",
            "remote/page/index.html",
            "service/devices/tablet.json",
            "service/frame_service/__init__.py",
        ]
        self.check(
            "service, the shipped plugin and the page; no tests, no template, nothing older, "
            "no .DS_Store",
            status == 0 and self.placed() == expected,
            (status, self.placed(), self.output),
        )
        mode = (self.image / PROGRAM / "plugins/clock/plugin.json").stat().st_mode & 0o777
        self.check("the plugins are readable for the user of the data parts", mode == 0o644, mode)
        self.check("the display beside it stays", (self.image / PROGRAM / "display").is_dir())
        doc = self.image / "usr/local/share/doc/aludra"
        notices = (
            ("LICENSE", "licence\n"),
            ("NOTICE", "notice\n"),
            ("Unicode-3.0.txt", "unicode\n"),
            ("BSD-2-Clause.txt", "bsd\n"),
        )
        for name, content in notices:
            mode = (doc / name).stat().st_mode & 0o777
            self.check(
                f"{name} goes with the program, readable for everyone",
                (doc / name).read_text() == content and mode == 0o644,
                mode,
            )

    def test_readable_whatever_the_umask_of_the_checkout(self) -> None:
        for name in ("service", "plugins", "remote"):
            self.make_private(self.project / name)
        status = self.run_private(
            self.project / "build/program.sh", str(self.project), str(self.image)
        )
        self.check("placed", status == 0, self.output)
        unreadable = self.unreadable(self.image)
        self.check(
            "service, plugins and page are readable for the users without rights",
            unreadable == [],
            unreadable,
        )


class CallTest(CheckCase):
    """build.sh leaves the program to the script (that it calls it: test_build_script.py)."""

    def test_the_program_is_left_to_its_script(self) -> None:
        self.check_text(
            "build.sh copies nothing of the service itself",
            not any("/src/service" in line for line in build_code()),
            why="a path that must stand in no part of build.sh",
        )


class ProbeTest(CheckCase):
    """Copies the display checks make in plugins/: one left by a hard abort stays out."""

    def test_copies_of_the_display_checks_stay_out_of_git(self) -> None:
        ignored = (REPO / ".gitignore").read_text().splitlines()
        for script in ("warning-check.sh", "copied-plugin-check.sh"):
            text = (REPO / "display/tools" / script).read_text()
            found = re.search(r"^name=(\w+)$", text, re.MULTILINE)
            name = found.group(1) if found else "?"
            self.check(f"git ignores plugins/{name}/ of {script}", f"plugins/{name}/" in ignored)

    def test_the_broken_card_is_never_shipped(self) -> None:
        manifest = json.loads((REPO / "display/tests/plugins/throwing/plugin.json").read_text())
        self.check('the copy keeps "shipped": false', manifest.get("shipped") is False, manifest)

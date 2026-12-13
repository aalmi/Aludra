"""The QML modules of an image: build/qml-modules.txt, the check of the build and the sources.

build/qml-modules.sh runs against a fake image root. The packages dpkg knows are answered by a
stand-in for chroot. The list itself is compared with what build.sh asks for and with the
modules of the display.
"""

from __future__ import annotations

import shutil

from tests.build.script_case import BUILD_SCRIPT, ScriptCase
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO

LIST = REPO / "build/qml-modules.txt"
SCRIPT = "build/qml-modules.sh"
DISPLAY_QML = "/usr/local/lib/aludra/display/qml"


def entries(kind: str) -> list[list[str]]:
    """Return the fields after the kind of every entry of that kind in the list."""
    lines = LIST.read_text(encoding="utf-8").splitlines()
    return [line.split()[1:] for line in lines if line.split()[:1] == [kind]]


def packages() -> list[str]:
    """Return the packages the list allows."""
    return [fields[0] for fields in entries("package")]


def qmldirs() -> list[str]:
    """Return the qmldir files the list allows, as paths in the image."""
    return [f"{path}/{name}/qmldir" for path, name in entries("module")]


class ListTest(CheckCase):
    """The list fits build.sh and the display."""

    def test_entries_are_well_formed_and_unique(self) -> None:
        self.check("packages, one name each", all(len(f) == 1 for f in entries("package")))
        self.check(
            "modules, an import path and a name", all(len(f) == 2 for f in entries("module"))
        )
        self.check("no package twice", len(set(packages())) == len(packages()), packages())
        self.check("no module twice", len(set(qmldirs())) == len(qmldirs()), qmldirs())
        self.check(
            "only qml6-module-* packages",
            all(name.startswith("qml6-module-") for name in packages()),
            packages(),
        )

    def test_build_asks_only_for_listed_modules(self) -> None:
        # That build.sh runs the check after display.sh: tests/build/test_build_script.py.
        text = BUILD_SCRIPT.read_text(encoding="utf-8")
        named = {word for word in text.split() if word.startswith("qml6-module-")}
        self.check_text(
            "every module package build.sh names is listed",
            named <= set(packages()),
            named,
            why="a name that must stand in no part of build.sh unlisted",
        )

    def test_the_display_modules_are_those_of_display_qml(self) -> None:
        own = sorted(
            str(path.parent.relative_to(REPO / "display/qml"))
            for path in (REPO / "display/qml").rglob("qmldir")
        )
        listed = sorted(name for path, name in entries("module") if path == DISPLAY_QML)
        self.check("the modules of the display", own == listed, (own, listed))
        libraries = [
            p.name for p in (REPO / "display/qml").rglob("*") if p.suffix in (".so", ".dylib")
        ]
        self.check("... without a library", libraries == [], libraries)


class CheckScriptTest(ScriptCase):
    """build/qml-modules.sh against a fake image root."""

    def setUp(self) -> None:
        super().setUp()
        for name in (SCRIPT, "build/qml-modules.txt"):
            shutil.copy(REPO / name, self.project / name)
        self.known = [f"installed {name}" for name in packages()]
        for qmldir in qmldirs():
            self.module(qmldir)

    def module(self, qmldir: str) -> None:
        path = self.image / qmldir.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("module X\n")

    def run_check(self) -> int:
        answer = "".join(f"echo '{line}'\n" for line in self.known)
        self.stand_in("chroot", f'#!/bin/sh\necho "chroot $*" >> "$CALLS"\n{answer}')
        return self.run_bash(self.project / SCRIPT, str(self.project), str(self.image))

    def test_an_image_as_listed_passes(self) -> None:
        self.check("passes", self.run_check() == 0, self.output)
        asked = self.recorded()
        self.check(
            "asks dpkg inside the image",
            bool(asked) and asked[0].startswith(f"chroot {self.image} dpkg-query -W"),
            asked,
        )

    def test_a_package_that_is_not_listed_stops_the_build(self) -> None:
        self.known.append("installed qml6-module-qtwebengine")
        self.known.append("config-files qml6-module-qtmultimedia")  # removed: does not count
        self.check("stops", self.run_check() == 1, self.output)
        self.check("names it", "qml6-module-qtwebengine" in self.output, self.output)
        self.check("... and only it", "qtmultimedia" not in self.output, self.output)

    def test_a_listed_package_that_is_missing_stops_the_build(self) -> None:
        self.known.pop()
        self.check("stops", self.run_check() == 1, self.output)
        self.check("names it", packages()[-1] in self.output, self.output)

    def test_a_module_folder_that_is_not_listed_stops_the_build(self) -> None:
        for qmldir in (
            "/usr/lib/x86_64-linux-gnu/qt6/qml/QtWebView/qmldir",  # without a package of its own
            "/usr/local/lib/aludra/plugins/clock/qmldir",  # a plugin made a module
        ):
            self.module(qmldir)
        self.check("stops", self.run_check() == 1, self.output)
        self.check(
            "names both", "QtWebView" in self.output and "clock/qmldir" in self.output, self.output
        )

    def test_a_listed_module_folder_that_is_missing_stops_the_build(self) -> None:
        (self.image / "usr/local/lib/aludra/display/qml/Frame/qmldir").unlink()
        self.check("stops", self.run_check() == 1, self.output)
        self.check("names it", "Frame/qmldir" in self.output, self.output)

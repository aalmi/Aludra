"""build/display.sh: the built display reaches the image, and only a built one."""

from __future__ import annotations

from tests.build.script_case import ScriptCase
from tests.lib.paths import REPO


class DisplayInstallTest(ScriptCase):
    """The script copies display/dist into the image root and replaces an older copy."""

    def setUp(self) -> None:
        super().setUp()
        self.built = self.project / "display/dist/usr/local/lib/aludra/display"
        self.installed = self.image / "usr/local/lib/aludra"

    def build_display(self) -> None:
        (self.built / "qml/app").mkdir(parents=True)
        (self.built / "aludra-display").write_text("program\n")
        (self.built / "qml/app/Main.qml").write_text("Window {}\n")
        (self.built / "qml/.DS_Store").write_text("what a Mac leaves in folders\n")

    def install(self) -> int:
        script = REPO / "build/display.sh"
        return self.run_bash(script, str(self.project), str(self.image))

    def test_display_is_copied_and_replaces_an_older_one(self) -> None:
        self.build_display()
        (self.installed / "display").mkdir(parents=True)
        (self.installed / "display/left-over-of-an-older-build").touch()
        (self.installed / "service").mkdir()
        status = self.install()
        program = self.installed / "display/aludra-display"
        copied = sorted(
            str(path.relative_to(self.installed))
            for path in self.installed.rglob("*")
            if path.is_file()
        )
        self.check(
            "the display is in the image, nothing of an older build with it",
            status == 0
            and copied == sorted(["display/aludra-display", "display/qml/app/Main.qml"]),
            (status, copied),
        )
        self.check("the program can be executed", program.stat().st_mode & 0o111)
        self.check("what else lies beside it stays", (self.installed / "service").is_dir())

    def test_readable_whatever_the_umask_of_the_build(self) -> None:
        self.build_display()
        self.make_private(self.project / "display/dist")
        status = self.run_private(REPO / "build/display.sh", str(self.project), str(self.image))
        self.check("copied", status == 0, self.output)
        unreadable = self.unreadable(self.image)
        self.check("the user of the display can read all of it", unreadable == [], unreadable)
        program = (self.installed / "display/aludra-display").stat().st_mode & 0o777
        self.check("... and start the program", program == 0o755, oct(program))

    def test_display_that_is_not_built_stops_the_build(self) -> None:
        status = self.install()
        self.check(
            "nothing built: the build stops instead of making an image without a display",
            status != 0 and not (self.installed / "display").exists(),
            status,
        )
        (self.built / "qml/app").mkdir(parents=True)
        (self.built / "aludra-display").write_text("program\n")
        status = self.install()
        self.check("a program without its QML files: stops as well", status != 0, status)

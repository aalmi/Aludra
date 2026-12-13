"""check and prepare refuse a device that lacks what the new state needs from Debian's packages."""

from __future__ import annotations

from migration.aludra_migrate import needs
from tests.lib.paths import REPO
from tests.system import migration_device
from tests.system.test_migration_steps import StateACase

LDD = """\tlinux-vdso.so.1 (0x00007ffd1a5f2000)
\tlibQt6Quick.so.6 => not found
\tlibQt6Network.so.6 => /lib/x86_64-linux-gnu/libQt6Network.so.6 (0x00007f1c2a000000)
\tlibQt6Qml.so.6 => not found
\tlibQt6Quick.so.6 => not found
\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x00007f1c29c00000)
"""


class NeedsTest(StateACase):
    """A missing program, library or QML module is a problem before anything is changed."""

    def refused(self, what: str, *named: str) -> None:
        before = migration_device.snapshot(self.root)
        for step in ("check", "prepare"):
            self.check(f"{what}: {step} is refused", self.migrate(step) == 1, self.output)
            self.check(f"{what}: {step} says what is missing", "the system lacks" in self.output)
            for name in named:
                self.check(f"{what}: {step} names {name}", name in self.output, self.output)
        self.check(f"{what}: nothing changed", migration_device.snapshot(self.root) == before)

    def test_a_complete_device_is_said_to_be_complete(self) -> None:
        self.check("check", self.migrate("check") == 0, self.output)
        self.check("said so", "needed from the system: all there" in self.output, self.output)

    def test_the_converter_is_missing(self) -> None:
        (self.root / "usr/bin/ffprobe").unlink()
        (self.root / "usr/bin/ffmpeg").chmod(0o644)  # there, but no program
        self.refused("converter", "ffmpeg", "ffprobe")

    def test_a_library_of_the_display_is_missing(self) -> None:
        self.ldd.write_text(LDD)
        self.refused("library", "libQt6Quick.so.6 (library of the display), libQt6Qml.so.6 (")
        self.ldd.write_text("\tnot a dynamic executable\n")
        self.check("an answer that names nothing is no problem", self.migrate("check") == 0)

    def test_a_qml_module_is_missing(self) -> None:
        (self.root / needs.QML_IMPORTS.lstrip("/") / "QtQuick/Shapes/qmldir").unlink()
        self.refused("module", "QML module QtQuick.Shapes")

    def test_a_system_mounted_elsewhere_is_not_asked_for_libraries(self) -> None:
        self.ldd.write_text(LDD)
        (self.root / "run/systemd/system").rmdir()
        self.check("check", self.migrate("check") == 0, self.output)
        self.check("said so", "not looked at (not the running system)" in self.output, self.output)

    def test_the_modules_are_those_of_the_image(self) -> None:
        listed = (REPO / "build/qml-modules.txt").read_text(encoding="utf-8").splitlines()
        parts = [line.split() for line in listed if line.startswith("module ")]
        of_debian = tuple(name for _, path, name in parts if path == needs.QML_IMPORTS)
        self.check("the list of build/qml-modules.txt", of_debian == needs.QML_MODULES, of_debian)

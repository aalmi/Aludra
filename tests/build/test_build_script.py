"""build/build.sh: what it puts into an image fits the rest of the project.

The whole build needs Docker and about twenty minutes and is not part of ./check. Its parts run
here against a stand-in container (build_parts.py): the base system, the configuration and the
list of packages. What only the text can show (a word that must stand nowhere) is marked as a
text check.
"""

from __future__ import annotations

import hashlib
import json

from tests.build.build_parts import BASE_SYSTEM, CONFIGURATION, DEFINITIONS, BuildPartCase
from tests.build.script_case import BUILD_SCRIPT
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO, ROOTFS

UNITS = ROOTFS / "etc/systemd/system"
GONE = ("chromium", "cage", "wlr-randr", "kiosk", "DISPLAY_KIND")
QT = ("libqt6quick6", "libqt6quickshapes6", "libqt6network6", "qml6-module-qtquick")
INITIAL = REPO / "build/initial-settings.json"
BUILD = REPO / "build"
# The name of the project before it was called Aludra.
OLD = "fotorahmen"
SSH_HOST_KEYS = "aludra-ssh-host-keys.service"
SETTINGS = "srv/aludra/configuration/settings.json"
# Why a word is looked for in the text: it must not stand in any part, those run here or not.
NOWHERE = "a word that must stand nowhere in the script"
# The two files the base system needs before its packages are installed (rootfs.sh places
# them again with all others).
EARLY = ("etc/apt/apt.conf.d/99aludra", "etc/initramfs-tools/conf.d/aludra")


class ConfigurationTest(BuildPartCase):
    """The part of build.sh that configures the image root, on every run."""

    def configure(self, **environment: str) -> int:
        (self.root / "etc/default").mkdir(parents=True)
        (self.root / "etc/aludra").mkdir(exist_ok=True)
        return self.run_part(CONFIGURATION, PUBLIC="0", environment=environment)

    def enabled_units(self) -> list[str]:
        return [
            words[3] for words in self.called("chroot") if words[1:3] == ["systemctl", "enable"]
        ]

    def test_units_that_are_enabled_exist(self) -> None:
        self.check("the part runs", self.configure() == 0, self.output)
        enabled = self.enabled_units()
        own = sorted(
            unit for unit in enabled if unit.startswith("aludra") or unit.endswith(".mount")
        )
        # The unit for the SSH host keys belongs to the SSH server, which access.sh switches.
        shipped = sorted(
            path.name
            for path in (*UNITS.glob("*.service"), *UNITS.glob("*.mount"))
            if path.name != SSH_HOST_KEYS
        )
        self.check("every unit of the project is enabled in the image", own == shipped, own)
        self.check(
            "the display and the service among them",
            {"aludra-display.service", "aludra.service"} <= set(enabled),
        )
        self.check(
            "the SSH units are left to access.sh (on only with a key)",
            not any("ssh" in unit for unit in enabled) and (UNITS / SSH_HOST_KEYS).is_file(),
            enabled,
        )

    def test_a_unit_that_cannot_be_enabled_stops_the_build(self) -> None:
        status = self.configure(FAIL_UNIT="aludra-wifi.service")
        self.check(
            "the build stops and says which",
            status != 0 and "ERROR: aludra-wifi.service cannot be enabled" in self.output,
            (status, self.output),
        )

    def test_system_files_and_program_are_left_to_their_scripts(self) -> None:
        for name in ("rootfs/etc/example.conf", "service/frame_service/__init__.py"):
            (self.project / name).parent.mkdir(parents=True, exist_ok=True)
            (self.project / name).write_text("x\n")
        self.check("the part runs", self.configure() == 0, self.output)
        project, root = str(self.project), str(self.root)
        scripts = [line.split()[0] for line in self.recorded() if line.split()[0].endswith(".sh")]
        self.check(
            "rootfs.sh, program.sh, access.sh, display.sh and qml-modules.sh, in this order",
            scripts == ["rootfs.sh", "program.sh", "access.sh", "display.sh", "qml-modules.sh"],
            scripts,
        )
        given = {words[0]: words[1:] for words in map(str.split, self.recorded()) if words}
        self.check(
            "... each with the project and the image root",
            all(given.get(name) == [project, root] for name in scripts),
            given,
        )
        copied = [
            str(path)
            for path in self.root.rglob("*")
            if path.name in ("example.conf", "__init__.py")
        ]
        self.check("the part copies nothing of rootfs/ or the service itself", copied == [], copied)

    def test_access_gets_the_choice_of_publication(self) -> None:
        (self.root / "etc/default").mkdir(parents=True)
        (self.root / "etc/aludra").mkdir()
        self.check("the part runs", self.run_part(CONFIGURATION, PUBLIC="1") == 0, self.output)
        self.check("access.sh is told PUBLIC", "access.sh: PUBLIC=1" in self.recorded())

    def test_users_without_home(self) -> None:
        self.check("the part runs", self.configure() == 0, self.output)
        added = {words[-1]: words for words in self.called("chroot") if words[1] == "useradd"}
        self.check(
            "the users of the data parts, the display and the converter are made",
            sorted(added) == ["aludra", "aludra-convert", "aludra-plugin"],
            added,
        )
        display = " ".join(added.get("aludra", []))
        self.check(
            "the user of the display has no home directory: what it writes lies in memory",
            "--no-create-home --home-dir /nonexistent" in display
            and "--groups video,input,render" in display,
            display,
        )
        self.check(
            "... nor has any user a folder below /home",
            not any("/home/" in line for line in self.recorded()),
        )

    def test_a_new_device_starts_with_the_initial_settings(self) -> None:
        self.check("the part runs", self.configure() == 0, self.output)
        settings = self.root / SETTINGS
        self.check(
            "an image root without settings gets the initial ones, for root only",
            settings.read_bytes() == INITIAL.read_bytes()
            and settings.stat().st_mode & 0o777 == 0o600,
        )
        settings.write_text('{"kept": true}\n')
        self.check("the part runs again", self.run_part(CONFIGURATION, PUBLIC="0") == 0)
        self.check("settings already there are kept", settings.read_text() == '{"kept": true}\n')
        mode = (self.root / SETTINGS).parent.stat().st_mode & 0o777
        self.check("their folder is root's alone", mode == 0o700, oct(mode))

    def test_settings_of_an_earlier_base_system_move_onto_the_data_area(self) -> None:
        old = self.root / "etc/aludra"
        old.mkdir(parents=True)
        (old / "settings.json").write_text('{"kept": true}\n')
        (old / "secrets.json").write_text('{"wifi": []}\n')
        new = self.root / SETTINGS
        new.parent.mkdir(parents=True)
        (new.parent / "secrets.json").write_text('{"newer": true}\n')
        self.check("the part runs", self.configure() == 0, self.output)
        self.check("the settings moved", new.read_text() == '{"kept": true}\n')
        self.check(
            "the data area's own file stays",
            (new.parent / "secrets.json").read_text() == '{"newer": true}\n',
        )
        left = sorted(path.name for path in old.iterdir())
        self.check("nothing is left in /etc/aludra", left == [], left)

    def test_the_initial_settings(self) -> None:
        initial = json.loads(INITIAL.read_text(encoding="utf-8"))
        switched_on = sorted(
            name for name, chosen in initial["plugins"].items() if chosen["enabled"]
        )
        self.check("clock and weather are on, as in version 1", switched_on == ["clock", "weather"])
        missing = [name for name in initial["plugins"] if not (REPO / "plugins" / name).is_dir()]
        self.check("... and both are plugins of this project", missing == [], missing)
        self.check(
            "the rotation is not stored: it comes from the device description",
            initial["core"] == {} and initial["order"] == [],
            initial,
        )


class BaseSystemTest(BuildPartCase):
    """The base system is reused while its fingerprint stays and made anew when it changes."""

    def setUp(self) -> None:
        super().setUp()
        for name in EARLY:
            (self.project / "rootfs" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.project / "rootfs" / name).write_text(f"{name}\n")
        (self.project / "rootfs/etc/other.conf").write_text("placed by rootfs.sh\n")

    def build_base(self, public: str = "0") -> int:
        return self.run_part(DEFINITIONS, BASE_SYSTEM, PUBLIC=public)

    def fingerprint(self, snapshot: str) -> str:
        """The marker of a finished base system: list, snapshot and layout, hashed."""
        self.run_part(DEFINITIONS, tail='printf "%s\\n" "$PACKAGES" "$LAYOUT"\n')
        packages, layout = self.output.splitlines()[-2:]
        text = f"trixie {snapshot} {packages} {layout}"
        return ".rootfs-" + hashlib.sha256(text.encode()).hexdigest()[:16]

    def test_the_packages_come_from_the_one_list(self) -> None:
        self.check("the part runs", self.build_base() == 0, self.output)
        self.run_part(DEFINITIONS, tail='printf "%s\\n" "$PACKAGES"\n')
        listed = self.output.split()
        installs = [w for w in self.called("chroot") if w[1:3] == ["apt-get", "install"]]
        self.check(
            "the packages are installed from the one list, all at once",
            [words[5:] for words in installs] == [listed],
            installs,
        )
        self.check("the packages of Qt among them", set(QT) <= set(listed), listed)

    def test_the_fingerprint_names_the_finished_base_system(self) -> None:
        self.check("the part runs", self.build_base() == 0, self.output)
        marker = self.fingerprint("20261124T000000Z")
        self.check(
            "the marker of list, snapshot and layout names it",
            (self.work_folder / marker).is_file(),
            sorted(path.name for path in self.work_folder.iterdir()),
        )
        before = len(self.called("debootstrap"))
        self.check("a second run with the same list", self.build_base() == 0, self.output)
        self.check("... reuses it", len(self.called("debootstrap")) == before == 1)

    def test_another_state_makes_it_anew_with_its_start_images(self) -> None:
        self.check("the part runs", self.build_base() == 0, self.output)
        (self.root / "left-over").touch()
        (self.work_folder / ".initrd-6.12-x").touch()
        self.pin("20270101T000000Z")
        self.check("a run with another fingerprint", self.build_base() == 0, self.output)
        left = sorted(path.name for path in self.work_folder.iterdir() if path.name.startswith("."))
        self.check(
            "removes the old base system and the start images made from it",
            left == [self.fingerprint("20270101T000000Z")]
            and not (self.root / "left-over").exists(),
            left,
        )
        self.check("... and makes it anew", len(self.called("debootstrap")) == 2)

    def test_only_two_files_of_rootfs_come_before_the_packages(self) -> None:
        self.check("the part runs", self.build_base() == 0, self.output)
        placed = [name for name in EARLY if (self.root / name).is_file()]
        self.check("the two files the packages need first", placed == list(EARLY), placed)
        self.check(
            "... and no other: the rest is left to rootfs.sh",
            not (self.root / "etc/other.conf").exists(),
        )

    def test_a_public_image_starts_from_an_empty_work_folder(self) -> None:
        self.check("the part runs", self.build_base() == 0, self.output)
        (self.work_folder / "initrd-normal").write_text("of an own build\n")
        self.check("a run with PUBLIC=1", self.build_base(public="1") == 0, self.output)
        self.check(
            "nothing of the earlier run is reused, not even its base system",
            not (self.work_folder / "initrd-normal").exists()
            and len(self.called("debootstrap")) == 2,
        )


class WordsTest(CheckCase):
    """Words that must stand nowhere in the build scripts."""

    def test_the_old_name_is_gone(self) -> None:
        texts = {path: path.read_text(encoding="utf-8") for path in sorted(BUILD.glob("*.sh"))}
        texts[REPO / "write-stick.sh"] = (REPO / "write-stick.sh").read_text(encoding="utf-8")
        left = [str(path.relative_to(REPO)) for path, text in texts.items() if OLD in text.lower()]
        self.check_text(
            "the build and the stick script name only Aludra", left == [], left, why=NOWHERE
        )

    def test_nothing_of_the_browser_surface_is_left(self) -> None:
        left = [word for word in GONE if word in BUILD_SCRIPT.read_text(encoding="utf-8")]
        self.check_text(
            "no package, unit or choice of the browser surface", left == [], left, why=NOWHERE
        )

    def test_no_settings_file_of_the_first_version(self) -> None:
        self.check_text(
            "no settings file of the first version is written any more",
            "einstellungen.txt" not in BUILD_SCRIPT.read_text(encoding="utf-8"),
            why=NOWHERE,
        )

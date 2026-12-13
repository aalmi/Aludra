"""The files on the photo card have one list of names: `card_files.py` of the service.

The scripts and units of the device, the image build, the stick script and the documents
are text the package cannot import from. This test reads them: each uses the names of the
list, and none names a file the list does not know.
"""

from __future__ import annotations

import re
from pathlib import Path

from service.frame_service import card_files
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO, ROOTFS, SCRIPTS

UNITS = ROOTFS / "etc/systemd/system"
DOCUMENT = REPO / "docs/getting-started.md"
TEMPLATE = REPO / "card-template/README.md"
INSTALLER, DIAGNOSIS = SCRIPTS / "aludra-install", SCRIPTS / "aludra-diagnosis"
STICK_SCRIPT, BUILD, ACCESS = (
    REPO / "write-stick.sh",
    REPO / "build/build.sh",
    REPO / "build/access.sh",
)
# A file of the card as a text names it: the brand, a word or two, a file extension.
CARD_FILE = re.compile(r"aludra-[a-z-]+\.(?:txt|tar\.gz)")
READ_BY_THE_DEVICE = (
    *card_files.WIFI,
    *card_files.INSTALL,
    *card_files.DIAGNOSIS,
    card_files.NO_BACKUP,
)
WRITTEN_BY_THE_DEVICE = (
    card_files.INSTALLED,
    card_files.INSTALL_LOG,
    card_files.DIAGNOSIS_REPORT,
    card_files.RESTORE,
)
SEALED_STEPS = ROOTFS / "usr/local/lib/aludra/install-sealed.sh"
BACKUP_TOOL = SCRIPTS / "aludra-backup"
# Who has to name which files (a trigger under both of its names, where both are accepted).
USES: dict[Path, tuple[str, ...]] = {
    UNITS / "aludra-install.service": card_files.INSTALL,
    UNITS / "aludra-display.service": card_files.INSTALL,
    INSTALLER: (*card_files.INSTALL, card_files.INSTALLED, card_files.INSTALL_LOG),
    DIAGNOSIS: (*card_files.DIAGNOSIS, card_files.DIAGNOSIS_REPORT),
    SEALED_STEPS: (card_files.RESTORE, card_files.NO_BACKUP),
    BACKUP_TOOL: (card_files.RESTORE, card_files.INSTALL[0], card_files.NO_BACKUP),
    STICK_SCRIPT: (*card_files.WIFI, *card_files.INSTALL, card_files.INSTALLED),
    BUILD: (card_files.WIFI[0], card_files.INSTALL[0]),
    ACCESS: (card_files.WIFI[0],),
    DOCUMENT: (*READ_BY_THE_DEVICE, *WRITTEN_BY_THE_DEVICE),
    TEMPLATE: (card_files.WIFI[0], card_files.INSTALL[0], card_files.DIAGNOSIS[0]),
}
SURFACES = (
    REPO / "display/qml/Frame/texts/de.json",
    REPO / "remote/page/js/texts/de.json",
)


def text_files(folder: Path) -> list[Path]:
    """Return the files below a folder that are text."""
    files = [path for path in sorted(folder.rglob("*")) if path.is_file()]
    return [path for path in files if b"\0" not in path.read_bytes()[:4096]]


class CardFileNamesTest(CheckCase):
    """One list of names, used by everything that touches the card."""

    def test_every_user_names_the_files_of_the_list(self) -> None:
        for path, names in USES.items():
            text = path.read_text(encoding="utf-8")
            missing = [name for name in names if name not in text]
            self.check(
                f"{path.relative_to(REPO)} names its files of the card", not missing, missing
            )

    def test_units_look_for_the_install_trigger_on_the_card(self) -> None:
        installer = (UNITS / "aludra-install.service").read_text(encoding="utf-8")
        display = (UNITS / "aludra-display.service").read_text(encoding="utf-8")
        for name in card_files.INSTALL:
            self.check(
                f"the installer starts with {name}, the display does not",
                f"ConditionPathExists=|/media/card/{name}\n" in installer
                and f"ConditionPathExists=!/media/card/{name}\n" in display,
            )

    def test_nothing_names_a_file_the_list_does_not_know(self) -> None:
        known = {*READ_BY_THE_DEVICE, *WRITTEN_BY_THE_DEVICE}
        sources = [*text_files(ROOTFS), *sorted((REPO / "build").glob("*.sh")), STICK_SCRIPT]
        sources += [
            DOCUMENT,
            TEMPLATE,
            *SURFACES,
            *sorted((REPO / "service/frame_service").rglob("*.py")),
        ]
        unknown = {
            f"{path.relative_to(REPO)}: {name}"
            for path in sources
            for name in CARD_FILE.findall(path.read_text(encoding="utf-8", errors="replace"))
            if name not in known
        }
        self.check("every file of the card that is named is in the list", not unknown, unknown)

    def test_the_report_warns_what_it_holds(self) -> None:
        """It holds addresses and names of networks. CONTRIBUTING.md asks to attach it to issues."""
        script = DIAGNOSIS.read_text(encoding="utf-8")
        start = script.index("=== Aludra diagnosis")
        self.check(
            "right below its heading the report says what it holds",
            "names of the Wi-Fi networks" in script[start : start + 300]
            and "public" in script[start : start + 400],
        )

    def test_the_surfaces_name_the_report_the_device_writes(self) -> None:
        for path in SURFACES:
            text = path.read_text(encoding="utf-8")
            self.check(
                f"{path.relative_to(REPO)} names the diagnosis report",
                card_files.DIAGNOSIS_REPORT in text,
            )

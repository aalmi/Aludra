"""The copy of the data made of hard links, and the files whose owner has to change."""

from __future__ import annotations

import os
from pathlib import Path

from migration.aludra_migrate import data, room
from migration.aludra_migrate.host import Host, MigrationError
from tests.lib.checks import CheckCase
from tests.lib.temp import temp_dir
from tests.system.migration_case import MigrationCase
from tests.system.migration_device import RAHMEN


class LinkCopyTest(CheckCase):
    """data.link_copy: like `cp -al`, but a file of an old user is copied, not linked."""

    def setUp(self) -> None:
        work = temp_dir(self)
        self.source, self.target = work / "old", work / "new"
        (self.source / "photos").mkdir(parents=True)
        (self.source / "photos/a.jpg").write_bytes(b"jpeg")
        (self.source / "secrets.json").write_text("{}")
        (self.source / "secrets.json").chmod(0o600)
        (self.source / "latest").symlink_to("photos/a.jpg")
        (self.source / "photos").chmod(0o750)
        os.utime(self.source / "photos", ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))

    def files(self, root: Path) -> list[Path]:
        return [root / "photos/a.jpg", root / "secrets.json"]

    def test_files_are_linked_and_folders_made_anew(self) -> None:
        copied = data.link_copy(self.source, self.target, ({}, {}))
        self.check("counted", (copied.linked, copied.copied) == (3, 0), copied)
        same = [
            old.stat().st_ino == new.stat().st_ino
            for old, new in zip(self.files(self.source), self.files(self.target))
        ]
        self.check("every file is the same file", all(same), same)
        old, new = (self.source / "photos").stat(), (self.target / "photos").stat()
        self.check("the folder is a new one", old.st_ino != new.st_ino)
        self.check(
            "... with mode and time of the old",
            (old.st_mode, old.st_mtime_ns) == (new.st_mode, new.st_mtime_ns),
        )
        link = self.target / "latest"
        target = str(link.readlink()) if link.is_symlink() else ""
        self.check("a link stays a link", target == "photos/a.jpg", target)

    def test_files_of_an_old_user_are_copied(self) -> None:
        own = os.getuid()  # here the files of the test stand for those of the old user
        copied = data.link_copy(self.source, self.target, ({own: own}, {}))
        self.check("counted", copied.copied == 2, copied)
        for old, new in zip(self.files(self.source), self.files(self.target)):
            self.check(f"{new.name}: a file of its own", old.stat().st_ino != new.stat().st_ino)
            self.check(
                f"{new.name}: the same content and mode",
                (old.read_bytes(), old.stat().st_mode) == (new.read_bytes(), new.stat().st_mode),
            )
            self.check(f"{old.name}: the original has no second name", old.stat().st_nlink == 1)

    def test_a_special_file_is_refused(self) -> None:
        os.mkfifo(self.source / "pipe")
        with self.assertRaises(MigrationError):
            data.link_copy(self.source, self.target, ({}, {}))


class RoomTest(MigrationCase):
    """The room prepare needs is known before prepare has added a single user."""

    def test_files_of_old_users_count_before_their_successors_exist(self) -> None:
        self.old_device("A")
        passwd = self.root / "etc/passwd"
        own = os.getuid()  # here the files of the test stand for those of the old user
        old = f"rahmen:x:{RAHMEN}:{RAHMEN}:"
        lines = passwd.read_text().replace(old, f"rahmen:x:{own}:{RAHMEN}:", 1)
        passwd.write_text(lines)
        self.check("no successor yet", "aludra:" not in lines, lines)
        found = room.counted(Host(self.root))
        self.check("every file is one to copy", found.owned == found.files > 0, found)
        self.check("... with its bytes", found.owned_bytes > 0, found)

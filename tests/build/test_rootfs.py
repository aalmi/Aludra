"""build/rootfs.sh: the system files reach the image, and deleted ones do not stay behind."""

from __future__ import annotations

from pathlib import Path

from tests.build.script_case import ScriptCase
from tests.lib.paths import REPO, ROOTFS

MANIFEST = "usr/local/share/aludra/rootfs-files"


class RootfsTest(ScriptCase):
    """The image root is reused between builds. The script keeps it in step with rootfs/."""

    def setUp(self) -> None:
        super().setUp()
        self.files = self.project / "rootfs"

    def place(self, name: str, content: str = "x\n") -> None:
        path = self.files / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def copy(self) -> int:
        return self.run_bash(REPO / "build/rootfs.sh", str(self.project), str(self.image))

    def listed(self) -> list[str]:
        return (self.image / MANIFEST).read_text().splitlines()

    def test_files_are_copied_and_listed(self) -> None:
        self.place("etc/systemd/system/a.service", "[Unit]\n")
        self.place("usr/local/bin/b")
        (self.files / "usr/local/bin/link").symlink_to("b")
        status = self.copy()
        expected = ["etc/systemd/system/a.service", "usr/local/bin/b", "usr/local/bin/link"]
        self.check("copied and listed", status == 0 and self.listed() == expected, self.listed())
        self.check(
            "... with their content, a link as a link",
            (self.image / "etc/systemd/system/a.service").read_text() == "[Unit]\n"
            and (self.image / "usr/local/bin/link").is_symlink(),
        )

    def test_readable_whatever_the_umask_of_the_checkout(self) -> None:
        self.place("etc/systemd/system/a.service", "[Unit]\n")
        self.place("usr/local/bin/b")
        (self.files / "usr/local/bin/b").chmod(0o755)
        self.make_private(self.files)
        status = self.run_private(REPO / "build/rootfs.sh", str(self.project), str(self.image))
        self.check("copied", status == 0, self.output)
        unreadable = self.unreadable(self.image)
        self.check("every file and folder is readable for everyone", unreadable == [], unreadable)
        modes = [
            (self.image / name).stat().st_mode & 0o777
            for name in ("etc/systemd/system/a.service", "usr/local/bin/b", "etc/systemd")
        ]
        self.check(
            "... a script stays executable, nothing becomes writable",
            modes == [0o644, 0o755, 0o755],
            [oct(mode) for mode in modes],
        )

    def test_what_a_mac_leaves_in_folders_stays_out(self) -> None:
        self.place("etc/systemd/system/a.service", "[Unit]\n")
        self.place(".DS_Store")
        self.place("etc/systemd/system/.DS_Store")
        status = self.copy()
        left = sorted(str(path.relative_to(self.image)) for path in self.image.rglob(".DS_Store"))
        self.check(
            "no .DS_Store in the image or its list",
            status == 0 and left == [] and self.listed() == ["etc/systemd/system/a.service"],
            (left, self.listed()),
        )

    def test_a_file_deleted_from_rootfs_leaves_the_image(self) -> None:
        self.place("etc/udev/rules.d/90-old.rules")
        self.place("etc/udev/rules.d/90-kept.rules")
        self.copy()
        (self.files / "etc/udev/rules.d/90-old.rules").unlink()
        foreign = self.image / "etc/udev/rules.d/60-debian.rules"
        foreign.write_text("a file of the base system\n")
        status = self.copy()
        left = sorted(path.name for path in (self.image / "etc/udev/rules.d").iterdir())
        self.check(
            "the deleted file is gone; what rootfs/ has and files of Debian stay",
            status == 0 and left == ["60-debian.rules", "90-kept.rules"],
            left,
        )
        self.check(
            "the list names what is there now", self.listed() == ["etc/udev/rules.d/90-kept.rules"]
        )

    def test_a_list_that_points_outside_stops_the_build(self) -> None:
        self.place("etc/a")
        self.copy()
        outside = self.work / "outside"
        outside.write_text("not part of the image\n")
        for entry in ("../outside", "etc/../../outside", "/etc/a", ""):
            (self.image / MANIFEST).write_text(f"{entry}\n")
            status = self.copy()
            self.check(
                f"'{entry}': stops, removes nothing", status != 0 and outside.exists(), status
            )

    def test_the_rootfs_of_the_project_has_no_old_names(self) -> None:
        names = [str(path.relative_to(ROOTFS)) for path in ROOTFS.rglob("*")]
        texts = [path for path in ROOTFS.rglob("*") if path.is_file() and not _binary(path)]
        old = [name for name in names if "fotorahmen" in name]
        old += [
            str(path.relative_to(ROOTFS))
            for path in texts
            if "fotorahmen" in path.read_text(encoding="utf-8")
        ]
        self.check("rootfs/ names Aludra only", old == [], old)


def _binary(path: Path) -> bool:
    return b"\0" in path.read_bytes()[:4096]

"""build/build.sh: the two start images (initrd) are reused while nothing they come from changed.

The part runs against the stand-in container of build_parts.py. update-initramfs is a stand-in
that notes its call and writes the start image with the hook it finds in it.
"""

from __future__ import annotations

from tests.build.build_parts import NOTE, BuildPartCase

START_IMAGES = ("# Two start images", "# ---------- Boot loader")
KERNEL = "6.12.0-test"
UUID = "00000000-0000-4000-8000-000000000000"
HOOK = "etc/initramfs-tools/scripts/init-premount/aludra-stick"
# chroot <root> update-initramfs -u -k <kernel>: the start image says whether the hook was there.
CHROOT = (
    "#!/bin/sh\n"
    + NOTE
    + """if [ "$2" = update-initramfs ]; then
    mkdir -p "$1/boot"
    kind=normal
    if [ -e "$1/HOOK" ]; then kind=stick; fi
    echo "$kind" > "$1/boot/initrd.img-$5"
fi
"""
)


class StartImageTest(BuildPartCase):
    """Made again when the kernel, the hook, the configuration or a package changes."""

    def setUp(self) -> None:
        super().setUp()
        self.stand_in("chroot", CHROOT.replace("HOOK", HOOK))
        self.shared = self.root / "usr/local/share/aludra"
        self.shared.mkdir(parents=True)
        self.place("etc/initramfs-tools/conf.d/aludra", "MODULES=most\n")
        self.place("etc/modprobe.d/a.conf", "options a b=1\n")
        self.place("var/lib/dpkg/status", "Package: linux-image-amd64\n")

    def place(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def made(self, kernel: str = KERNEL, uuid: str = UUID) -> int:
        """Run the part. Return how often a start image was made."""
        self.calls.write_text("")
        status = self.run_part(START_IMAGES, KVER=kernel, SHARED=str(self.shared), ROOT_UUID=uuid)
        self.check("the part runs", status == 0, self.output)
        return sum(1 for words in self.called("chroot") if words[1] == "update-initramfs")

    def test_reused_while_nothing_changed(self) -> None:
        self.check("the first run makes both", self.made() == 2)
        self.check(
            "... the normal one for the installed system, the stick's in the image",
            (self.shared / "initrd-normal").read_text() == "normal\n"
            and (self.root / f"boot/initrd.img-{KERNEL}").read_text() == "stick\n",
        )
        self.check("... and leaves no hook behind", not (self.root / HOOK).exists())
        self.check("a second run reuses them", self.made() == 0)
        markers = [path.name for path in self.work_folder.glob(".initrd-*")]
        self.check("one marker", len(markers) == 1, markers)

    def test_made_again_after_a_change(self) -> None:
        self.made()
        changes = [
            (
                "the configuration of initramfs-tools",
                "etc/initramfs-tools/conf.d/aludra",
                "MODULES=dep\n",
            ),
            ("a new file of it", "etc/initramfs-tools/hooks/extra", "#!/bin/sh\n"),
            ("an option of a module", "etc/modprobe.d/a.conf", "options a b=2\n"),
            (
                "a package (firmware goes in too)",
                "var/lib/dpkg/status",
                "Package: firmware-realtek\n",
            ),
        ]
        for name, path, text in changes:
            self.place(path, text)
            self.check(f"{name}: made again", self.made() == 2)
        self.check("another kernel: made again", self.made("6.13.0-test") == 2)
        self.check(
            "another partition of the stick (in the hook): made again",
            self.made("6.13.0-test", "11111111-0000-4000-8000-000000000000") == 2,
        )
        markers = [path.name for path in self.work_folder.glob(".initrd-*")]
        self.check("only the marker of the latest", len(markers) == 1, markers)

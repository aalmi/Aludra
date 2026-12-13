"""The parts of the build that updates need: RAUC in the sealed system, and its bundles.

build/sealed-packages.sh runs with stand-ins for chroot, mount and apt (the real one needs the
build container). build/bundle.sh with a stand-in for rauc that keeps what it was given.
"""

from __future__ import annotations

import configparser

from tests.build.script_case import ScriptCase
from tests.lib.paths import REPO

PACKAGES = REPO / "build/sealed-packages.sh"
BUNDLE = REPO / "build/bundle.sh"
SEALED = REPO / "build/sealed.sh"
NOTE = 'echo "$(basename "$0") $*" >> "$CALLS"\n'
# chroot <overlay> ...: dpkg-query lists one package more once apt-get installed, and apt-get
# leaves in the upper layer what apt leaves (logs, lists, the sources of the build, *-old).
CHROOT = (
    "#!/bin/sh\n"
    + NOTE
    + """layer=$(dirname "$1")/layer
case "$*" in
*dpkg-query*)
    echo "base-files 13.8 source base-files 13.8 built-using "
    [ ! -e "$layer/usr/bin/rauc" ] || echo "rauc 1.13 source rauc 1.13 built-using " ;;
*"apt-get install"*)
    for folder in usr/bin var/log/apt var/lib/dpkg etc/apt var/cache/apt; do
        mkdir -p "$layer/$folder"
    done
    : > "$layer/usr/bin/rauc"
    : > "$layer/var/log/apt/history.log"
    : > "$layer/var/lib/dpkg/status"
    : > "$layer/var/lib/dpkg/status-old"
    : > "$layer/etc/apt/sources.list" ;;
esac
"""
)
# mount -t overlay ... <target>: the target gets the folders the script writes into.
MOUNT = "#!/bin/sh\n" + NOTE + 'for last; do :; done\nmkdir -p "$last/etc/apt"\n'
# rauc bundle ... <content> <bundle>: keeps the content and writes the bundle.
RAUC = (
    "#!/bin/sh\n"
    + NOTE
    + 'for a; do content=$bundle; bundle=$a; done\ncp -R "$content" "$KEEP"\n: > "$bundle"\n'
)


class SealedPackagesTest(ScriptCase):
    """RAUC goes into a layer of its own, made once, without what apt leaves behind."""

    def setUp(self) -> None:
        super().setUp()
        for name, body in (("chroot", CHROOT), ("mount", MOUNT), ("umount", "#!/bin/sh\n")):
            self.stand_in(name, body)
        (self.project / "build/pins.env").write_text("DEBIAN_SNAPSHOT=20261124T000000Z\n")
        self.root = self.work / "root"
        (self.root / "var/lib/dpkg").mkdir(parents=True)
        (self.root / "var/lib/dpkg/status").write_text("Package: base-files\n")
        self.folder = self.work / "sealed-packages"

    def make(self) -> int:
        """Run it. Return how often apt-get installed."""
        self.calls.write_text("")
        status = self.run_bash(PACKAGES, str(self.project), str(self.root), str(self.folder))
        self.check("sealed-packages.sh succeeds", status == 0, self.output)
        return sum(1 for words in self.called("chroot") if "install" in words)

    def test_rauc_in_a_layer_with_its_list(self) -> None:
        self.check("installed once", self.make() == 1)
        installs = [w for w in self.called("chroot") if "install" in w]
        self.check(
            "RAUC and its service, nothing recommended",
            installs[0][-2:] == ["rauc", "rauc-service"]
            and "--no-install-recommends" in installs[0],
            installs,
        )
        self.check(
            "the list names what came",
            (self.folder / "packages.txt").read_text()
            == "rauc 1.13 source rauc 1.13 built-using \n",
        )
        layer = self.folder / "layer"
        self.check(
            "the program and the state of dpkg stay",
            (layer / "usr/bin/rauc").exists() and (layer / "var/lib/dpkg/status").exists(),
        )
        self.check(
            "what apt leaves goes: logs, caches, *-old, the sources of the build",
            not any(
                (layer / p).exists()
                for p in ("var/log", "var/cache", "var/lib/dpkg/status-old", "etc/apt/sources.list")
            ),
        )
        self.check(
            "the image root is not touched",
            sorted(p.name for p in self.root.rglob("*")) == ["dpkg", "lib", "status", "var"],
        )

    def test_made_once_while_nothing_changed(self) -> None:
        self.make()
        self.check("a second run reuses it", self.make() == 0)
        (self.root / "var/lib/dpkg/status").write_text("Package: base-files\nPackage: linux\n")
        self.check("other packages in the image: made again", self.make() == 1)


class BundleTest(ScriptCase):
    """build/bundle.sh: a verity bundle with the system, its root hash and the hash index."""

    def setUp(self) -> None:
        super().setUp()
        self.stand_in("rauc", RAUC)
        self.system = self.work / "system.img"
        self.system.write_bytes(b"\0" * 8192)
        self.roothash = self.work / "system.roothash"
        self.roothash.write_text("d" * 64 + "\n")
        self.kept = self.work / "kept"

    def bundle(self, version: str = "1.3") -> int:
        arguments = (
            str(self.system),
            str(self.roothash),
            version,
            "cert.pem",
            "key.pem",
            str(self.work / "out.raucb"),
        )
        return self.run_bash(BUNDLE, *arguments, KEEP=str(self.kept))

    def test_the_bundle(self) -> None:
        self.check("succeeds", self.bundle() == 0, self.output)
        manifest = configparser.ConfigParser()
        manifest.read(self.kept / "manifest.raucm", encoding="utf-8")
        system = configparser.ConfigParser()
        system.read(REPO / "build/sealed/rootfs/etc/rauc/system.conf", encoding="utf-8")
        self.check(
            "for the devices RAUC is set up on, with its version",
            manifest["update"]["compatible"] == system["system"]["compatible"]
            and manifest["update"]["version"] == "1.3",
        )
        self.check("format verity", manifest["bundle"]["format"] == "verity")
        self.check(
            "the system for the slots of the system, with the hash index of adaptive updates",
            dict(manifest["image.rootfs"])
            == {"filename": "aludra-system.img", "adaptive": "block-hash-index"},
        )
        self.check(
            "the root hash beside it, for update/post-install",
            (self.kept / "aludra-system.roothash").read_text() == "d" * 64 + "\n",
        )
        call = self.called("rauc")[0]
        self.check(
            "signed, small squashfs blocks",
            call[:3] == ["bundle", "--cert=cert.pem", "--key=key.pem"]
            and "--mksquashfs-args=-comp" in call
            and "64K" in call,
            call,
        )

    def test_refused_before_rauc(self) -> None:
        self.roothash.write_text("no hash\n")
        self.check("no root hash", self.bundle() != 0 and self.called("rauc") == [])
        self.roothash.write_text("d" * 64 + "\n")
        self.check(
            "a version that is no word", self.bundle("1.3 beta") != 0 and self.called("rauc") == []
        )


class SealedLayoutTest(ScriptCase):
    """What build/sealed.sh does for updates (it needs the build container to run)."""

    def test_rauc_and_the_health_report_in_the_sealed_system(self) -> None:
        code = SEALED.read_text(encoding="utf-8")
        self.check_text(
            "the layer of sealed-packages.sh between the image root and the sealed system",
            "lowerdir=$W/sealed-packages/layer:$R" in code,
            why="the overlay needs the build container",
        )
        self.check_text(
            "programs stay executable, by their mode bits",
            "-perm -u=x" in code and 'install -D -m "$mode"' in code,
            why="install needs the build container",
        )
        self.check_text(
            "the health report starts with every start",
            'chroot "$S" systemctl enable aludra-health.service' in code,
            why="chroot needs the build container",
        )
        self.check_text(
            "the stick starts slot A, good, slot B empty",
            '"ORDER=A B" A_OK=1 A_TRY=0 B_OK=0 B_TRY=0 "A_ROOTHASH=$1"' in code,
            why="grub-editenv needs the build container",
        )

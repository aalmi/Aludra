"""build/run.sh and the fixed inputs of a build (build/pins.env), with docker as a stand-in."""

from __future__ import annotations

import re
import shutil

from tests.build.script_case import ScriptCase, build_code
from tests.lib.paths import REPO

PINS = REPO / "build/pins.env"
DIGEST = re.compile(r"^DEBIAN_IMAGE=debian:trixie-\d{8}@sha256:[0-9a-f]{64}$", re.MULTILINE)
SNAPSHOT = re.compile(r"^DEBIAN_SNAPSHOT=\d{8}T\d{6}Z$", re.MULTILINE)
# Records every argument on a line of its own, and the variables docker hands over.
DOCKER = """#!/bin/sh
for a in "$@"; do echo "$a"; done >> "$CALLS"
echo "ROOT_PW=$ROOT_PW" >> "$CALLS"
"""
# Builds the display where it lies, as display/tools/build.sh does: notes from which folder.
DISPLAY_BUILD = """#!/bin/sh
here=$(cd "$(dirname "$0")/../.." && pwd)
echo "display built in $here" >> "$CALLS"
mkdir -p "$here/display/dist"
"""
# Answers like git in a checkout: the time of the last commit, the state of the working copy
# (GIT_STATUS), and as the archive of the commit a tree with one file and the display tools.
GIT = """#!/bin/sh
case "$3" in
    status) printf '%s' "${GIT_STATUS:-}" ;;
    rev-parse) echo 0123456 ;;
    archive) mkdir -p "$CALLS.tree/display/tools" && echo committed > "$CALLS.tree/from-commit" &&
        cp "$DISPLAY_BUILD" "$CALLS.tree/display/tools/build.sh" && tar -c -C "$CALLS.tree" . ;;
    *) echo 1764000000 ;;
esac
"""


class RunScriptTest(ScriptCase):
    """The build runs in the pinned container with the time of the last commit."""

    def setUp(self) -> None:
        super().setUp()
        for name in ("build/run.sh", "build/pins.env"):
            shutil.copy(REPO / name, self.project / name)
        display = self.project / "display/tools/build.sh"
        display.parent.mkdir(parents=True)
        display.write_text(DISPLAY_BUILD)
        display.chmod(0o755)
        self.display_build = display
        self.stand_in("docker", DOCKER)
        self.stand_in("git", GIT)

    def run_build(self, *arguments: str, **variables: str) -> int:
        variables.setdefault("DISPLAY_BUILD", str(self.display_build))
        return self.run_bash(self.project / "build/run.sh", *arguments, **variables)

    def test_container_and_mounts(self) -> None:
        status = self.run_build()
        calls = self.recorded()
        image = next(
            line.split("=", 1)[1]
            for line in PINS.read_text().splitlines()
            if line.startswith("DEBIAN_IMAGE=")
        )
        self.check(
            "the display is built first, from the working copy",
            status == 0 and calls[0] == f"display built in {self.project}",
            calls,
        )
        expected = [
            "--volume", f"{self.project}:/src:ro",
            "--env", "MODE=stick",
            "--env", "SOURCE_DATE_EPOCH=1764000000",
            image, "bash", "/src/build/build.sh",
        ]  # fmt: skip
        pairs = [calls[i : i + 2] for i in range(len(calls) - 1)]
        missing = [pair for pair in zip(expected[::2], expected[1::2]) if list(pair) not in pairs]
        self.check(
            "the pinned image builds with the project read-only, stick by default, commit time",
            missing == [] and image in calls,
            missing,
        )

    def test_variables_are_handed_over_without_their_values(self) -> None:
        self.run_build("test", PUBLIC="1", ROOT_PW="geheim-im-test")
        calls = self.recorded()
        self.check(
            "PUBLIC goes to the build",
            calls[calls.index("PUBLIC") - 1 : calls.index("PUBLIC") + 1] == ["--env", "PUBLIC"],
        )
        self.check(
            "ROOT_PW reaches docker, but not on its command line",
            "geheim-im-test" not in "\n".join(calls[:-1]) and calls[-1] == "ROOT_PW=geheim-im-test",
            calls,
        )
        self.check("the test image is asked for", "MODE=test" in calls)
        self.calls.write_text("")
        self.run_build()
        self.check("unset variables are not handed over", "PUBLIC" not in self.recorded())

    def test_a_public_image_is_built_from_the_commit(self) -> None:
        (self.project / "notes-of-the-builder.txt").write_text("mine")
        status = self.run_build(PUBLIC="1")
        source = self.project / "out/public-source"
        self.check(
            "the display is built from the archive, without what git ignores in the working copy",
            self.recorded()[:1] == [f"display built in {source}"],
            self.recorded(),
        )
        self.check(
            "the container reads the archive of the commit, not the working copy",
            status == 0 and f"{source}:/src:ro" in self.recorded(),
            self.output,
        )
        self.check(
            "... which holds the commit and the display just built, nothing else of the builder",
            (source / "from-commit").is_file()
            and (source / "display/dist").is_dir()
            and not (source / "notes-of-the-builder.txt").exists(),
        )
        self.calls.write_text("")
        self.run_build()
        self.check(
            "an own build reads the working copy", f"{self.project}:/src:ro" in self.recorded()
        )

    def test_a_public_image_needs_a_clean_working_copy(self) -> None:
        status = self.run_build(PUBLIC="1", GIT_STATUS="?? plugins/mine/source.py\n")
        self.check(
            "changes git does not have: stops before anything is built",
            status == 1 and self.recorded() == [] and "clean working copy" in self.output,
            self.output,
        )

    def test_refusals(self) -> None:
        status = self.run_build("usb")
        self.check(
            "an unknown kind of image: stops before anything runs",
            status != 0 and self.recorded() == [],
        )
        bare = self.work / "bare"
        bare.mkdir()
        dirname = shutil.which("dirname")
        (bare / "dirname").symlink_to(dirname or "/usr/bin/dirname")
        status = self.run_bash(self.project / "build/run.sh", PATH=str(bare))
        self.check(
            "without Docker: stops with status 2 before the display is built",
            status == 2 and self.recorded() == [],
            self.output,
        )


class PinnedInputsTest(ScriptCase):
    """Every Debian package of a build comes from one snapshot. Dates from SOURCE_DATE_EPOCH."""

    def test_pins(self) -> None:
        text = PINS.read_text(encoding="utf-8")
        self.check("the container is pinned by digest", DIGEST.search(text) is not None, text)
        self.check("the archive is pinned to a snapshot", SNAPSHOT.search(text) is not None)
        dockerfile = (REPO / "display/tools/Dockerfile").read_text(encoding="utf-8")
        container = (REPO / "display/tools/container.sh").read_text(encoding="utf-8")
        self.check(
            "the tools container of the display uses the same pins",
            "FROM ${DEBIAN_IMAGE}" in dockerfile
            and "snapshot.debian.org/archive/debian/${DEBIAN_SNAPSHOT}" in dockerfile
            and '. "$repo/build/pins.env"' in container,
        )

    def test_build_script_uses_the_snapshot(self) -> None:
        code = build_code()
        build = "\n".join(code)
        self.check("build.sh reads the pins", ". /src/build/pins.env" in code)
        debootstrap = build[build.index("debootstrap --arch") :].split("\n\n")[0]
        self.check(
            "the base system comes from the snapshot",
            '"$SNAPSHOT/debian/$DEBIAN_SNAPSHOT"' in debootstrap,
            debootstrap,
        )
        live = [line for line in code if "deb.debian.org" in line or "security.debian.org" in line]
        self.check(
            "the live archive is only named in the sources the device keeps",
            all(line.startswith("deb http") for line in live) and len(live) == 3,
            live,
        )
        first_install = build.index("chroot $R apt-get update")
        self.check(
            "... written after every package is installed",
            build.index("deb http://deb.debian.org") > first_install,
        )
        self.check(
            "a new snapshot builds a new base system",
            "BASE=$(printf '%s' \"$SUITE $DEBIAN_SNAPSHOT $PACKAGES $LAYOUT\"" in build,
        )

    def test_dates_and_identities_are_fixed(self) -> None:
        build = "\n".join(build_code())
        self.check(
            "the version of the system is the date of SOURCE_DATE_EPOCH, not of the clock",
            'date -u -d "@$SOURCE_DATE_EPOCH" +%Y-%m-%d > "$SHARED/version"' in build
            and "date +%Y-%m-%d" not in build,
        )
        self.check(
            "compiled Python holds no time stamps", "--invalidation-mode unchecked-hash" in build
        )
        self.check(
            "file systems and partition table carry fixed identities",
            "-E hash_seed=$ROOT_UUID" in build
            and "label-id: " in build
            and build.count("mkfs.vfat -F 32 -i ") == 2,
        )
        self.check("the list of packages is written", "> /out/packages.txt" in build)

    def test_power_cut_does_not_end_in_the_emergency_shell(self) -> None:
        # The kernel line stands in the configuration build/grub.sh gives the start files.
        lines = (REPO / "build/grub.sh").read_text(encoding="utf-8").splitlines()
        kernel = next(line for line in lines if line.startswith("linux /vmlinuz"))
        self.check(
            "fsck repairs on its own after a power cut (root is locked: no emergency shell)",
            "fsck.mode=auto" in kernel and "fsck.repair=yes" in kernel,
            kernel,
        )

"""build/sources.sh: which source packages an image to publish carries next to it.

Fetching them needs the network and the build container. Tried by hand in the pinned container
with a few small packages (28.11.2026). Here: the list it fetches, how it fetches (stand-ins for
apt-get and tar) and how build.sh calls it.
"""

from __future__ import annotations

from tests.build.build_parts import PACKAGE_LIST, BuildPartCase
from tests.build.script_case import ScriptCase
from tests.lib.paths import REPO

SOURCES = REPO / "build/sources.sh"
# The shape build.sh writes (LISTED): an epoch, a binNMU, a package built from another source,
# two packages of one source, a signed kernel whose Built-Using names the kernel source.
PACKAGES = """# Debian trixie, snapshot.debian.org 20261124T000000Z
# package version source source-package source-version built-using [name (= version), ...]
dash 0.5.12-12 source dash 0.5.12-12 built-using
libgcc-s1 14.2.0-19 source gcc-14 14.2.0-19 built-using
libstdc++6 14.2.0-19 source gcc-14 14.2.0-19 built-using
perl-base 5.40.1-6 source perl 5.40.1-6 built-using
zlib1g 1:1.3.dfsg+really1.3.1-1+b1 source zlib 1:1.3.dfsg+really1.3.1-1 built-using
linux-image-amd64 6.12.57-1 source linux-signed-amd64 6.12.57+1 built-using linux (= 6.12.57-1)
# In the start files (EFI/BOOT/*.EFI, efi/*-intern.efi), from the build container:
grub-common 2.12-9 source grub2 2.12-9 built-using
""".replace("built-using\n", "built-using \n")  # dpkg-query: a space before the empty field
LISTED = (
    "${Package} ${Version} source ${source:Package} ${source:Version} built-using ${Built-Using}\\n"
)
DEB_LINES = (
    "deb [check-valid-until=no] http://snapshot.example/debian/20261124T000000Z trixie main\n"
    "# deb-src-less\n"
    "deb [check-valid-until=no] http://snapshot.example/debian-security/20261124T000000Z"
    " trixie-security main\n"
)
NOTE = 'printf "%s\\n" "$(basename "$0") $*" >> "$CALLS"\n'
# Fetches a .dsc for every name=version (the epoch is not in the file name), not for MISSING.
FAKE_APT_GET = (
    "#!/bin/sh\n"
    + NOTE
    + """[ "$1" = source ] || exit 0
for word; do
    case "$word" in -*|*::*) continue ;; esac
    name=${word%%=*} version=${word#*=}
    [ "$name" = "${MISSING:-}" ] || : > "${name}_${version#*:}.dsc"
done
"""
)
# Notes its call and every file of the folder it packs. Leaves an archive.
FAKE_TAR = (
    "#!/bin/sh\n"
    + NOTE
    + """while [ $# -gt 0 ]; do
    case "$1" in
    --file) archive=$2 ;;
    -C) folder=$2 ;;
    esac
    shift
done
(cd "$folder" && find . -type f | sed 's|^\\./|tar holds |') >> "$CALLS"
: > "$archive"
"""
)
EXPECTED = [
    "dash=0.5.12-12",
    "gcc-14=14.2.0-19",
    "grub2=2.12-9",
    "linux-signed-amd64=6.12.57+1",
    "linux=6.12.57-1",
    "perl=5.40.1-6",
    "zlib=1:1.3.dfsg+really1.3.1-1",
]


class SourceListTest(ScriptCase):
    """`build/sources.sh --list`: every source package once, with those named by Built-Using."""

    def listed(self, text: str) -> tuple[int, list[str]]:
        packages = self.work / "packages.txt"
        packages.write_text(text)
        status = self.run_bash(SOURCES, "--list", str(packages))
        return status, [line for line in self.output.splitlines() if "=" in line]

    def test_each_source_once_with_the_kernel_behind_the_signed_one(self) -> None:
        status, listed = self.listed(PACKAGES)
        self.check("the list is made", status == 0, self.output)
        self.check("each source package once, the epoch kept", listed == EXPECTED, listed)

    def test_several_packages_built_into_one(self) -> None:
        line = "example 1 source example 1 built-using rustc (= 1.85.0-1), libc (= 2.41-12)\n"
        status, listed = self.listed(line)
        self.check(
            "every entry of Built-Using",
            status == 0 and listed == ["example=1", "libc=2.41-12", "rustc=1.85.0-1"],
            listed,
        )

    def test_a_line_of_another_shape_stops_it(self) -> None:
        for line in (
            "dash 0.5.12-12\n",
            "dash 0.5.12-12 source dash 0.5.12-12 extra\n",
            "example 1 source example 1 built-using rustc 1.85.0-1\n",
        ):
            status, _ = self.listed(line)
            self.check("an unexpected line is no gap in silence", status != 0, line)


class SourcesInTheBuildTest(BuildPartCase):
    """build.sh lists the packages and fetches their sources for an image to publish."""

    def list_packages(self, public: str) -> int:
        (self.out / "debian-sources.tar").write_text("of an earlier build\n")
        return self.run_part(PACKAGE_LIST, PUBLIC=public, DEBIAN_SNAPSHOT="20261124T000000Z")

    def test_packages_txt_names_what_is_built_into_each_package(self) -> None:
        self.check("the part runs", self.list_packages("0") == 0, self.output)
        asked = [line for line in self.recorded() if "dpkg-query" in line]
        self.check(
            "source package and version of each package in the image, and of the GRUB whose code "
            "is in the start files",
            asked
            == [
                f"chroot {self.root} dpkg-query -W -f {LISTED}",
                f"dpkg-query -W -f {LISTED} grub-efi-ia32-bin grub-efi-amd64-bin grub-common",
            ],
            asked,
        )
        listed = (self.out / "packages.txt").read_text().splitlines()
        self.check(
            "packages.txt: the state of the archive, then the image, then the start files",
            listed[0] == "# Debian trixie, snapshot.debian.org 20261124T000000Z"
            and listed[2].startswith("base-files ")
            and listed[-1].startswith("grub-common "),
            listed,
        )

    def test_the_sealed_system_lists_the_packages_of_its_start_image_and_rauc(self) -> None:
        for folder, line in (
            ("initrd-sealed", "dracut-core 106-6 source dracut 106-6 built-using \n"),
            ("sealed-packages", "rauc 1.13-3 source rauc 1.13-3 built-using \n"),
        ):
            (self.work_folder / folder).mkdir(parents=True)
            (self.work_folder / folder / "packages.txt").write_text(line)
        status = self.run_part(
            PACKAGE_LIST, PUBLIC="0", DEBIAN_SNAPSHOT="20261124T000000Z", MODE="sealed"
        )
        self.check("the part runs", status == 0, self.output)
        listed = (self.out / "packages.txt").read_text().splitlines()
        self.check(
            "dracut and RAUC after the start files: their sources are offered with the others",
            listed[-4].startswith("# In the start image of the sealed system")
            and listed[-3].startswith("dracut-core ")
            and listed[-2].startswith("# In the sealed system only (RAUC)")
            and listed[-1].startswith("rauc "),
            listed,
        )

    def test_only_an_image_to_publish_gets_them_and_never_an_old_archive(self) -> None:
        self.check("the part runs", self.list_packages("0") == 0, self.output)
        self.check("an own build fetches no sources", self.called("sources.sh") == [])
        self.check(
            "... and keeps no archive of an earlier build",
            not (self.out / "debian-sources.tar").exists(),
        )
        self.check("PUBLIC=1", self.list_packages("1") == 0, self.output)
        expected = [str(self.out / "packages.txt"), f"{self.work_folder}/sources"]
        self.check(
            "fetches them from packages.txt",
            self.called("sources.sh") == [[*expected, str(self.out / "debian-sources.tar")]],
            self.called("sources.sh"),
        )
        notes = [line for line in self.recorded() if line.startswith("sources.sh:")]
        self.check(
            "... after packages.txt is written, the old archive removed first",
            notes == ["sources.sh: finds the list"],
            notes,
        )


class FetchTest(ScriptCase):
    """build/sources.sh fetches with stand-ins for apt-get and tar, in a stand-in /etc/apt."""

    def setUp(self) -> None:
        super().setUp()
        self.apt = self.work / "apt"
        (self.apt / "sources.list.d").mkdir(parents=True)
        (self.apt / "sources.list").write_text(DEB_LINES)
        script = self.project / "build/sources.sh"
        script.write_text(SOURCES.read_text(encoding="utf-8").replace("/etc/apt", str(self.apt)))
        (self.project / "build/grub.sh").write_text("grub\n")
        (self.project / "LICENSES").mkdir()
        (self.project / "LICENSES/GPL-3.0-or-later.txt").write_text("GPL\n")
        (self.work / "packages.txt").write_text(PACKAGES)
        self.stand_in("apt-get", FAKE_APT_GET)
        self.stand_in("tar", FAKE_TAR)
        self.archive = self.work / "debian-sources.tar"

    def fetch(self, **variables: str) -> int:
        work = str(self.work / "sources")
        script = self.project / "build/sources.sh"
        packages = str(self.work / "packages.txt")
        return self.run_bash(script, packages, work, str(self.archive), **variables)

    def test_the_sources_come_from_the_state_of_the_packages(self) -> None:
        status = self.fetch(SOURCE_DATE_EPOCH="1700000000")
        self.check("the archive is made", status == 0 and self.archive.is_file(), self.output)
        written = (self.apt / "sources.list.d/aludra-sources.list").read_text()
        self.check(
            "the deb lines of the build become its deb-src lines",
            written == DEB_LINES.replace("deb ", "deb-src ").replace("# deb-src-less\n", ""),
            written,
        )
        fetched = [w for w in self.called("apt-get") if w[:1] == ["source"]]
        self.check(
            "names are taken as source packages, each once",
            [words[:3] for words in fetched] == [["source", "--download-only", "--only-source"]]
            and fetched[0][-len(EXPECTED) :] == EXPECTED,
            fetched,
        )

    def test_the_archive_is_the_same_for_the_same_build_and_complete(self) -> None:
        self.check("the archive is made", self.fetch(SOURCE_DATE_EPOCH="1700000000") == 0)
        packed = next((w for w in self.called("tar") if w[:1] == ["--create"]), [])
        same = ("--sort=name", "--mtime=@1700000000", "--owner=0", "--group=0", "--numeric-owner")
        self.check("sorted, dated by the build, no owner names", set(same) <= set(packed), packed)
        held = sorted(line.split()[-1] for line in self.recorded() if line.startswith("tar holds"))
        self.check(
            "the build instructions of GRUB and the GPL go with it, and every source package",
            {"grub/grub.sh", "grub/GPL-3.0-or-later.txt", "README.txt", "packages.txt"} <= set(held)
            and "debian-sources/zlib_1.3.dfsg+really1.3.1-1.dsc" in held,
            held,
        )
        self.check("the work folder is removed", not (self.work / "sources").exists())

    def test_a_source_package_that_did_not_come_stops_the_build(self) -> None:
        status = self.fetch(MISSING="perl")
        self.check(
            "the build stops and names it, before an archive with a gap is made",
            status != 0
            and "ERROR: the source of perl 5.40.1-6 was not fetched" in self.output
            and not self.archive.exists(),
            self.output,
        )

    def test_without_a_deb_line_nothing_is_fetched(self) -> None:
        (self.apt / "sources.list").write_text("# nothing\n")
        status = self.fetch()
        self.check(
            "stops before apt-get", status != 0 and self.called("apt-get") == [], self.output
        )

"""Parts of build/build.sh, run against a stand-in container instead of read as text.

The build runs in a container that holds the project at /src and its results at /out
(build/run.sh). A part of build.sh runs here with both pointing into the temporary directory of
the test, the way shell_case.py points the fixed paths of the device scripts. What the part
calls of the container (chroot, debootstrap, mount, dpkg-query) and the other build scripts
(rootfs.sh, access.sh, ...) are stand-ins that note their call. The rest runs for real.
"""

from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from pathlib import Path

from tests.build.script_case import BUILD_SCRIPT, ScriptCase
from tests.lib.paths import REPO

# (first line, line after the part): where each part of build.sh begins and ends.
DEFINITIONS = ('PACKAGES="', "export DEBIAN_FRONTEND=noninteractive")
BASE_SYSTEM = ("mkdir -p $W", "# ---------- Configuration")
CONFIGURATION = ("# ---------- Configuration", "# Pictures for the installation")
PACKAGE_LIST = ("LISTED=", 'if [ "$MODE" = sealed ]; then')
# The scripts build.sh calls. Their own tests run them (test_rootfs.py, test_access.py, ...).
CALLED = ("rootfs.sh", "program.sh", "access.sh", "display.sh", "qml-modules.sh", "sources.sh")
NOTE = 'printf "%s\\n" "$(basename "$0") $*" >> "$CALLS"\n'
# chroot into the image root: no user exists there yet. FAIL_UNIT cannot be enabled.
# dpkg-query lists one package.
CHROOT = (
    "#!/bin/sh\n"
    + NOTE
    + """case "$2" in
id) exit 1 ;;
dpkg-query) printf 'base-files 13.8 source base-files 13.8 built-using \\n' ;;
esac
[ "$2 $3 $4" != "systemctl enable ${FAIL_UNIT:-}" ] || exit 1
"""
)
# debootstrap makes the folders the base system part writes into.
DEBOOTSTRAP = (
    "#!/bin/sh\n"
    + NOTE
    + """for word; do root=$last; last=$word; done
mkdir -p "$root/etc/apt" "$root/usr/sbin" "$root/var/lib/apt/lists"
: > "$root/from-debootstrap"
"""
)
# "install -D" of GNU (the build container) where install has no -D (macOS): the folder first.
INSTALL_D = """#!/bin/sh
if [ "$1" = -D ]; then shift; for last; do :; done; mkdir -p "$(dirname "$last")"; fi
exec /usr/bin/install "$@"
"""
# What the build container's GRUB packages give.
DPKG_QUERY = (
    "#!/bin/sh\n" + NOTE + "printf 'grub-common 2.12-9 source grub2 2.12-9 built-using \\n'\n"
)
# rootfs.sh places the scripts of the device. sources.sh says what it finds when it starts.
EXTRA = {
    "rootfs.sh": 'mkdir -p "$2/usr/local/bin" && : > "$2/usr/local/bin/aludra-example"\n',
    "access.sh": 'printf "%s\\n" "access.sh: PUBLIC=${PUBLIC:-}" >> "$CALLS"\n',
    "sources.sh": '[ -s "$1" ] && printf "%s\\n" "sources.sh: finds the list" >> "$CALLS"\n'
    '[ ! -e "$3" ] || printf "%s\\n" "sources.sh: finds an old archive" >> "$CALLS"\n',
}


def gnu(program: str) -> bool:
    """Tell whether this program is the one of GNU coreutils (it knows --version)."""
    found = subprocess.run([program, "--version"], capture_output=True, check=False)
    return found.returncode == 0


def part(bounds: tuple[str, str]) -> str:
    """Return the lines of build.sh from the line that begins with bounds[0] to bounds[1]."""
    lines = BUILD_SCRIPT.read_text(encoding="utf-8").splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith(bounds[0])]
    if len(starts) != 1:
        raise AssertionError(f"build.sh: {len(starts)} lines begin with {bounds[0]!r}")
    end = next(i for i in range(starts[0] + 1, len(lines)) if lines[i].startswith(bounds[1]))
    return "\n".join(lines[starts[0] : end]) + "\n"


def in_container(text: str, project: Path, out: Path) -> str:
    """Point the fixed places of the build container (/src, /out) to these folders."""
    for place, folder in (("/src", project), ("/out", out)):
        text = re.sub(rf"(?<![\w$./-]){place}\b", str(folder), text)
    return text


class BuildPartCase(ScriptCase):
    """A stand-in container: project, work folder, image root and the programs build.sh calls."""

    def setUp(self) -> None:
        """Create the folders and the stand-ins."""
        super().setUp()
        self.out = self.work / "out"
        self.out.mkdir()
        self.work_folder = self.work / "w"
        self.root = self.work_folder / "root"
        for name, body in (("chroot", CHROOT), ("debootstrap", DEBOOTSTRAP)):
            self.stand_in(name, body)
        self.stand_in("dpkg-query", DPKG_QUERY)
        for name in ("mount", "umount", "chown", "sed"):  # root only, sed -i differs on macOS
            self.stand_in(name, "#!/bin/sh\n" + NOTE)
        if not gnu("install"):
            self.stand_in("install", INSTALL_D)
        if shutil.which("sha256sum") is None:
            self.stand_in("sha256sum", '#!/bin/sh\nexec shasum -a 256 "$@"\n')
        for name in CALLED:
            script = self.project / "build" / name
            script.write_text("#!/bin/sh\n" + NOTE + EXTRA.get(name, ""))
        shutil.copy(REPO / "build/initial-settings.json", self.project / "build")
        self.pin("20261124T000000Z")

    def pin(self, snapshot: str) -> None:
        """Give the project a build/pins.env with this state of the Debian archive."""
        (self.project / "build/pins.env").write_text(f"DEBIAN_SNAPSHOT={snapshot}\n")

    def run_part(
        self,
        *parts: tuple[str, str],
        tail: str = "",
        environment: dict[str, str] | None = None,
        **variables: str,
    ) -> int:
        """Run these parts of build.sh with the variables of the build set. Return the status.

        The variables are those build.sh sets itself before the part (W, R, SUITE, MODE, ROOT_UUID,
        PUBLIC), as variables of the shell, not of the environment. `environment` is for the
        stand-ins. `tail` runs after the parts.
        """
        settings = {"W": str(self.work_folder), "R": str(self.root), "SUITE": "trixie"}
        settings["MODE"] = "test"
        settings["ROOT_UUID"] = "00000000-0000-4000-8000-000000000000"
        settings.update(variables)
        head = "".join(f"{name}={shlex.quote(value)}\n" for name, value in settings.items())
        code = in_container("".join(part(bounds) for bounds in parts), self.project, self.out)
        script = self.work / "part.sh"
        script.write_text("set -euo pipefail\n" + head + code + tail)
        return self.run_bash(script, **(environment or {}))

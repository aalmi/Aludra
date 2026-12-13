"""An imitated device for the scripts under rootfs/.

Their fixed paths point into a temporary directory, and the system programs they call are
stand-ins that note the call. The service package is the real one: what a script asks it
(`ask_service` of the shell library) is answered from `frame/` below the root.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from tests.lib.checks import CheckCase
from tests.lib.paths import REPO, SCRIPTS, SHELL_LIBRARY
from tests.lib.temp import temp_dir

# Fixed paths in the scripts and where they point during a test (below the temporary root).
REDIRECTED = {
    "/usr/local/lib/aludra": "lib",
    "/run/": "run/",
    "/etc/aludra": "etc/aludra",
    "/sys/class": "sys/class",
    "/media/card/": "card/",
    "/srv/aludra": "srv/aludra",
}
FOLDERS = ("bin", "run", "etc/aludra", "sys/class/net/wlan0/wireless", "card", "lib")
# "mv -T" of GNU (the device) where mv has no -T (macOS): one rename, as mv -T does it. It
# replaces a file or a link of the name and fails on a folder.
MV_T = """if [ "$1" != -T ]; then exec /bin/mv "$@"; fi
exec python3 -c 'import os, sys; os.rename(sys.argv[1], sys.argv[2])' "$2" "$3"
"""


def _gnu_mv() -> bool:
    """Tell whether mv understands -T (GNU coreutils)."""
    found = subprocess.run(["mv", "--version"], capture_output=True, check=False)
    return found.returncode == 0


class ShellCase(CheckCase):
    """Builds the imitated system in a temporary directory."""

    def setUp(self) -> None:
        """Create the folders, the shell library and the stand-ins every script needs."""
        self.root = temp_dir(self)
        for folder in (*FOLDERS, "srv/aludra"):
            (self.root / folder).mkdir(parents=True)
        self.redirect(SHELL_LIBRARY, "lib/common.sh")
        (self.root / "lib/service").symlink_to(REPO / "service")
        self.calls = self.root / "calls"
        self.calls.touch()
        self.log = f'echo "$(basename "$0") $*" >> {self.calls}\n'
        stand_ins = {"rfkill": "", "ip": "", "mount": self.log, "systemctl": self.log}
        stand_ins["findmnt"] = f"cat {self.root}/mount-options\n"
        if shutil.which("sha256sum") is None:
            stand_ins["sha256sum"] = 'shasum -a 256 "$@"\n'
        if not _gnu_mv():
            stand_ins["mv"] = MV_T

        for name, body in stand_ins.items():
            self.executable(f"bin/{name}", "#!/bin/sh\n" + body)

    def executable(self, name: str, content: str) -> Path:
        """Write an executable file below the root."""
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        path.chmod(0o755)
        return path

    def _redirected(self, text: str) -> str:
        """Return the text of a script with its fixed system paths pointing into the root."""

        def moved(match: re.Match[str]) -> str:
            return f"{self.root}/{REDIRECTED[match.group()]}"

        # Only where a path begins: "$TARGET/srv/aludra" and "/run/x/etc/aludra" stay whole.
        pattern = r"(?<![\w/$}.-])(?:" + "|".join(map(re.escape, REDIRECTED)) + ")"
        return re.sub(pattern, moved, text)

    def redirect(self, script: Path, name: str) -> Path:
        """Copy a script, with its fixed system paths pointing into the temporary root."""
        return self.executable(name, self._redirected(script.read_text(encoding="utf-8")))

    def device_script(self, name: str, **places: str) -> Path:
        """Copy a script of the device. `places` maps further fixed paths into the root."""
        text = self._redirected((SCRIPTS / name).read_text(encoding="utf-8"))
        for fixed, local in places.items():
            if fixed not in text:
                raise AssertionError(f"{name} does not name {fixed}")
            text = text.replace(fixed, f"{self.root}/{local}")
        return self.executable(name, text)

    def run_script(self, script: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
        """Run a script with the stand-ins first on the PATH. Output and errors in one text."""
        environment = {
            **os.environ,
            "PATH": f"{self.root}/bin:{os.environ['PATH']}",
            "ALUDRA_TEST": str(self.root / "frame"),
        }
        return subprocess.run(
            ["sh", str(script), *arguments],
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )

    def recorded(self) -> list[str]:
        """Return the calls the stand-ins noted, in their order."""
        return self.calls.read_text().splitlines()

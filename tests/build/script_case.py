"""A stand-in project and image root for the scripts of the image build.

The scripts run against a temporary directory. chroot, diskutil, dd and the like are
stand-ins that record their calls. The real build (Docker, about twenty minutes) is not
part of ./check.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from tests.lib.checks import CheckCase
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

WIFI = "ssid=Beispielnetz\npassword=erfundenes-passwort\n"
KEY = "ssh-ed25519 (invented, not a key) test@example\n"
# Records its arguments and, for chpasswd, the line it is fed.
FAKE_CHROOT = '#!/bin/sh\n{ echo "chroot $*"; cat; } >> "$CALLS"\n'
BUILD_SCRIPT = REPO / "build/build.sh"


def build_code() -> list[str]:
    """Return the lines of build.sh that are code, stripped."""
    text = BUILD_SCRIPT.read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if not line.lstrip().startswith("#")]


class ScriptCase(CheckCase):
    """A temporary project directory, an image root and stand-ins for system programs."""

    def setUp(self) -> None:
        """Create the directories and an empty list of calls."""
        self.work = temp_dir(self)
        self.project = self.work / "project"
        self.image = self.work / "image"
        self.calls = self.work / "calls"
        for folder in (self.project / "card-template", self.project / "build", self.image):
            folder.mkdir(parents=True)
        self.calls.touch()
        self.output = ""

    def stand_in(self, name: str, body: str) -> None:
        """Put a program of this name first on the PATH of the scripts."""
        path = self.work / "bin" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(body)
        path.chmod(0o755)

    def personal_files(self) -> None:
        """Give the project the files only an own build has."""
        (self.project / "card-template/aludra-wifi.txt").write_text(WIFI)
        (self.project / "build/authorized_keys").write_text(KEY)

    def run_bash(self, script: Path, *arguments: str, answer: str = "", **variables: str) -> int:
        """Run a script with the stand-ins and these variables. Return its status.

        `answer` is what the script reads from its input. Its output is kept in `self.output`.
        """
        environment = {
            **{name: value for name, value in os.environ.items() if name != "ROOT_PW"},
            "PATH": f"{self.work}/bin:{os.environ['PATH']}",
            "CALLS": str(self.calls),
            **variables,
        }
        result = subprocess.run(
            [shutil.which("bash") or "/bin/bash", str(script), *arguments],
            env=environment,
            input=answer,
            capture_output=True,
            text=True,
            check=False,
        )
        self.output = result.stdout + result.stderr
        return result.returncode

    def run_private(self, script: Path, *arguments: str) -> int:
        """Run a script as `run_bash` does, but under the umask 077 of a careful builder."""
        wrapper = self.work / "private.sh"
        wrapper.write_text('umask 077\nexec bash "$@"\n')
        return self.run_bash(wrapper, str(script), *arguments)

    @staticmethod
    def make_private(folder: Path) -> None:
        """Give everything below a folder the modes a checkout under the umask 077 has."""
        for path in [folder, *folder.rglob("*")]:
            if not path.is_symlink():
                path.chmod(0o700 if path.is_dir() or path.stat().st_mode & 0o100 else 0o600)

    @staticmethod
    def unreadable(folder: Path) -> list[str]:
        """Return what below a folder others could not read (or enter, for a folder)."""
        wanted = {True: 0o055, False: 0o044}
        return [
            str(path.relative_to(folder))
            for path in folder.rglob("*")
            if not path.is_symlink()
            and path.stat().st_mode & wanted[path.is_dir()] != wanted[path.is_dir()]
        ]

    def recorded(self) -> list[str]:
        """Return the calls the stand-ins noted, in their order."""
        return self.calls.read_text().splitlines()

    def called(self, program: str) -> list[list[str]]:
        """Return the arguments of every noted call of this program, in their order."""
        return [line.split()[1:] for line in self.recorded() if line.split()[:1] == [program]]

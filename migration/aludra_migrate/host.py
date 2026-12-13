"""The device as the migration sees it: its root directory and every change made to it.

Paths are given as on the device (`/etc/aludra`) and lie below `root`, which is `/` on the
device and a temporary directory in the tests. Every change goes through `Host.change`, so a
test can stop the migration before any one of them, as a power cut would.

Every file is written through a new file that is renamed over its target, a link through a
new link: after a power cut a path has either its old or its new content.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")
COMMAND_TIMEOUT_S = 600
TEMPORARY_SUFFIX = ".migration-tmp"


class MigrationError(Exception):
    """A step cannot be done. The message says why, for the owner."""


def sync_directory(directory: Path) -> None:
    """Make a rename or removal in `directory` survive a power cut."""
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class Host:
    """The root of the device, the changes made to it and the programs started on it."""

    def __init__(self, root: Path, live: bool | None = None) -> None:
        """Use `root`. `live` says whether systemd runs there (default: as it finds it)."""
        self.root = root
        self.live = self.path("/run/systemd/system").is_dir() if live is None else live
        # Called with a description before every change. The tests stop the migration here.
        self.before_change: Callable[[str], None] | None = None

    def path(self, device_path: str) -> Path:
        """Return where a path of the device lies below the root."""
        return self.root / device_path.lstrip("/")

    def change(self, description: str, action: Callable[[], T]) -> T:
        """Make one change to the device."""
        if self.before_change:
            self.before_change(description)
        return action()

    def write(self, device_path: str, content: str | bytes, mode: int = 0o644) -> None:
        """Give a file new content, completely or not at all."""
        self.change(
            f"write {device_path}", lambda: self._write(self.path(device_path), content, mode)
        )

    def place(self, device_path: str, content: bytes, mode: int = 0o644) -> None:
        """Write a file unless it has this content and mode already."""
        path = self.path(device_path)
        try:
            same = stat.S_IMODE(path.stat().st_mode) == mode and path.read_bytes() == content
        except FileNotFoundError:
            same = False
        if not same:
            self.write(device_path, content, mode)

    @staticmethod
    def _write(path: Path, content: str | bytes, mode: int) -> None:
        data = content.encode("utf-8") if isinstance(content, str) else content
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}{TEMPORARY_SUFFIX}")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(descriptor, "wb") as file:
            os.fchmod(file.fileno(), mode)
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
        sync_directory(path.parent)

    def link(self, device_path: str, target: str) -> None:
        """Make `device_path` a symbolic link to `target` (unless it is one already)."""
        path = self.path(device_path)
        if path.is_symlink() and str(path.readlink()) == target:
            return
        self.change(f"link {device_path} -> {target}", lambda: self._link(path, target))

    @staticmethod
    def _link(path: Path, target: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}{TEMPORARY_SUFFIX}")
        if temporary.is_symlink() or temporary.exists():
            temporary.unlink()
        temporary.symlink_to(target)
        temporary.replace(path)
        sync_directory(path.parent)

    def rename(self, old: str, new: str) -> None:
        """Give a file or directory a new name in one step."""

        def rename() -> None:
            self.path(old).rename(self.path(new))
            sync_directory(self.path(new).parent)

        self.change(f"rename {old} -> {new}", rename)

    def remove(self, device_path: str) -> None:
        """Remove a file or link. Nothing happens if there is none."""
        path = self.path(device_path)
        if not (path.is_symlink() or path.exists()):
            return

        def remove() -> None:
            path.unlink()
            sync_directory(path.parent)

        self.change(f"remove {device_path}", remove)

    def remove_tree(self, device_path: str) -> None:
        """Remove a directory with everything in it (or a file). Nothing if there is none."""
        path = self.path(device_path)
        if path.is_symlink() or path.is_file():
            self.remove(device_path)
        elif path.exists():
            self.change(f"remove {device_path}/", lambda: _remove_tree(path))

    def make_directory(self, device_path: str, mode: int = 0o755) -> None:
        """Create a directory (and its parents) if it is missing."""
        path = self.path(device_path)
        if not path.is_dir():
            self.change(f"create {device_path}/", lambda: path.mkdir(mode, parents=True))

    def sync(self) -> None:
        """Write everything still held in memory to the disks (files copied without fsync)."""
        self.change("sync the file systems", os.sync)

    def run(self, *command: str, environment: Mapping[str, str] | None = None) -> str:
        """Start a program and return its output. A failure raises MigrationError."""
        return self.change(" ".join(command), lambda: self._run(command, environment))

    @staticmethod
    def _run(command: tuple[str, ...], environment: Mapping[str, str] | None) -> str:
        try:
            done = subprocess.run(
                command,
                env=dict(environment) if environment is not None else None,
                capture_output=True,
                text=True,
                timeout=COMMAND_TIMEOUT_S,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise MigrationError(f"{command[0]} could not be started: {error}") from error
        if done.returncode != 0:
            said = (done.stderr.strip() or done.stdout.strip())[-1500:]
            raise MigrationError(f"{' '.join(command)} failed ({done.returncode}): {said}")
        return done.stdout

    @staticmethod
    def ask(*command: str) -> bool:
        """Start a program that only answers a question. True if it says yes (status 0)."""
        try:
            done = subprocess.run(
                command, capture_output=True, timeout=COMMAND_TIMEOUT_S, check=False
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise MigrationError(f"{command[0]} could not be started: {error}") from error
        return done.returncode == 0


def _remove_tree(path: Path) -> None:
    shutil.rmtree(path)
    sync_directory(path.parent)

#!/usr/bin/python3
"""grub-editenv of the sealed system: reads and changes the environment block of GRUB.

Usage: grub-editenv <file> list | set <name>=<value>... | unset <name>...

The calls RAUC's GRUB backend makes (`list`, `set`), for /run/aludra/esp/EFI/BOOT/grubenv
(/etc/rauc/system.conf). That place is the EFI partition, which is mounted only while the block is
read or written (docs/updates.md): the partition GRUB names as aludra.efi. One call
at a time (a lock in /run).

GRUB writes the same block itself before every start (save_env, the try of a slot) and does so in
place, into the sectors the file has. So does this: the block keeps its size and its place, and
the file system around it is not touched. Before a change the block as it was goes to
grubenv.old, which GRUB reads when grubenv lost both root hashes, should a power cut break the
block in the moment it is written.
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

SIZE = 1024
HEADER = "# GRUB Environment Block\n"
ESP = Path("/run/aludra/esp")
LOCK = Path("/run/aludra/grubenv.lock")
COMMAND_LINE = Path("/proc/cmdline")
PARTITIONS = Path("/dev/disk/by-partuuid")
EFI_ARGUMENT = "aludra.efi=PARTUUID="


class BlockError(Exception):
    """The block cannot be read or the change does not fit."""


def parse(block: bytes) -> dict[str, str]:
    """Return the names and values of an environment block."""
    text = block.decode("utf-8", "replace")
    if not text.startswith(HEADER):
        raise BlockError("not an environment block of GRUB")
    values = {}
    for line in text[len(HEADER) :].split("\n"):
        if "=" in line and not line.startswith("#"):
            name, value = line.split("=", 1)
            values[name] = value
    return values


def render(values: dict[str, str]) -> bytes:
    """Return the block for these names and values, filled to its size with '#'."""
    for name, value in values.items():
        if not name or any(sign in name + value for sign in "\n\\") or "=" in name:
            raise BlockError(f"cannot keep {name!r} in the block")
    text = HEADER + "".join(f"{name}={value}\n" for name, value in values.items())
    block = text.encode()
    if len(block) > SIZE:
        raise BlockError("the block would be larger than 1024 bytes")
    return block + b"#" * (SIZE - len(block))


def write_in_place(path: Path, block: bytes) -> None:
    """Write the block into the file where it is, or make the file if it has not the size."""
    if path.is_file() and path.stat().st_size == SIZE:
        with path.open("r+b") as file:
            file.write(block)
            file.flush()
            os.fsync(file.fileno())
        return
    fresh = path.with_name(path.name + ".new")
    with fresh.open("wb") as file:
        file.write(block)
        file.flush()
        os.fsync(file.fileno())
    fresh.replace(path)


def change(path: Path, wanted: dict[str, str | None]) -> None:
    """Set (a value) or remove (None) names in the block. Keep the block as it was as .old."""
    before = path.read_bytes() if path.is_file() else render({})
    values = parse(before)
    for name, value in wanted.items():
        if value is None:
            values.pop(name, None)
        else:
            values[name] = value
    block = render(values)
    if block == before:
        return
    write_in_place(path.with_name(path.name + ".old"), before)
    write_in_place(path, block)


def efi_partition() -> Path:
    """Return the EFI partition GRUB was started from, as it named it on the command line."""
    for word in COMMAND_LINE.read_text(encoding="utf-8").split():
        if word.startswith(EFI_ARGUMENT):
            return PARTITIONS / word[len(EFI_ARGUMENT) :].lower()
    raise BlockError("GRUB named no EFI partition (aludra.efi)")


@contextlib.contextmanager
def opened(path: Path, writing: bool) -> Iterator[None]:
    """Hold the lock, and keep the EFI partition mounted while the block is used (if there)."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if ESP not in path.parents or os.path.ismount(ESP):
            yield
            return
        ESP.mkdir(parents=True, exist_ok=True)
        options = "rw,noatime,flush" if writing else "ro"
        subprocess.run(
            ["mount", "-t", "vfat", "-o", options, str(efi_partition()), str(ESP)], check=True
        )
        try:
            yield
        finally:
            os.sync()
            subprocess.run(["umount", str(ESP)], check=False)


def wanted_of(command: str, arguments: list[str]) -> dict[str, str | None]:
    """Return what `set` or `unset` asks for."""
    if command == "set":
        if not all("=" in argument for argument in arguments):
            raise BlockError("set takes <name>=<value>")
        return {a.split("=", 1)[0]: a.split("=", 1)[1] for a in arguments}
    return dict.fromkeys(arguments)


def main(arguments: list[str]) -> int:
    """Run one call as grub-editenv does. Return its status."""
    if len(arguments) < len(("<file>", "<command>")) or arguments[1] not in (
        "list",
        "set",
        "unset",
    ):
        print(__doc__.splitlines()[2], file=sys.stderr)
        return 2
    path, command = Path(arguments[0]), arguments[1]
    try:
        with opened(path, writing=command != "list"):
            if command == "list":
                for name, value in parse(path.read_bytes()).items():
                    print(f"{name}={value}")
            else:
                change(path, wanted_of(command, arguments[2:]))
    except (OSError, subprocess.CalledProcessError, BlockError) as error:
        print(f"grub-editenv: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

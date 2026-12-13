"""A GUID partition table as build/build.sh writes it with sfdisk, made and read in Python.

Used by the tests of write-stick.sh: `stick_head()` stands in for out/stick-head.img, `read()`
checks what the script made of it on a stick, independently of the script's own arithmetic.
"""

from __future__ import annotations

import struct
import uuid
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SECTOR = 512
ENTRIES = 128
ENTRY_SIZE = 128
TABLE_SECTORS = ENTRIES * ENTRY_SIZE // SECTOR
HEADER = struct.Struct("<8sIIIIQQQQ16sQIII")
ENTRY = struct.Struct("<16s16sQQQ72s")
ESP = uuid.UUID("C12A7328-F81F-11D2-BA4B-00A0C93EC93B")
LINUX = uuid.UUID("0FC63DAF-8483-4772-8E79-3D69D8477DE4")
BASIC_DATA = uuid.UUID("EBD0A0A2-B9E5-4433-87C0-68B6B72699C7")
# Partitions of a small head: boot and system of 1 MiB each, then ALUDRA (sectors).
Layout = tuple[tuple[Any, ...], ...]
LAYOUT: Layout = (
    ("FRBOOT", ESP, 2048, 4095),
    ("FRROOT", LINUX, 4096, 6143),
    ("ALUDRA", BASIC_DATA, 6144),
)
# The same for the sealed system: efi, system-a, the placeholder system-b, data, then ALUDRA.
SEALED_LAYOUT: Layout = (
    ("efi", ESP, 2048, 4095),
    ("system-a", LINUX, 4096, 6143),
    ("system-b", LINUX, 6144, 8191),
    ("data", LINUX, 8192, 10239),
    ("ALUDRA", BASIC_DATA, 10240),
)


def renamed(layout: Layout, name: str) -> Layout:
    """Return the layout with another name for its last partition, the photo volume.

    FOTOS makes the head of a build from before the photo volume was renamed to ALUDRA.
    """
    return (*layout[:-1], (name, *layout[-1][1:]))


class TableError(Exception):
    """The disk holds no valid GPT."""


@dataclass
class Table:
    """What a valid GPT on a disk says."""

    last_usable: int
    backup_at: int
    partitions: list[tuple[str, uuid.UUID, int, int]]
    mbr_sectors: int


def _entries(disk_sectors: int, layout: Layout) -> bytes:
    last_usable = disk_sectors - 2 - TABLE_SECTORS
    table = b""
    for name, kind, first, *last in layout:
        end = last[0] if last else last_usable
        label = name.encode("utf-16-le")
        table += ENTRY.pack(kind.bytes_le, uuid.uuid4().bytes_le, first, end, 0, label)
    return table.ljust(ENTRIES * ENTRY_SIZE, b"\0")


def _header(my_lba: int, other_lba: int, entries_lba: int, disk_sectors: int, crc: int) -> bytes:
    fields = [b"EFI PART", 0x10000, HEADER.size, 0, 0, my_lba, other_lba, 34]
    fields += [disk_sectors - 2 - TABLE_SECTORS, uuid.uuid4().bytes_le, entries_lba, ENTRIES]
    fields += [ENTRY_SIZE, crc]
    header = HEADER.pack(*fields)
    sealed = header[:16] + struct.pack("<I", zlib.crc32(header)) + header[20:]
    return sealed.ljust(SECTOR, b"\0")


def stick_head(path: Path, disk_sectors: int, layout: Layout = LAYOUT) -> None:
    """Write the head of an image built for a disk of this many sectors: table and partitions.

    The head ends where the photo volume, the last partition, begins.
    """
    entries = _entries(disk_sectors, layout)
    mbr = bytearray(SECTOR)
    mbr[446:462] = struct.pack("<B3sB3sII", 0, b"\0\2\0", 0xEE, b"\xff\xff\xff", 1, 0xFFFFFFFF)
    mbr[510:512] = b"\x55\xaa"
    header = _header(1, disk_sectors - 1, 2, disk_sectors, zlib.crc32(entries))
    head_sectors = int(layout[-1][2])
    content = bytes(range(256)) * ((head_sectors - 2 - TABLE_SECTORS) * SECTOR // 256)
    path.write_bytes(bytes(mbr) + header + entries + content)


def _sectors(path: Path, first: int, count: int) -> bytes:
    with path.open("rb") as disk:
        disk.seek(first * SECTOR)
        return disk.read(count * SECTOR)


def _checked_header(path: Path, lba: int) -> tuple[Any, ...]:
    raw = _sectors(path, lba, 1)[: HEADER.size]
    fields = HEADER.unpack(raw)
    if fields[0] != b"EFI PART" or fields[5] != lba:
        raise TableError(f"no GPT header at sector {lba}")
    zeroed = raw[:16] + b"\0\0\0\0" + raw[20:]
    if zlib.crc32(zeroed) != fields[3]:
        raise TableError(f"checksum of the header at sector {lba} is wrong")
    entries = _sectors(path, int(fields[10]), TABLE_SECTORS)
    if zlib.crc32(entries) != fields[13]:
        raise TableError(f"checksum of the entries of the header at sector {lba} is wrong")
    return fields


def read(path: Path) -> Table:
    """Read and check primary and backup GPT of a disk (a file). Raise TableError if invalid."""
    last = path.stat().st_size // SECTOR - 1
    primary = _checked_header(path, 1)
    backup = _checked_header(path, last)
    disk = _sectors(path, 0, 2 + TABLE_SECTORS)
    same = primary[7:10] == backup[7:10] and primary[13] == backup[13]
    if primary[6] != last or backup[6] != 1 or backup[10] != last - TABLE_SECTORS or not same:
        raise TableError("primary and backup header do not point at each other")
    partitions = []
    for number in range(ENTRIES):
        offset = 2 * SECTOR + number * ENTRY_SIZE
        kind, _, first, end, _, label = ENTRY.unpack(disk[offset : offset + ENTRY_SIZE])
        if kind != bytes(16):
            name = label.decode("utf-16-le").rstrip("\0")
            partitions.append((name, uuid.UUID(bytes_le=kind), first, end))
    mbr_sectors = struct.unpack("<I", disk[446 + 12 : 446 + 16])[0]
    return Table(int(primary[8]), last, partitions, mbr_sectors)

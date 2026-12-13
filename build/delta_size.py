"""How much an adaptive update of RAUC would fetch from one system image to the next.

RAUC's adaptive mode `block-hash-index` hashes the new image in blocks of 4 KiB and fetches only
the blocks that neither the running slot nor the slot being written holds already. The rest it
copies from there. This measures that for two system images of `build/run.sh sealed`,
with the running slot holding the old image and, to be on the
safe side, nothing usable in the slot being written:

- blocks of the new image that the old one does not hold anywhere (as RAUC counts them),
- what that is when fetched from a bundle: RAUC reads the image out of the squashfs of the
  bundle, so every block that is needed costs the whole compressed squashfs block it lies in.
  Estimated with xz at the block size the plan names (64 KiB) and at the default (128 KiB).
- the hash index of the new image, which RAUC fetches whole before anything else (32 bytes per
  block, compressed: the hashes of empty blocks are all the same).

Usage: python3 build/delta_size.py <old image> <new image> [<new image> ...]
Not part of ./check (it reads images of some gigabytes). Its arithmetic is tested there.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

BLOCK = 4096
SQUASHFS_BLOCKS = (64 * 1024, 128 * 1024)
MEBIBYTE = 1024 * 1024


def blocks(image: BinaryIO) -> Iterator[bytes]:
    """Yield the image in blocks of 4 KiB."""
    while block := image.read(BLOCK):
        yield block


def block_hashes(path: Path) -> set[bytes]:
    """Return the SHA-256 of every block of an image (the block hash index of RAUC)."""
    with path.open("rb") as image:
        return {hashlib.sha256(block).digest() for block in blocks(image)}


def index_bytes(path: Path) -> int:
    """Return the compressed size of the block hash index of an image."""
    with path.open("rb") as image:
        index = b"".join(hashlib.sha256(block).digest() for block in blocks(image))
    return len(lzma.compress(index, preset=6))


def missing_blocks(path: Path, known: set[bytes]) -> list[int]:
    """Return the numbers of the blocks of the image whose content is not known, once each."""
    missing, seen = [], set(known)
    with path.open("rb") as image:
        for number, block in enumerate(blocks(image)):
            digest = hashlib.sha256(block).digest()
            if digest not in seen:
                seen.add(digest)
                missing.append(number)
    return missing


def fetched_bytes(path: Path, missing: list[int], chunk: int) -> int:
    """Return the compressed size of each squashfs block (`chunk` bytes) with a missing block."""
    chunks = sorted({number * BLOCK // chunk for number in missing})
    total = 0
    with path.open("rb") as image:
        for index in chunks:
            image.seek(index * chunk)
            total += len(lzma.compress(image.read(chunk), preset=6))
    return total


def found_blocks(path: Path) -> int:
    """Return the number of blocks of an image."""
    return path.stat().st_size // BLOCK


def compare(old: Path, new: Path, known: set[bytes]) -> dict[str, object]:
    """Return what an update from the old image to the new one would fetch."""
    missing = missing_blocks(new, known)
    found: dict[str, object] = {
        "image": new.name,
        "blocks": found_blocks(new),
        "missing blocks": len(missing),
        "missing MiB": round(len(missing) * BLOCK / MEBIBYTE, 1),
    }
    for chunk in SQUASHFS_BLOCKS:
        size = fetched_bytes(new, missing, chunk)
        found[f"fetched MiB, squashfs blocks of {chunk // 1024} KiB, xz"] = round(
            size / MEBIBYTE, 1
        )
    found["hash index MiB, xz"] = round(index_bytes(new) / MEBIBYTE, 1)
    found["whole image MiB, xz"] = round(
        fetched_bytes(new, list(range(found_blocks(new))), MEBIBYTE) / MEBIBYTE, 1
    )
    found["from"] = old.name
    return found


def main() -> int:
    """Compare each new image with the old one and print the findings as JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path, nargs="+")
    arguments = parser.parse_args()
    known = block_hashes(arguments.old)
    findings = [compare(arguments.old, new, known) for new in arguments.new]
    print(json.dumps(findings, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""build/delta_size.py: what an adaptive update of RAUC would fetch, counted on small images."""

from __future__ import annotations

import importlib.util
import lzma
import sys
from pathlib import Path
from types import ModuleType

from tests.lib.checks import CheckCase
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

BLOCK = 4096


def tool() -> ModuleType:
    """Load build/delta_size.py (build/ is no package)."""
    spec = importlib.util.spec_from_file_location("delta_size", REPO / "build/delta_size.py")
    if spec is None or spec.loader is None:
        raise ImportError("build/delta_size.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["delta_size"] = module
    spec.loader.exec_module(module)
    return module


def block(fill: int) -> bytes:
    """A block of 4 KiB that differs from every other fill."""
    return bytes([fill]) * BLOCK


class DeltaSizeTest(CheckCase):
    """Blocks RAUC has are not fetched, wherever they lie. The squashfs block is the unit."""

    def setUp(self) -> None:
        self.delta = tool()
        self.folder = temp_dir(self)

    def image(self, name: str, *fills: int) -> Path:
        path = self.folder / name
        path.write_bytes(b"".join(block(fill) for fill in fills))
        return path

    def test_only_blocks_the_old_image_does_not_hold_count(self) -> None:
        old = self.image("old", 1, 2, 3, 0, 0, 0)
        # moved (3 at the front), changed (7), the same new block twice (9), empty blocks
        new = self.image("new", 3, 1, 7, 9, 9, 0)
        known = self.delta.block_hashes(old)
        missing = self.delta.missing_blocks(new, known)
        self.check("a block is fetched once, a moved one not at all", missing == [2, 3], missing)

    def test_a_missing_block_costs_its_whole_squashfs_block(self) -> None:
        new = self.image("new", *range(1, 33))  # 128 KiB: two squashfs blocks of 64 KiB
        chunk = 64 * 1024
        fetched = self.delta.fetched_bytes(new, [0, 1, 20], chunk)
        content = new.read_bytes()
        expected = sum(
            len(lzma.compress(content[i * chunk : (i + 1) * chunk], preset=6)) for i in (0, 1)
        )
        self.check(
            "both squashfs blocks, each once and compressed",
            fetched == expected,
            (fetched, expected),
        )
        self.check("none for nothing missing", self.delta.fetched_bytes(new, [], chunk) == 0)

    def test_the_findings_of_an_update(self) -> None:
        old = self.image("old", 1, 2, 0, 0)
        new = self.image("new", 1, 5, 0, 0)
        found = self.delta.compare(old, new, self.delta.block_hashes(old))
        self.check("one block of four", (found["blocks"], found["missing blocks"]) == (4, 1), found)
        self.check(
            "with the hash index and the whole image to compare",
            {"hash index MiB, xz", "whole image MiB, xz"} <= set(found),
            found,
        )

"""Makes a QR code from bytes: the one entry to `encoding`, `layout` and `masks`.

    from frame_kit import qr
    rows = qr.encode(b"https://example.org").rows

Written for the plugin `guests` after descriptions of the method (plugins/guests/README.md
names them and how the result was checked), with the standard library only. In the kit since
the frame itself shows a code as well (pairing a phone). The parts:
`encoding` turns the bytes into codewords with their error correction (`reed_solomon`),
`layout` draws the fixed patterns and lays the codewords, `masks` tries the eight masks and
rates them.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import encoding, layout, masks


@dataclass(frozen=True)
class Code:
    """A finished symbol: `rows` are its modules as text of 0 (light) and 1 (dark)."""

    version: int
    level: str
    mask: int
    rows: list[str]


def encode(content: bytes, mask: int | None = None) -> Code:
    """Return the smallest code (versions 1 to 11) that holds `content` in byte mode.

    The level is M, or Q where that needs no larger version. Without `mask` the best of the
    eight is chosen. Raises ValueError when the content is too long.
    """
    form = encoding.fitting(len(content))
    grid = layout.blank(form.version)
    layout.place(grid, encoding.codewords(content, form))
    level_bits = encoding.LEVEL_BITS[form.level]
    if mask is None:
        mask, finished = masks.best(grid, level_bits)
    else:
        finished = masks.masked(grid, mask)
        layout.write_format(finished, level_bits, mask)
    return Code(form.version, form.level, mask, finished.rows())

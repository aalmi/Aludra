"""Reads a QR code back from its modules, for the tests: the way of the encoder, backwards.

No reader for pictures and no error correction: it takes a clean matrix, finds level and mask
in the format information, takes the mask off, collects the codewords, undoes the weaving of
the blocks and checks every block by its syndromes: the values of the block, read as a
polynomial, at the powers of 2, which are all zero for an undamaged block. That is another
calculation than the division the encoder does.
"""

from __future__ import annotations

from dataclasses import dataclass

from frame_kit.qr import encoding, layout, masks, reed_solomon

LEVEL_OF_BITS = {bits: level for level, bits in encoding.LEVEL_BITS.items()}
BYTE = 8


@dataclass(frozen=True)
class Reading:
    """What a symbol says: its version, level and mask, and the bytes it carries."""

    version: int
    level: str
    mask: int
    content: bytes
    sound: bool  # every block has syndromes of zero


def _bits_at(rows: list[str], cells: list[layout.Cell]) -> int:
    """Return the modules of the cells as a number, the first cell as its lowest bit."""
    return sum(int(rows[row][column]) << bit for bit, (row, column) in enumerate(cells))


def read_format(rows: list[str]) -> tuple[int, int]:
    """Return the level bits and the mask. Both copies have to agree and hold their check bits."""
    first, second = (_bits_at(rows, cells) for cells in layout.format_cells(len(rows)))
    if first != second:
        raise ValueError("the two copies of the format information differ")
    named = (first ^ layout.FORMAT_MASK) >> layout.FORMAT_CHECK_BITS
    level_bits, mask = divmod(named, 1 << layout.MASK_BITS)
    if layout.format_bits(level_bits, mask) != first:
        raise ValueError("the check bits of the format information are wrong")
    return level_bits, mask


def syndromes(block: list[int], count: int) -> list[int]:
    """Return the block as a polynomial at 2^0 to 2^(count-1)."""
    values = []
    for exponent in range(count):
        value = 0
        for byte in block:
            value = reed_solomon.multiply(value, reed_solomon.POWER[exponent]) ^ byte
        values.append(value)
    return values


def _unwoven(codewords: list[int], form: encoding.Shape) -> list[list[int]]:
    """Return the blocks, each with its data and its error correction codewords."""
    lengths = [len(block) for block in encoding.split([0] * form.data, form)]
    # The data codewords were woven first: the first of every block, the second, ...
    owners = [
        number for at in range(max(lengths)) for number, length in enumerate(lengths) if at < length
    ]
    # ... then the error correction codewords, of which every block has as many.
    owners += [at % form.blocks for at in range(form.correction * form.blocks)]
    blocks: list[list[int]] = [[] for _ in lengths]
    for number, byte in zip(owners, codewords):
        blocks[number].append(byte)
    return blocks


def _codewords(rows: list[str], version: int, mask: int, count: int) -> list[int]:
    """Return the codewords of a symbol in the order they were laid."""
    grid = layout.blank(version)
    grid.dark = [[int(module) for module in row] for row in rows]
    plain = masks.masked(grid, mask)  # masking twice gives the unmasked modules back
    bits = "".join(str(plain.dark[row][column]) for row, column in layout.data_cells(grid))
    return [int(bits[at : at + BYTE], 2) for at in range(0, count * BYTE, BYTE)]


def _content(data: bytes, form: encoding.Shape) -> bytes:
    """Return the bytes a stream of data codewords in byte mode carries."""
    stream = int.from_bytes(data, "big")
    after_head = len(data) * BYTE - encoding.MODE_BITS - form.count_bits
    mode, length = divmod(stream >> after_head, 1 << form.count_bits)
    if mode != encoding.BYTE_MODE:
        raise ValueError("not byte mode")
    carried = stream >> (after_head - length * BYTE)
    return (carried & ((1 << length * BYTE) - 1)).to_bytes(length, "big")


def read(rows: list[str]) -> Reading:
    """Read a clean symbol in byte mode of versions 1 to 11."""
    version = (len(rows) - 17) // 4
    level_bits, mask = read_format(rows)
    form = encoding.shape(version, LEVEL_OF_BITS[level_bits])
    blocks = _unwoven(_codewords(rows, version, mask, form.total), form)
    sound = all(not any(syndromes(block, form.correction)) for block in blocks)
    data = bytes(byte for block in blocks for byte in block[: len(block) - form.correction])
    return Reading(version, form.level, mask, _content(data, form), sound)

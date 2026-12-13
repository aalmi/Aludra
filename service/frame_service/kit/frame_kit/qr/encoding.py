"""From bytes to the codewords of a QR code: byte mode, padding, blocks, error correction.

The bytes are written in byte mode (any value, eight bits each): four bits that name the mode,
the number of bytes, the bytes, a terminator, and padding up to the capacity of the version.
The data codewords are split into blocks, every block gets its Reed-Solomon codewords, and
the blocks are woven together so that damage in one place is spread over all of them.

Built are versions 1 to 11 at level M, and versions 1 to 4 at the stronger level Q. That
holds the longest Wi-Fi access the plugin `guests` can describe (215 bytes). `BLOCKS` is the part of
the standard's table for them. Level Q is taken where it needs no larger version than M, and
from version 5 on that never happens: what fits there at Q fits one version lower at M.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import layout, reed_solomon

BYTE_MODE = 0b0100
MODE_BITS = 4
TERMINATOR_BITS = 4
COUNT_BITS_SHORT = 8  # the number of bytes takes 8 bits up to version 9,
COUNT_BITS_LONG = 16  # and 16 from version 10
FIRST_VERSION_WITH_LONG_COUNT = 10
PAD_CODEWORDS = (0xEC, 0x11)  # fill what is left, in turn
BITS_PER_CODEWORD = layout.BITS_PER_CODEWORD
# What the format information calls the levels.
LEVEL_BITS = {"M": 0b00, "Q": 0b11}
# Per level, from version 1 on: (error correction codewords per block, number of blocks).
BLOCKS: dict[str, tuple[tuple[int, int], ...]] = {
    "M": (
        (10, 1), (16, 1), (26, 1), (18, 2), (24, 2), (16, 4),
        (18, 4), (22, 4), (22, 5), (26, 5), (30, 5),
    ),
    "Q": ((13, 1), (22, 1), (18, 2), (26, 2)),
}  # fmt: skip
STRONGEST_FIRST = ("Q", "M")


@dataclass(frozen=True)
class Shape:
    """How the codewords of one version at one level are divided."""

    version: int
    level: str
    total: int  # all codewords
    correction: int  # error correction codewords per block
    blocks: int

    @property
    def data(self) -> int:
        """Return the number of data codewords."""
        return self.total - self.correction * self.blocks

    @property
    def count_bits(self) -> int:
        """Return how many bits hold the number of bytes."""
        long = self.version >= FIRST_VERSION_WITH_LONG_COUNT
        return COUNT_BITS_LONG if long else COUNT_BITS_SHORT

    @property
    def capacity(self) -> int:
        """Return how many bytes fit in byte mode."""
        return (self.data * BITS_PER_CODEWORD - MODE_BITS - self.count_bits) // BITS_PER_CODEWORD


def shape(version: int, level: str) -> Shape:
    """Return the division of a version at a level. ValueError where none is built."""
    table = BLOCKS[level]
    if not layout.MIN_VERSION <= version < layout.MIN_VERSION + len(table):
        raise ValueError("this version is not built at this level")
    correction, blocks = table[version - layout.MIN_VERSION]
    return Shape(version, level, layout.codeword_count(version), correction, blocks)


def fitting(length: int) -> Shape:
    """Return the smallest version that holds `length` bytes, at the strongest level that does."""
    for version in range(layout.MIN_VERSION, layout.MAX_VERSION + 1):
        levels = [level for level in STRONGEST_FIRST if version <= len(BLOCKS[level])]
        forms = [shape(version, level) for level in levels]
        fits = [form for form in forms if length <= form.capacity]
        if fits:
            return fits[0]
    raise ValueError("too long for a code of version 11")


def data_codewords(content: bytes, form: Shape) -> list[int]:
    """Return the data codewords of `content`: mode, length, bytes, terminator and padding."""
    if len(content) > form.capacity:
        raise ValueError("too long for this version and level")
    content_bits = len(content) * BITS_PER_CODEWORD
    head = BYTE_MODE << form.count_bits | len(content)
    used = MODE_BITS + form.count_bits + content_bits
    # The terminator is cut short where the room ends. Then zeros up to a whole codeword.
    ended = min(form.data * BITS_PER_CODEWORD, used + TERMINATOR_BITS)
    whole = ended + -ended % BITS_PER_CODEWORD
    bits = (head << content_bits | int.from_bytes(content, "big")) << (whole - used)
    written = list(bits.to_bytes(whole // BITS_PER_CODEWORD, "big"))
    padding = (PAD_CODEWORDS[at % 2] for at in range(form.data - len(written)))
    return [*written, *padding]


def split(codewords: list[int], form: Shape) -> list[list[int]]:
    """Return the data codewords block by block. The later blocks are one longer if need be."""
    short, long_blocks = divmod(len(codewords), form.blocks)
    lengths = [short] * (form.blocks - long_blocks) + [short + 1] * long_blocks
    starts = [sum(lengths[:number]) for number in range(form.blocks)]
    return [codewords[start : start + length] for start, length in zip(starts, lengths)]


def interleaved(blocks: list[list[int]]) -> list[int]:
    """Return the first codeword of every block, then the second of every block, and so on."""
    longest = max(len(block) for block in blocks)
    return [block[at] for at in range(longest) for block in blocks if at < len(block)]


def codewords(content: bytes, form: Shape) -> list[int]:
    """Return every codeword of the symbol in the order it is laid into the matrix."""
    blocks = split(data_codewords(content, form), form)
    divisor = reed_solomon.generator(form.correction)
    corrections = [reed_solomon.remainder(block, divisor) for block in blocks]
    return interleaved(blocks) + interleaved(corrections)

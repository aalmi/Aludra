"""The fixed parts of a QR code and where its data goes: the matrix before masking.

A symbol of version v has 17 + 4v modules a side. Fixed are the three finder patterns with
their light separators, the timing lines between them, the alignment patterns, one dark
module, and the places of the format information (twice) and, from version 7, of the version
information (twice). Every other module carries one bit of the codewords, laid in a zigzag
of two columns from the bottom right corner.

Rows and columns count from the top left. Only versions 1 to 11 are built (see `encoding`):
that is what the alignment rule below covers.
"""

from __future__ import annotations

from dataclasses import dataclass

MIN_VERSION = 1
MAX_VERSION = 11
FINDER_SIZE = 7
FINDER_CENTRE = 3  # of the finder pattern, from its corner
TIMING = 6  # the row and the column of the timing lines
ALIGNMENT_REACH = 2  # an alignment pattern is 5 x 5
FIRST_VERSION_WITH_ALIGNMENT = 2
FIRST_VERSION_WITH_THREE_ALIGNMENTS = 7
FIRST_VERSION_WITH_VERSION_INFORMATION = 7
FORMAT_AT = 8  # the row and the column next to the top left finder that hold the format
FORMAT_GENERATOR = 0x537  # x^10 + x^8 + x^5 + x^4 + x^2 + x + 1
FORMAT_CHECK_BITS = 10
FORMAT_MASK = 0x5412  # keeps the format information from being all light
MASK_BITS = 3  # the format names the level and then, in three bits, the mask
VERSION_BITS = 18
VERSION_GENERATOR = 0x1F25  # x^12 + x^11 + x^10 + x^9 + x^8 + x^5 + x^2 + 1
VERSION_CHECK_BITS = 12
VERSION_BLOCK_WIDTH = 3  # the version information is a block of 6 x 3 modules
VERSION_BLOCK_FROM_EDGE = 11
BITS_PER_CODEWORD = 8

Cell = tuple[int, int]  # row, column


@dataclass
class Grid:
    """A square of modules: `dark` holds 0 or 1, `fixed` says which do not carry data."""

    size: int
    dark: list[list[int]]
    fixed: list[list[bool]]

    def fix(self, row: int, column: int, dark: int) -> None:
        """Set a module that is not data."""
        self.dark[row][column] = dark
        self.fixed[row][column] = True

    def rows(self) -> list[str]:
        """Return the modules row by row as text of 0 and 1."""
        return ["".join(map(str, row)) for row in self.dark]


def size_of(version: int) -> int:
    """Return the number of modules a side."""
    if not MIN_VERSION <= version <= MAX_VERSION:
        raise ValueError("no such version")
    return 17 + 4 * version


def checked_bits(value: int, check_bits: int, generator: int) -> int:
    """Return `value` followed by the check bits of its BCH code."""
    rest = value << check_bits
    for bit in range(rest.bit_length() - 1, check_bits - 1, -1):
        if rest >> bit & 1:
            rest ^= generator << (bit - check_bits)
    return value << check_bits | rest


def format_bits(level_bits: int, mask: int) -> int:
    """Return the 15 bits that name the error correction level and the mask."""
    named = level_bits << MASK_BITS | mask
    return checked_bits(named, FORMAT_CHECK_BITS, FORMAT_GENERATOR) ^ FORMAT_MASK


def version_bits(version: int) -> int:
    """Return the 18 bits that name the version (versions 7 and up carry them)."""
    return checked_bits(version, VERSION_CHECK_BITS, VERSION_GENERATOR)


def alignment_centres(version: int) -> list[int]:
    """Return the rows (and columns) on which alignment patterns are centred."""
    if version < FIRST_VERSION_WITH_ALIGNMENT:
        return []
    last = size_of(version) - 1 - TIMING
    if version < FIRST_VERSION_WITH_THREE_ALIGNMENTS:
        return [TIMING, last]
    return [TIMING, (TIMING + last) // 2, last]


def format_cells(size: int) -> tuple[list[Cell], list[Cell]]:
    """Return where bit 0 to bit 14 of the format information stand, for both copies."""
    down = [(row, FORMAT_AT) for row in (0, 1, 2, 3, 4, 5, 7, 8)]
    leftwards = [(FORMAT_AT, column) for column in (7, 5, 4, 3, 2, 1, 0)]
    along_top_right = [(FORMAT_AT, size - 1 - offset) for offset in range(FORMAT_AT)]
    down_bottom_left = [(row, FORMAT_AT) for row in range(size - FINDER_SIZE, size)]
    return down + leftwards, along_top_right + down_bottom_left


def version_cells(size: int) -> list[tuple[Cell, Cell]]:
    """Return where bit 0 to bit 17 of the version information stand, for both copies."""
    cells = []
    for bit in range(VERSION_BITS):
        near, far = divmod(bit, VERSION_BLOCK_WIDTH)
        far += size - VERSION_BLOCK_FROM_EDGE
        cells.append(((near, far), (far, near)))
    return cells


def _square(grid: Grid, centre: Cell, reach: int, dark_rings: tuple[int, ...]) -> None:
    """Fix concentric square rings around a centre. What lies outside the grid is left out."""
    inside = range(grid.size)
    rows = [row for row in range(centre[0] - reach, centre[0] + reach + 1) if row in inside]
    columns = [at for at in range(centre[1] - reach, centre[1] + reach + 1) if at in inside]
    for row in rows:
        for column in columns:
            ring = max(abs(row - centre[0]), abs(column - centre[1]))
            grid.fix(row, column, int(ring in dark_rings))


def _draw_finders(grid: Grid) -> None:
    far = grid.size - 1 - FINDER_CENTRE
    for centre in ((FINDER_CENTRE, FINDER_CENTRE), (FINDER_CENTRE, far), (far, FINDER_CENTRE)):
        # dark centre of 3 x 3, light ring, dark ring, and the light separator around it
        _square(grid, centre, FINDER_CENTRE + 1, (0, 1, 3))


def _draw_alignments(grid: Grid, version: int) -> None:
    centres = alignment_centres(version)
    if not centres:
        return
    finders = {(TIMING, TIMING), (TIMING, centres[-1]), (centres[-1], TIMING)}
    for centre in ((row, column) for row in centres for column in centres):
        if centre not in finders:
            _square(grid, centre, ALIGNMENT_REACH, (0, 2))


def _draw_timing(grid: Grid) -> None:
    for at in range(FINDER_SIZE + 1, grid.size - FINDER_SIZE - 1):
        grid.fix(TIMING, at, int(at % 2 == 0))
        grid.fix(at, TIMING, int(at % 2 == 0))


def _draw_version(grid: Grid, version: int) -> None:
    if version < FIRST_VERSION_WITH_VERSION_INFORMATION:
        return
    bits = version_bits(version)
    for bit, copies in enumerate(version_cells(grid.size)):
        for row, column in copies:
            grid.fix(row, column, bits >> bit & 1)


def write_format(grid: Grid, level_bits: int, mask: int) -> None:
    """Write the format information for a level and a mask into both of its places."""
    bits = format_bits(level_bits, mask)
    for copy in format_cells(grid.size):
        for bit, (row, column) in enumerate(copy):
            grid.fix(row, column, bits >> bit & 1)


def blank(version: int) -> Grid:
    """Return the grid of a version with everything fixed drawn and the format still empty."""
    size = size_of(version)
    grid = Grid(size, [[0] * size for _ in range(size)], [[False] * size for _ in range(size)])
    _draw_finders(grid)
    _draw_timing(grid)
    _draw_alignments(grid, version)
    _draw_version(grid, version)
    write_format(grid, 0, 0)  # reserves the places, the real bits follow with the mask
    grid.fix(size - FORMAT_AT, FORMAT_AT, 1)  # the one module that is always dark
    return grid


def data_cells(grid: Grid) -> list[Cell]:
    """Return the modules that carry data in the order the bits are laid.

    Two columns at a time from the right edge, upwards first, then downwards, and so on. In
    each row the right module before the left one. The column of the timing line is skipped.
    """
    rights = [column for column in range(grid.size - 1, 0, -2) if column > TIMING]
    rights += list(range(TIMING - 1, 0, -2))
    cells = []
    for turn, right in enumerate(rights):
        rows = range(grid.size - 1, -1, -1) if turn % 2 == 0 else range(grid.size)
        pairs = ((row, column) for row in rows for column in (right, right - 1))
        cells += [(row, column) for row, column in pairs if not grid.fixed[row][column]]
    return cells


def codeword_count(version: int) -> int:
    """Return how many codewords (data and error correction) a version holds."""
    return len(data_cells(blank(version))) // BITS_PER_CODEWORD


def place(grid: Grid, codewords: list[int]) -> None:
    """Lay the bits of the codewords, the highest of each first. Left-over modules stay light."""
    bits = [byte >> shift & 1 for byte in codewords for shift in range(7, -1, -1)]
    for (row, column), bit in zip(data_cells(grid), bits):
        grid.dark[row][column] = bit

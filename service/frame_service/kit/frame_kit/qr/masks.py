"""The eight masks of a QR code and the rating that chooses among them.

A mask turns over the data modules a rule names, so that the symbol has no large even areas
and nothing that looks like a finder pattern. All eight are tried. The one whose symbol
collects the fewest penalty points is taken.
"""

from __future__ import annotations

import re

from . import layout

MASKS = 8
RUN_PENALTY = 3  # for a run of five modules of one colour in a line, and one more per module
RUN = re.compile(r"0{5,}|1{5,}")
SHORTEST_RUN = 5
BLOCK_PENALTY = 3  # for every square of 2 x 2 modules of one colour
FINDER_PENALTY = 40  # for dark-light-dark-light-dark as 1:1:3:1:1 with four light modules beside
FINDER_LIKE = re.compile(r"(?=10111010000|00001011101)")
BALANCE_PENALTY = 10  # for every full 5 % the share of dark modules is away from one half
BALANCE_STEPS = 20  # 5 % is a twentieth


def turns_over(mask: int, row: int, column: int) -> bool:
    """Tell whether mask 0 to 7 turns the data module in (row, column) over."""
    product = row * column
    rules = (
        (row + column) % 2,
        row % 2,
        column % 3,
        (row + column) % 3,
        (row // 2 + column // 3) % 2,
        product % 2 + product % 3,
        (product % 2 + product % 3) % 2,
        ((row + column) % 2 + product % 3) % 2,
    )
    return rules[mask] == 0


def masked(grid: layout.Grid, mask: int) -> layout.Grid:
    """Return a copy of the grid with the data modules turned over that the mask names."""
    dark = [
        [
            value ^ int(not grid.fixed[row][column] and turns_over(mask, row, column))
            for column, value in enumerate(line)
        ]
        for row, line in enumerate(grid.dark)
    ]
    return layout.Grid(grid.size, dark, [list(line) for line in grid.fixed])


def _lines(rows: list[str]) -> list[str]:
    """Return the rows and the columns of a matrix as text."""
    return rows + ["".join(column) for column in zip(*rows)]


def run_penalty(rows: list[str]) -> int:
    """Rate runs of five and more modules of one colour in rows and columns."""
    runs = (run.group() for line in _lines(rows) for run in RUN.finditer(line))
    return sum(RUN_PENALTY + len(run) - SHORTEST_RUN for run in runs)


def block_penalty(rows: list[str]) -> int:
    """Rate squares of 2 x 2 modules of one colour. Overlapping ones each count."""
    blocks = 0
    for upper, lower in zip(rows, rows[1:]):
        squares = zip(upper, upper[1:], lower, lower[1:])
        blocks += sum(1 for square in squares if len(set(square)) == 1)
    return BLOCK_PENALTY * blocks


def finder_penalty(rows: list[str]) -> int:
    """Rate what a reader could take for a finder pattern, in rows and columns."""
    return FINDER_PENALTY * sum(len(FINDER_LIKE.findall(line)) for line in _lines(rows))


def balance_penalty(rows: list[str]) -> int:
    """Rate how far the share of dark modules is from one half."""
    modules = sum(len(row) for row in rows)
    dark = sum(row.count("1") for row in rows)
    return BALANCE_PENALTY * (abs(2 * dark - modules) * BALANCE_STEPS // (2 * modules))


def penalty(rows: list[str]) -> int:
    """Return the penalty points of a finished symbol. Fewer is better."""
    return run_penalty(rows) + block_penalty(rows) + finder_penalty(rows) + balance_penalty(rows)


def best(grid: layout.Grid, level_bits: int) -> tuple[int, layout.Grid]:
    """Return the mask with the fewest penalty points (the first of equals) and its symbol."""
    candidates = []
    for mask in range(MASKS):
        candidate = masked(grid, mask)
        layout.write_format(candidate, level_bits, mask)
        candidates.append((penalty(candidate.rows()), mask, candidate))
    _, mask, chosen = min(candidates, key=lambda candidate: candidate[:2])
    return mask, chosen

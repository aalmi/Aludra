"""The eight masks and the four rules that rate a symbol, on matrices small enough to count."""

from __future__ import annotations

import unittest

from frame_kit.qr import layout, masks

# Which modules of a square of 6 x 6 each mask turns over ("1"), counted by hand from its rule.
TURNED = (
    ["101010", "010101", "101010", "010101", "101010", "010101"],
    ["111111", "000000", "111111", "000000", "111111", "000000"],
    ["100100", "100100", "100100", "100100", "100100", "100100"],
    ["100100", "001001", "010010", "100100", "001001", "010010"],
    ["111000", "111000", "000111", "000111", "111000", "111000"],
    ["111111", "100000", "100100", "101010", "100100", "100000"],
    ["111111", "111000", "110110", "101010", "101101", "100011"],
    ["101010", "000111", "100011", "010101", "111000", "011100"],
)
BOARD = ["10" * 6, "01" * 6] * 6  # 12 x 12 without runs, squares or anything like a finder


def with_row(row: str, at: int = 0) -> list[str]:
    """Return the board with one row replaced."""
    return [*BOARD[:at], row, *BOARD[at + 1 :]]


class Rules(unittest.TestCase):
    """Which modules a mask turns over."""

    def test_every_mask_against_its_pattern(self) -> None:
        for mask, pattern in enumerate(TURNED):
            turned = [
                "".join(str(int(masks.turns_over(mask, row, column))) for column in range(6))
                for row in range(6)
            ]
            self.assertEqual(turned, pattern, mask)

    def test_only_data_modules_are_turned_over_and_twice_is_never(self) -> None:
        grid = layout.blank(2)
        layout.place(grid, list(range(44)))
        for mask in range(masks.MASKS):
            once = masks.masked(grid, mask)
            fixed = [
                (row, column)
                for row in range(25)
                for column in range(25)
                if grid.fixed[row][column]
            ]
            self.assertTrue(
                all(once.dark[row][column] == grid.dark[row][column] for row, column in fixed)
            )
            self.assertNotEqual(once.dark, grid.dark)
            self.assertEqual(masks.masked(once, mask).dark, grid.dark)
        self.assertEqual(grid.dark[24][24], 0, "the grid itself stays as it was")


class Penalties(unittest.TestCase):
    """The four rules, each on its own."""

    def test_a_board_without_faults_costs_nothing(self) -> None:
        self.assertEqual(masks.penalty(BOARD), 0)

    def test_runs_of_five_and_more_in_a_line(self) -> None:
        self.assertEqual(masks.run_penalty(with_row("111110101010")), 3)
        self.assertEqual(masks.run_penalty(with_row("111111101010")), 5)
        self.assertEqual(masks.run_penalty(with_row("000000000000")), 10)
        self.assertEqual(masks.run_penalty(with_row("111101010101")), 0, "four are no run")
        self.assertEqual(masks.run_penalty(with_row("111110000010")), 6, "two runs")
        turned = ["".join(column) for column in zip(*with_row("111110101010"))]
        self.assertEqual(masks.run_penalty(turned), 3, "columns count like rows")

    def test_squares_of_one_colour(self) -> None:
        self.assertEqual(masks.block_penalty(["11", "11"]), 3)
        self.assertEqual(masks.block_penalty(["111", "111"]), 6, "overlapping squares each count")
        self.assertEqual(masks.block_penalty(["000", "000", "000"]), 12)
        self.assertEqual(masks.block_penalty(["10", "11"]), 0)
        self.assertEqual(masks.block_penalty(BOARD), 0)

    def test_what_looks_like_a_finder_pattern(self) -> None:
        self.assertEqual(masks.finder_penalty(["10111010000"]), 40)
        self.assertEqual(masks.finder_penalty(["00001011101"]), 40)
        self.assertEqual(masks.finder_penalty(["000010111010000"]), 80, "light on both sides")
        self.assertEqual(masks.finder_penalty(["1011101000"]), 0, "three light modules are too few")
        self.assertEqual(masks.finder_penalty(["10111011000"]), 0)
        upright = [[character] for character in "10111010000"]
        self.assertEqual(masks.finder_penalty(["".join(row) for row in upright]), 40)

    def test_share_of_dark_modules(self) -> None:
        def square(dark: int) -> list[str]:
            return [("1" * dark).ljust(100, "0")[at : at + 10] for at in range(0, 100, 10)]

        expected = {50: 0, 54: 0, 55: 10, 45: 10, 46: 0, 60: 20, 39: 20, 0: 100, 100: 100}
        for dark, points in expected.items():
            self.assertEqual(masks.balance_penalty(square(dark)), points, dark)

    def test_the_sum(self) -> None:
        rows = with_row("111110101010")
        parts = (
            masks.run_penalty,
            masks.block_penalty,
            masks.finder_penalty,
            masks.balance_penalty,
        )
        self.assertEqual(masks.penalty(rows), sum(part(rows) for part in parts))
        self.assertGreater(masks.penalty(rows), 0)


class Choice(unittest.TestCase):
    """The mask with the fewest points wins."""

    def test_the_best_mask_has_the_fewest_points_and_its_format_written(self) -> None:
        grid = layout.blank(3)
        layout.place(grid, [(7 * at) % 256 for at in range(70)])
        points = []
        for mask in range(masks.MASKS):
            candidate = masks.masked(grid, mask)
            layout.write_format(candidate, 0b00, mask)
            points.append(masks.penalty(candidate.rows()))
        mask, chosen = masks.best(grid, 0b00)
        self.assertEqual(mask, points.index(min(points)), "the first of equals")
        self.assertEqual(masks.penalty(chosen.rows()), min(points))
        self.assertGreater(len(set(points)), 1)
        first, _ = layout.format_cells(chosen.size)
        read = sum(chosen.dark[row][column] << bit for bit, (row, column) in enumerate(first))
        self.assertEqual(read, layout.format_bits(0b00, mask))

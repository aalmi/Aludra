"""The fixed parts of a symbol: sizes, patterns, format and version information, the zigzag.

Published values (plugins/guests/README.md, "How it was checked"): the number of codewords
per version, the format information for the four levels with mask 0, and the version
information of 7 to 11.
"""

from __future__ import annotations

import unittest

from frame_kit.qr import layout

CODEWORDS = [26, 44, 70, 100, 134, 172, 196, 242, 292, 346, 404]  # versions 1 to 11
REMAINDER_BITS = [0, 7, 7, 7, 7, 7, 0, 0, 0, 0, 0]
FINDER = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
ALIGNMENT = ["11111", "10001", "10101", "10001", "11111"]
VERSIONS = range(layout.MIN_VERSION, layout.MAX_VERSION + 1)


def cut(rows: list[str], top: int, left: int, size: int) -> list[str]:
    """Return a square of the modules."""
    return [row[left : left + size] for row in rows[top : top + size]]


class Sizes(unittest.TestCase):
    """How large a version is and how much it holds."""

    def test_modules_a_side(self) -> None:
        self.assertEqual([layout.size_of(version) for version in (1, 2, 7, 11)], [21, 25, 45, 61])
        for outside in (0, 12, -3):
            with self.assertRaises(ValueError):
                layout.size_of(outside)

    def test_codewords_and_left_over_modules_match_the_standard(self) -> None:
        self.assertEqual([layout.codeword_count(version) for version in VERSIONS], CODEWORDS)
        left = [len(layout.data_cells(layout.blank(version))) % 8 for version in VERSIONS]
        self.assertEqual(left, REMAINDER_BITS)


class Patterns(unittest.TestCase):
    """Finder patterns, separators, timing lines, alignment patterns, the dark module."""

    def test_three_finder_patterns_with_light_separators(self) -> None:
        for version in VERSIONS:
            rows = layout.blank(version).rows()
            far = len(rows) - 7
            for top, left in ((0, 0), (0, far), (far, 0)):
                self.assertEqual(cut(rows, top, left, 7), FINDER, (version, top, left))
            self.assertEqual({row[7] for row in rows[:8]}, {"0"})
            self.assertEqual(rows[7][:8], "0" * 8)
            self.assertEqual({row[far - 1] for row in rows[:8]}, {"0"})
            self.assertEqual(rows[7][far - 1 :], "0" * 8)
            self.assertEqual({row[7] for row in rows[far - 1 :]}, {"0"})
            self.assertEqual(rows[far - 1][:8], "0" * 8)
            self.assertNotEqual(cut(rows, far, far, 7), FINDER, "no fourth one")

    def test_timing_lines_alternate_between_the_finder_patterns(self) -> None:
        for version in VERSIONS:
            rows = layout.blank(version).rows()
            expected = "".join("10"[at % 2] for at in range(8, len(rows) - 8))
            self.assertEqual(rows[6][8:-8], expected, version)
            self.assertEqual("".join(row[6] for row in rows[8:-8]), expected, version)

    def test_alignment_patterns(self) -> None:
        centres = {1: [], 2: [6, 18], 6: [6, 34], 7: [6, 22, 38], 10: [6, 28, 50]}
        centres[11] = [6, 30, 54]
        for version, expected in centres.items():
            self.assertEqual(layout.alignment_centres(version), expected)
        rows = layout.blank(7).rows()
        for centre in ((6, 22), (22, 6), (22, 22), (22, 38), (38, 22), (38, 38)):
            self.assertEqual(cut(rows, centre[0] - 2, centre[1] - 2, 5), ALIGNMENT, centre)
        self.assertEqual(cut(layout.blank(2).rows(), 16, 16, 5), ALIGNMENT)
        self.assertNotEqual(cut(rows, 36, 4, 5), ALIGNMENT, "not on a finder pattern")

    def test_one_module_is_always_dark(self) -> None:
        for version in VERSIONS:
            grid = layout.blank(version)
            self.assertEqual(grid.dark[grid.size - 8][8], 1)
            self.assertTrue(grid.fixed[grid.size - 8][8])


class Information(unittest.TestCase):
    """The bits that tell a reader level, mask and version."""

    def test_published_format_information(self) -> None:
        known = {(0b01, 0): "111011111000100", (0b00, 0): "101010000010010"}
        known.update({(0b11, 0): "011010101011111", (0b10, 0): "001011010001001"})
        known.update({(0b00, 5): "100000011001110", (0b11, 7): "010101111101101"})
        for (level_bits, mask), bits in known.items():
            self.assertEqual(format(layout.format_bits(level_bits, mask), "015b"), bits)

    def test_published_version_information(self) -> None:
        known = {7: 0x07C94, 8: 0x085BC, 9: 0x09A99, 10: 0x0A4D3, 11: 0x0BBF6}
        for version, bits in known.items():
            self.assertEqual(layout.version_bits(version), bits, version)

    def test_format_stands_twice_around_the_finder_patterns(self) -> None:
        first, second = layout.format_cells(21)
        self.assertEqual((len(first), len(second)), (15, 15))
        self.assertEqual(
            first[:8], [(0, 8), (1, 8), (2, 8), (3, 8), (4, 8), (5, 8), (7, 8), (8, 8)]
        )
        self.assertEqual(first[8:], [(8, 7), (8, 5), (8, 4), (8, 3), (8, 2), (8, 1), (8, 0)])
        self.assertEqual(second[:8], [(8, 20 - offset) for offset in range(8)])
        self.assertEqual(second[8:], [(row, 8) for row in range(14, 21)])
        grid = layout.blank(1)
        layout.write_format(grid, 0b11, 6)
        for copy in (first, second):
            read = sum(grid.dark[row][column] << bit for bit, (row, column) in enumerate(copy))
            self.assertEqual(read, layout.format_bits(0b11, 6))

    def test_version_stands_twice_from_version_7_on(self) -> None:
        grid = layout.blank(7)
        # the lowest bits lie next to the finder patterns, three to a line
        top_right = [
            "".join(str(grid.dark[row][column]) for column in (34, 35, 36)) for row in range(6)
        ]
        self.assertEqual(top_right, ["001", "010", "010", "011", "111", "000"])
        for near, far in ((0, 34), (5, 36), (3, 35)):
            self.assertEqual(grid.dark[near][far], grid.dark[far][near])
            self.assertTrue(grid.fixed[near][far] and grid.fixed[far][near])
        self.assertFalse(layout.blank(6).fixed[0][30], "smaller versions carry data there")


class Zigzag(unittest.TestCase):
    """Where the bits of the codewords go."""

    def test_order_from_the_bottom_right_corner(self) -> None:
        cells = layout.data_cells(layout.blank(1))
        self.assertEqual(cells[:4], [(20, 20), (20, 19), (19, 20), (19, 19)])
        self.assertEqual(cells[22:26], [(9, 20), (9, 19), (9, 18), (9, 17)], "then downwards")
        self.assertEqual(cells[-1], (12, 0))
        self.assertEqual(len(set(cells)), len(cells))
        self.assertNotIn(6, {column for _, column in cells}, "never on the timing column")

    def test_data_and_fixed_modules_together_are_the_whole_symbol(self) -> None:
        for version in VERSIONS:
            grid = layout.blank(version)
            fixed = sum(row.count(True) for row in grid.fixed)
            self.assertEqual(fixed + len(layout.data_cells(grid)), grid.size**2, version)

    def test_bits_are_laid_highest_first_and_the_rest_stays_light(self) -> None:
        grid = layout.blank(2)
        layout.place(grid, [0b10110001, 0xFF])
        cells = layout.data_cells(grid)
        laid = "".join(str(grid.dark[row][column]) for row, column in cells[:16])
        self.assertEqual(laid, "1011000111111111")
        self.assertEqual({grid.dark[row][column] for row, column in cells[16:]}, {0})

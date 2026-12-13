"""From bytes to codewords: capacities, the bit stream, padding, blocks and their weaving.

Published values (plugins/guests/README.md, "How it was checked"): how many bytes each
version holds in byte mode at the levels M and Q.
"""

from __future__ import annotations

import unittest

from frame_kit.qr import encoding, reed_solomon

CAPACITY_M = [14, 26, 42, 62, 84, 106, 122, 152, 180, 213, 251]  # bytes, versions 1 to 11
CAPACITY_Q = [11, 20, 32, 46]  # versions 1 to 4


class Capacity(unittest.TestCase):
    """How much fits, and which version and level are chosen."""

    def test_bytes_per_version_match_the_standard(self) -> None:
        medium = [encoding.shape(version, "M").capacity for version in range(1, 12)]
        strong = [encoding.shape(version, "Q").capacity for version in range(1, 5)]
        self.assertEqual((medium, strong), (CAPACITY_M, CAPACITY_Q))

    def test_data_codewords_of_some_shapes(self) -> None:
        shapes = {(1, "M"): (16, 1), (4, "M"): (64, 2), (9, "M"): (182, 5), (11, "M"): (254, 5)}
        shapes.update({(1, "Q"): (13, 1), (3, "Q"): (34, 2), (4, "Q"): (48, 2)})
        for (version, level), expected in shapes.items():
            form = encoding.shape(version, level)
            self.assertEqual((form.data, form.blocks), expected, (version, level))

    def test_the_smallest_version_and_there_the_strongest_level(self) -> None:
        chosen = {1: (1, "Q"), 11: (1, "Q"), 12: (1, "M"), 14: (1, "M"), 15: (2, "Q")}
        chosen.update({46: (4, "Q"), 47: (4, "M"), 62: (4, "M"), 63: (5, "M"), 251: (11, "M")})
        chosen[0] = (1, "Q")
        for length, expected in chosen.items():
            form = encoding.fitting(length)
            self.assertEqual((form.version, form.level), expected, length)

    def test_what_is_too_long_or_not_built_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            encoding.fitting(252)
        for version, level in ((5, "Q"), (12, "M"), (0, "M")):
            with self.assertRaises(ValueError):
                encoding.shape(version, level)
        with self.assertRaises(ValueError):
            encoding.data_codewords(b"x" * 15, encoding.shape(1, "M"))


class BitStream(unittest.TestCase):
    """Mode, length, bytes, terminator, padding."""

    def test_one_byte(self) -> None:
        # 0100 mode, 00000001 length, 01100001 "a", 0000 terminator: 40 16 10, then padding
        expected = [0x40, 0x16, 0x10, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11]
        self.assertEqual(encoding.data_codewords(b"a", encoding.shape(1, "Q")), expected)

    def test_nothing_is_only_padding(self) -> None:
        codewords = encoding.data_codewords(b"", encoding.shape(1, "Q"))
        self.assertEqual(codewords[:4], [0x40, 0x00, 0xEC, 0x11])
        self.assertEqual(len(codewords), 13)

    def test_a_full_symbol_has_its_terminator_and_no_padding(self) -> None:
        full = encoding.data_codewords(b"\xff" * 14, encoding.shape(1, "M"))
        self.assertEqual(full, [0x40, 0xEF, *[0xFF] * 13, 0xF0])
        nearly = encoding.data_codewords(b"\xff" * 13, encoding.shape(1, "M"))
        self.assertEqual(nearly[-2:], [0xF0, 0xEC])

    def test_from_version_10_the_length_takes_16_bits(self) -> None:
        self.assertEqual(encoding.shape(9, "M").count_bits, 8)
        self.assertEqual(encoding.shape(10, "M").count_bits, 16)
        codewords = encoding.data_codewords(b"\x81" * 200, encoding.shape(10, "M"))
        self.assertEqual(codewords[:4], [0x40, 0x0C, 0x88, 0x18])
        self.assertEqual(len(codewords), 216)


class Blocks(unittest.TestCase):
    """Splitting into blocks, error correction per block, weaving."""

    def test_later_blocks_are_one_codeword_longer(self) -> None:
        form = encoding.shape(9, "M")
        blocks = encoding.split(list(range(182)), form)
        self.assertEqual([len(block) for block in blocks], [36, 36, 36, 37, 37])
        self.assertEqual([byte for block in blocks for byte in block], list(range(182)))
        even = encoding.split(list(range(64)), encoding.shape(4, "M"))
        self.assertEqual([len(block) for block in even], [32, 32])

    def test_weaving_takes_one_of_each_block_in_turn(self) -> None:
        self.assertEqual(encoding.interleaved([[1, 2, 3], [4, 5, 6]]), [1, 4, 2, 5, 3, 6])
        self.assertEqual(encoding.interleaved([[1, 2], [3, 4], [5, 6, 7]]), [1, 3, 5, 2, 4, 6, 7])
        self.assertEqual(encoding.interleaved([[9, 8]]), [9, 8])

    def test_all_codewords_of_a_symbol(self) -> None:
        form = encoding.shape(4, "M")
        content = bytes(range(60))
        data = encoding.data_codewords(content, form)
        first, second = data[:32], data[32:]
        divisor = reed_solomon.generator(18)
        woven = encoding.codewords(content, form)
        self.assertEqual(len(woven), 100)
        self.assertEqual(woven[:4], [first[0], second[0], first[1], second[1]])
        self.assertEqual(
            woven[64:66], [reed_solomon.remainder(block, divisor)[0] for block in (first, second)]
        )
        self.assertEqual(woven[-1], reed_solomon.remainder(second, divisor)[-1])

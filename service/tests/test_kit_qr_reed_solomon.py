"""Reed-Solomon over GF(256): the field, the generator polynomials, published codewords.

The published values are examples that descriptions of the QR code print (plugins/guests/README.md,
"How it was checked"): the generator polynomials for 7 and 10 codewords as exponents of 2, the error
correction of the symbol 1-M that says "HELLO WORLD", and of the one that says "01234567".
"""

from __future__ import annotations

import random
import unittest

from frame_kit.qr import reed_solomon

from service.tests import qr_reading as reading

# Data codewords of "HELLO WORLD" in alphanumeric mode, version 1 at level M, and its ten
# error correction codewords.
HELLO_WORLD = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
HELLO_WORLD_CORRECTION = [196, 35, 39, 119, 235, 215, 231, 226, 93, 23]
# The same for "01234567" in numeric mode, version 1 at level M.
DIGITS = [0x10, 0x20, 0x0C, 0x56, 0x61, 0x80, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11]
DIGITS += [0xEC, 0x11]
DIGITS_CORRECTION = [0xA5, 0x24, 0xD4, 0xC1, 0xED, 0x36, 0xC7, 0x87, 0x2C, 0x55]


def exponents(polynomial: list[int]) -> list[int]:
    """Return the coefficients as powers of 2, the way the polynomials are published."""
    return [reed_solomon.EXPONENT_OF[coefficient] for coefficient in polynomial]


class Field(unittest.TestCase):
    """The powers of 2 modulo x^8 + x^4 + x^3 + x^2 + 1."""

    def test_powers_of_two_reach_every_value_but_zero_once(self) -> None:
        self.assertEqual(reed_solomon.POWER[:9], [1, 2, 4, 8, 16, 32, 64, 128, 0x1D])
        self.assertEqual(sorted(reed_solomon.POWER[:255]), list(range(1, 256)))
        self.assertEqual(reed_solomon.POWER[255], 1, "then they repeat")

    def test_multiplication(self) -> None:
        self.assertEqual(reed_solomon.multiply(0, 77), 0)
        self.assertEqual(reed_solomon.multiply(77, 0), 0)
        self.assertEqual(reed_solomon.multiply(1, 77), 77)
        self.assertEqual(reed_solomon.multiply(2, 0x80), 0x1D, "the overflow is reduced")
        for left, right in ((3, 7), (0xFF, 0xFF), (0x1D, 0xC0), (0x53, 0xCA)):
            product = reed_solomon.multiply(left, right)
            self.assertEqual(product, reed_solomon.multiply(right, left))
            self.assertEqual(product, self.slowly(left, right))

    def slowly(self, left: int, right: int) -> int:
        """Multiply bit by bit, the way one would on paper."""
        product = 0
        for bit in range(8):
            if right >> bit & 1:
                product ^= left << bit
        for bit in range(15, 7, -1):
            if product >> bit & 1:
                product ^= reed_solomon.FIELD_POLYNOMIAL << (bit - 8)
        return product


class Generator(unittest.TestCase):
    """The polynomial the data is divided by."""

    def test_published_polynomials(self) -> None:
        self.assertEqual(exponents(reed_solomon.generator(7)), [87, 229, 146, 149, 238, 102, 21])
        ten = [251, 67, 46, 61, 118, 70, 64, 94, 32, 45]
        self.assertEqual(exponents(reed_solomon.generator(10)), ten)
        self.assertEqual(reed_solomon.generator(1), [1], "x - 2^0")

    def test_its_roots_are_the_first_powers_of_two(self) -> None:
        for degree in (10, 16, 18, 22, 26, 30):
            polynomial = [1, *reed_solomon.generator(degree)]
            self.assertEqual(reading.syndromes(polynomial, degree), [0] * degree, degree)
            self.assertNotEqual(reading.syndromes(polynomial, degree + 1)[-1], 0, degree)

    def test_a_degree_outside_the_field_is_refused(self) -> None:
        for degree in (0, -1, 255):
            with self.assertRaises(ValueError):
                reed_solomon.generator(degree)


class Remainder(unittest.TestCase):
    """The error correction codewords of a block."""

    def test_published_examples(self) -> None:
        ten = reed_solomon.generator(10)
        self.assertEqual(reed_solomon.remainder(HELLO_WORLD, ten), HELLO_WORLD_CORRECTION)
        self.assertEqual(reed_solomon.remainder(DIGITS, ten), DIGITS_CORRECTION)

    def test_a_block_with_its_correction_has_no_syndromes_and_a_damaged_one_has(self) -> None:
        generator = random.Random(18004)  # noqa: S311 - repeatable test bytes, no secret
        for degree, length in ((10, 16), (18, 32), (26, 43), (30, 51), (22, 37)):
            data = [generator.randrange(256) for _ in range(length)]
            block = data + reed_solomon.remainder(data, reed_solomon.generator(degree))
            self.assertEqual(len(block), length + degree)
            self.assertEqual(reading.syndromes(block, degree), [0] * degree)
            block[generator.randrange(len(block))] ^= 1 + generator.randrange(255)
            self.assertTrue(any(reading.syndromes(block, degree)))

    def test_nothing_gives_zeros(self) -> None:
        divisor = reed_solomon.generator(7)
        self.assertEqual(reed_solomon.remainder([], divisor), [0] * 7)
        self.assertEqual(reed_solomon.remainder([0, 0, 0], divisor), [0] * 7)

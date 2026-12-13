"""Reed-Solomon error correction as a QR code uses it: bytes as elements of GF(256).

The field is the one of the QR standard: polynomials over GF(2) modulo x^8 + x^4 + x^3 + x^2 + 1,
with 2 as the element whose powers reach every value but 0. The error correction codewords of
a block are the remainder of its data, read as a polynomial, divided by the generator
polynomial (x - 2^0)(x - 2^1)...(x - 2^(n-1)).
"""

from __future__ import annotations

FIELD_SIZE = 256
FIELD_POLYNOMIAL = 0x11D  # x^8 + x^4 + x^3 + x^2 + 1
HIGH_BIT = 0x100
NONZERO = FIELD_SIZE - 1  # the powers of 2 repeat after this many steps


def _powers() -> tuple[list[int], list[int]]:
    """Return 2^i for every i (twice over, so that sums of two exponents need no modulo) and i."""
    exponent_of = [0] * FIELD_SIZE
    power = [1] * (2 * NONZERO)
    value = 1
    for exponent in range(NONZERO):
        power[exponent] = power[exponent + NONZERO] = value
        exponent_of[value] = exponent
        value <<= 1
        if value & HIGH_BIT:
            value ^= FIELD_POLYNOMIAL
    return power, exponent_of


POWER, EXPONENT_OF = _powers()


def multiply(left: int, right: int) -> int:
    """Return the product of two elements of the field."""
    if left == 0 or right == 0:
        return 0
    return POWER[EXPONENT_OF[left] + EXPONENT_OF[right]]


def generator(degree: int) -> list[int]:
    """Return the generator polynomial for `degree` error correction codewords.

    The coefficients run from the highest power to the constant. The leading 1 is left out.
    """
    if not 1 <= degree < NONZERO:
        raise ValueError("no such number of error correction codewords")
    coefficients = [1]
    for step in range(degree):
        # times (x - 2^step), minus is plus in this field, and plus is exclusive or
        shifted = [*coefficients, 0]
        scaled = [0, *(multiply(value, POWER[step]) for value in coefficients)]
        coefficients = [high ^ low for high, low in zip(shifted, scaled)]
    return coefficients[1:]


def remainder(data: list[int], divisor: list[int]) -> list[int]:
    """Return the error correction codewords of `data` for a divisor made by `generator`."""
    rest = [0] * len(divisor)
    for byte in data:
        factor = byte ^ rest[0]
        rest = [*rest[1:], 0]
        rest = [value ^ multiply(coefficient, factor) for value, coefficient in zip(rest, divisor)]
    return rest

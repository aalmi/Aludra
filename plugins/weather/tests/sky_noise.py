"""Makes the noise of the moving sky (assets/sky-noise.png) and says whether the file is it.

The clouds and the fog of the moving sky are read from a small picture of soft noise that tiles
without a seam: reading a picture costs the device far less than working the noise out for
every pixel of every frame. This is how the picture is made. `test_sky_noise.py` checks that
the file in the plugin is exactly this, so that nobody has to trust an unexplained binary.

    python3 -m plugins.weather.tests.sky_noise     (from the project directory) writes the file
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ASSET = Path(__file__).parent.parent / "assets" / "sky-noise.png"
SIZE = 256
# Lattice cells across the picture in the coarsest of the octaves. Each further octave has twice
# as many cells and half the weight.
CELLS = 4
OCTAVES = 5
# The sum of the octaves gathers around one half: spread it so that clouds have clear gaps.
CONTRAST = 1.9
SEED = 0x5EED


def lattice(period: int, seed: int) -> list[list[float]]:
    """Return a random value from 0 to 1 for each point of a lattice that repeats after `period`."""
    return [
        [_hash(column, row, period, seed) / 0xFFFFFFFF for column in range(period)]
        for row in range(period)
    ]


def _hash(x: int, y: int, period: int, seed: int) -> int:
    """Return a well mixed 32-bit number for a lattice point (the same on every machine)."""
    value = (x * 0x27D4EB2D + y * 0x165667B1 + period * 0x9E3779B1 + seed) & 0xFFFFFFFF
    for shift, factor in ((15, 0x2C1B3C6D), (12, 0x297A2D39), (15, 0x85EBCA6B)):
        value ^= value >> shift
        value = (value * factor) & 0xFFFFFFFF
    return value ^ (value >> 16)


def _octave(period: int, seed: int) -> list[list[float]]:
    """Return one octave of value noise over the picture, smoothly interpolated."""
    table = lattice(period, seed)
    cell = SIZE / period
    steps = []
    for pixel in range(SIZE):
        at = (pixel + 0.5) / cell
        whole = int(at) % period
        share = at - int(at)
        steps.append((whole, (whole + 1) % period, share * share * (3 - 2 * share)))
    rows = []
    for top, bottom, down in steps:
        upper, lower = table[top], table[bottom]
        rows.append(
            [
                (upper[a] + (upper[b] - upper[a]) * across) * (1 - down)
                + (lower[a] + (lower[b] - lower[a]) * across) * down
                for a, b, across in steps
            ]
        )
    return rows


def noise() -> list[list[int]]:
    """Return the picture as rows of grey values from 0 to 255."""
    total = [[0.0] * SIZE for _ in range(SIZE)]
    weight, weights = 0.5, 0.0
    for octave in range(OCTAVES):
        layer = _octave(CELLS << octave, SEED + octave)
        for row, values in zip(total, layer):
            for column, value in enumerate(values):
                row[column] += weight * value
        weights += weight
        weight /= 2
    return [[_grey(value / weights) for value in row] for row in total]


def _grey(value: float) -> int:
    spread = (value - 0.5) * CONTRAST + 0.5
    return round(min(1.0, max(0.0, spread)) * 255)


def png(rows: list[list[int]]) -> bytes:
    """Return the rows as a PNG file in grey, 8 bits per pixel."""
    raw = b"".join(b"\x00" + bytes(row) for row in rows)

    def chunk(kind: bytes, body: bytes) -> bytes:
        check = struct.pack(">I", zlib.crc32(kind + body))
        return struct.pack(">I", len(body)) + kind + body + check

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def pixels(data: bytes) -> list[list[int]]:
    """Return the rows of a PNG file as `png` writes it (grey, 8 bits, one IDAT, no filter).

    The pixels are compared, not the bytes: another zlib may pack the same rows differently.
    """
    width, height = struct.unpack(">II", data[16:24])
    length = struct.unpack(">I", data[33:37])[0]
    raw = zlib.decompress(data[41 : 41 + length])
    stride = width + 1
    return [list(raw[row * stride + 1 : (row + 1) * stride]) for row in range(height)]


if __name__ == "__main__":
    ASSET.parent.mkdir(exist_ok=True)
    ASSET.write_bytes(png(noise()))
    print(f"wrote {ASSET}")

"""The noise picture of the moving sky is exactly what tests/sky_noise.py makes, and it tiles."""

from __future__ import annotations

import unittest

from plugins.weather.tests import sky_noise


class SkyNoise(unittest.TestCase):
    """assets/sky-noise.png comes from the generator, not from somewhere unknown."""

    rows: list[list[int]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.rows = sky_noise.noise()

    def test_file_is_what_the_generator_makes(self) -> None:
        self.assertEqual(
            sky_noise.pixels(sky_noise.ASSET.read_bytes()),
            self.rows,
            "run `python3 -m plugins.weather.tests.sky_noise` and commit the picture",
        )
        self.assertEqual(sky_noise.pixels(sky_noise.png(self.rows)), self.rows)

    def test_edges_meet_without_a_seam(self) -> None:
        # Opposite edges are neighbours on the lattice: they differ no more than any two
        # neighbouring pixels inside.
        steps = range(sky_noise.SIZE - 1)
        inside = max(abs(row[i] - row[i + 1]) for row in self.rows for i in steps)
        across = max(abs(row[0] - row[-1]) for row in self.rows)
        down = max(abs(a - b) for a, b in zip(self.rows[0], self.rows[-1]))
        self.assertLessEqual(max(across, down), inside)

    def test_values_spread_over_the_whole_range(self) -> None:
        values = [value for row in self.rows for value in row]
        self.assertEqual(len(values), sky_noise.SIZE * sky_noise.SIZE)
        self.assertLess(min(values), 30)
        self.assertGreater(max(values), 225)


if __name__ == "__main__":
    unittest.main()

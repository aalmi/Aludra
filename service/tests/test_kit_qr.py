"""Whole symbols: reference matrices, and every symbol read back by the reader of the tests.

`data/qr_reference_codes.json` holds symbols whose every module was found equal to the output
of an independent implementation while the encoder was written (plugins/guests/README.md,
"How it was checked"). The encoder has to keep producing exactly them. The first symbol holds
the name of the project. It was made anew by the encoder itself when the name became Aludra
and has been read back by the reader of the tests only.
"""

from __future__ import annotations

import json
import random
import unittest
from pathlib import Path

from frame_kit import qr
from frame_kit.qr import layout, masks

from service.tests import qr_reading as reading

REFERENCES = json.loads(
    Path(__file__).with_name("data").joinpath("qr_reference_codes.json").read_text(encoding="utf-8")
)


class Reference(unittest.TestCase):
    """The symbols that were compared module by module with another implementation."""

    def test_reference_symbols_are_reproduced_exactly(self) -> None:
        self.assertEqual([entry["version"] for entry in REFERENCES], [1, 4, 4, 7, 11])
        for entry in REFERENCES:
            code = qr.encode(entry["text"].encode("utf-8"))
            described = (code.version, code.level, code.mask)
            self.assertEqual(described, (entry["version"], entry["level"], entry["mask"]))
            self.assertEqual(code.rows, entry["rows"], entry["text"])

    def test_reference_symbols_read_back(self) -> None:
        for entry in REFERENCES:
            read = reading.read(entry["rows"])
            self.assertTrue(read.sound, entry["text"])
            self.assertEqual(read.content.decode("utf-8"), entry["text"])
            self.assertEqual((read.level, read.mask), (entry["level"], entry["mask"]))


class Symbols(unittest.TestCase):
    """What holds for every symbol the encoder makes."""

    def test_every_length_reads_back_with_sound_blocks(self) -> None:
        generator = random.Random(18004)  # noqa: S311 - repeatable test bytes, no secret
        seen = set()
        for length in range(252):
            content = bytes(generator.randrange(256) for _ in range(length))
            code = qr.encode(content)
            read = reading.read(code.rows)
            self.assertTrue(read.sound, length)
            self.assertEqual(read.content, content, length)
            self.assertEqual(
                (read.version, read.level, read.mask), (code.version, code.level, code.mask)
            )
            self.assertEqual(len(code.rows), layout.size_of(code.version))
            self.assertEqual({len(row) for row in code.rows}, {len(code.rows)})
            seen.add((code.version, code.level))
        medium = {(version, "M") for version in range(1, 12)}
        self.assertEqual(seen, medium | {(version, "Q") for version in range(1, 5)})

    def test_every_mask_reads_back_and_the_chosen_one_costs_least(self) -> None:
        content = b"WIFI:T:WPA;S:Gaeste-Beispiel;P:sonne-mond-sterne;;"
        points = []
        for mask in range(masks.MASKS):
            code = qr.encode(content, mask)
            read = reading.read(code.rows)
            self.assertEqual((read.mask, read.content, read.sound), (mask, content, True))
            points.append(masks.penalty(code.rows))
        self.assertEqual(len({tuple(qr.encode(content, mask).rows) for mask in range(8)}), 8)
        self.assertEqual(qr.encode(content).mask, points.index(min(points)))

    def test_fixed_patterns_survive_data_and_mask(self) -> None:
        for length in (5, 60, 120, 240):
            code = qr.encode(b"\xff" * length)
            blank = layout.blank(code.version)
            information = {cell for copy in layout.format_cells(blank.size) for cell in copy}
            for row, column in ((r, c) for r in range(blank.size) for c in range(blank.size)):
                if blank.fixed[row][column] and (row, column) not in information:
                    self.assertEqual(int(code.rows[row][column]), blank.dark[row][column])

    def test_a_damaged_symbol_is_noticed_by_the_reader(self) -> None:
        rows = list(qr.encode(b"Gaeste-Beispiel").rows)
        flipped = "1" if rows[12][15] == "0" else "0"
        rows[12] = rows[12][:15] + flipped + rows[12][16:]
        self.assertFalse(reading.read(rows).sound)

    def test_too_long_is_refused(self) -> None:
        self.assertEqual(qr.encode(b"x" * 251).version, 11)
        with self.assertRaises(ValueError):
            qr.encode(b"x" * 252)

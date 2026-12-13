"""HEIC pictures stored in tiles (every iPhone photo) become the whole picture, not one tile."""

from __future__ import annotations

import copy
import json
import shutil
import unittest
from typing import Any
from unittest import mock

from service.frame_service import journal
from service.frame_service.photos import tiles
from service.frame_service.photos.ffmpeg import Done, Ffmpeg, Surroundings
from service.frame_service.photos.images import Converter
from service.tests import photo_samples as samples
from tests.lib.jpeg import jpeg_size
from tests.lib.temp import temp_dir

OFFSETS = [(0, 0), (512, 0), (1024, 0), (0, 512), (512, 512), (1024, 512)]
# What ffprobe 7.1 tells of a photo of 1200 x 900 in six tiles (shortened to what is read).
PROBED: dict[str, Any] = {
    "stream_groups": [
        {
            "type": "Tile Grid",
            "components": [
                {
                    "width": 1200,
                    "height": 900,
                    "horizontal_offset": 0,
                    "vertical_offset": 0,
                    "subcomponents": [
                        {
                            "stream_index": index,
                            "tile_horizontal_offset": left,
                            "tile_vertical_offset": top,
                        }
                        for index, (left, top) in enumerate(OFFSETS)
                    ],
                }
            ],
        }
    ]
}
STACK = "xstack=inputs=6:layout=0_0|512_0|1024_0|0_512|512_512|1024_512"
QUARTERS = {
    "top left": (220, 30, 30),
    "top right": (30, 30, 220),
    "bottom left": (30, 200, 30),
    "bottom right": (240, 240, 240),
}


def probed_with(**changes: Any) -> str:
    """Return the description of ffprobe with these fields of the grid changed."""
    changed = copy.deepcopy(PROBED)
    changed["stream_groups"][0]["components"][0].update(changes)
    return json.dumps(changed)


class GridTest(unittest.TestCase):
    """From the description of ffprobe to the filter that puts the tiles together."""

    def test_six_tiles(self) -> None:
        grid = tiles.grid_of(json.dumps(PROBED))
        if grid is None:
            self.fail("no grid found")
        inputs = "".join(f"[0:{index}]" for index in range(6))
        chain = f"{inputs}{STACK},crop=1200:900:0:0,scale=320:-1[picture]"
        expected = ["-filter_complex", chain, "-map", "[picture]"]
        self.assertEqual(tiles.filters(grid, "scale=320:-1"), expected)

    def test_no_grid_and_a_turned_picture(self) -> None:
        self.assertIsNone(tiles.grid_of(json.dumps({"stream_groups": []})))
        self.assertIsNone(tiles.grid_of("{}"))
        grid = tiles.grid_of(probed_with(side_data_list=[{"rotation": -90}]))
        if grid is None:
            self.fail("no grid found")
        self.assertIn(",transpose=clock[picture]", tiles.filters(grid, "")[1])

    def test_what_ffprobe_never_says_is_refused(self) -> None:
        unusable: list[dict[str, Any]] = [{"width": "1200; rm"}, {"subcomponents": []}]
        for changes in [*unusable, {"height": -1}]:
            with self.assertRaises(ValueError, msg=str(changes)):
                tiles.grid_of(probed_with(**changes))


class ProbeTest(unittest.TestCase):
    """A picture whose tiles cannot be told is not converted: its first tile is not the photo."""

    def converted(self, probe: Done) -> tuple[bool, int]:
        """Convert a HEIF file whose probe ends like this. Return the result and the runs."""
        root = temp_dir(self)
        (root / "a.heic").write_bytes(b"picture")
        with mock.patch.object(journal, "log") as log:
            converter = Ffmpeg("ffmpeg", Surroundings(False))
            runs = [probe, Done(0, b"", b"")]
            with mock.patch.object(Ffmpeg, "_start", side_effect=runs) as start:
                made = converter.run(root / "a.heic", root / "a.jpg", [], False, "heif")
        self.said = " ".join(str(call.args[0]) for call in log.call_args_list)
        return bool(made), start.call_count

    def test_a_picture_without_tiles_is_converted_as_it_is(self) -> None:
        self.assertEqual(self.converted(Done(0, b'{"stream_groups": []}', b"")), (True, 2))

    def test_a_probe_that_failed_is_no_picture_without_tiles(self) -> None:
        self.assertEqual(self.converted(Done(1, b"", b"")), (False, 1))
        self.assertIn("tiles of a HEIF picture cannot be told", self.said)

    def test_a_description_that_is_not_the_probes_is_survived(self) -> None:
        endless_turn = probed_with(side_data_list=[{"rotation": 1e999}]).encode()
        for output in (b"", b"[1]", b"[" * 100_000, endless_turn, b'{"stream_groups": [7]}'):
            self.assertEqual(self.converted(Done(0, output, b"")), (False, 1), output[:40])


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe") and samples.converter_reads_heic(),
    "needs ffmpeg 7.1 with ffprobe (Debian trixie, as on the device)",
)
class RealTilesTest(unittest.TestCase):
    """With the ffmpeg of the system: the whole picture, every quarter in its place."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        self.converter = Converter(self.root, samples.open_window(), Surroundings(False))

    def colours(self) -> dict[str, tuple[int, ...]]:
        """Return the colour near each corner of the picture squeezed to 16 x 16 pixels."""
        bitmap = self.converter.sample(samples.HEIC_TILES, 16)
        if bitmap is None:
            self.fail("the picture could not be read")
        pixels = bitmap[54:]  # bottom row first, three bytes each: blue, green, red

        def colour(x: int, y: int) -> tuple[int, ...]:
            at = ((15 - y) * 16 + x) * 3
            return tuple(reversed(pixels[at : at + 3]))

        corners = {"top left": (2, 2), "top right": (13, 2), "bottom left": (2, 13)}
        corners["bottom right"] = (13, 13)
        return {name: colour(x, y) for name, (x, y) in corners.items()}

    def test_the_whole_picture_in_the_right_order(self) -> None:
        target = self.root / "photo.jpg"
        self.assertTrue(self.converter.shrink(samples.HEIC_TILES, target, 320, 6))
        self.assertEqual(jpeg_size(target.read_bytes()), (320, 240), "not 512 x 512 of one tile")
        found = self.colours()
        for quarter, wanted in QUARTERS.items():
            distance = max(abs(one - other) for one, other in zip(found[quarter], wanted))
            self.assertLess(distance, 40, f"{quarter}: {found[quarter]}")

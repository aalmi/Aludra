"""HEIC pictures stored in tiles, as an iPhone stores its photos (512 x 512 pixels each).

ffmpeg 7.1 (Debian trixie, the device) reads such a file as one stream per tile and a "Tile
Grid" that says where each tile goes, but its command line does not put them together: the
first tile alone would become the photo. ffprobe tells the grid. Here it becomes a filter
that stacks the tiles, cuts the picture out of the stacked area and turns it upright.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

GRID_TYPE = "Tile Grid"
MAX_TILES = 1024  # 512 x 512 each: far beyond any camera, a bound against a crafted file
# Turns as ffmpeg itself applies a display matrix (fftools: rotation of the matrix, negated).
TURNS = {-90: "transpose=clock", 90: "transpose=cclock", 180: "hflip,vflip", -180: "hflip,vflip"}


@dataclass(frozen=True)
class Grid:
    """Where the tiles go: streams with their offsets, the picture inside the area, its turn."""

    tiles: tuple[tuple[int, int, int], ...]  # (stream index, left, top)
    width: int
    height: int
    left: int
    top: int
    rotation: int = 0


def _whole(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < 1 << 20:
        raise ValueError("not a usable number")
    return value


def _rotation(component: dict[str, Any]) -> int:
    for entry in component.get("side_data_list") or []:
        if isinstance(entry, dict) and isinstance(entry.get("rotation"), (int, float)):
            turn: int = round(float(entry["rotation"]))
            return turn
    return 0


def grid_of(probed: str) -> Grid | None:
    """Return the tile grid ffprobe found (`-show_stream_groups -of json`), None without one.

    Raises ValueError for an answer that is not what ffprobe writes.
    """
    groups = json.loads(probed).get("stream_groups") or []
    group = next((one for one in groups if one.get("type") == GRID_TYPE), None)
    if group is None:
        return None
    component = group["components"][0]
    tiles = tuple(
        (
            _whole(tile["stream_index"]),
            _whole(tile["tile_horizontal_offset"]),
            _whole(tile["tile_vertical_offset"]),
        )
        for tile in component["subcomponents"]
    )
    if not 0 < len(tiles) <= MAX_TILES:
        raise ValueError("no tiles, or too many")
    return Grid(
        tiles,
        _whole(component["width"]),
        _whole(component["height"]),
        _whole(component.get("horizontal_offset", 0)),
        _whole(component.get("vertical_offset", 0)),
        _rotation(component),
    )


def filters(grid: Grid, then: str) -> list[str]:
    """Return the arguments that make the picture of `grid` and run the filters `then` on it."""
    inputs = "".join(f"[0:{index}]" for index, _, _ in grid.tiles)
    layout = "|".join(f"{left}_{top}" for _, left, top in grid.tiles)
    stack = f"xstack=inputs={len(grid.tiles)}:layout={layout}" if len(grid.tiles) > 1 else "null"
    steps = [stack, f"crop={grid.width}:{grid.height}:{grid.left}:{grid.top}"]
    steps += [TURNS[grid.rotation]] if grid.rotation in TURNS else []
    steps += [then] if then else []
    return ["-filter_complex", inputs + ",".join(steps) + "[picture]", "-map", "[picture]"]


def on_grid(wanted: list[str], grid: Grid | None) -> list[str]:
    """Return `wanted` with its filters (`-vf`) applied to the picture the tiles make."""
    if grid is None:
        return wanted
    rest, chain = list(wanted), ""
    if "-vf" in rest:
        at = rest.index("-vf")
        chain = rest[at + 1]
        del rest[at : at + 2]
    return [*filters(grid, chain), *rest]

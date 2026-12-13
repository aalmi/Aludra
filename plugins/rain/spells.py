"""Turns the bars of an hour into its spells of rain: begin, end and strength of each."""

from __future__ import annotations

from typing import Any

# From this rate on a bar counts as rain. The radar's smallest value above zero is 0.12 mm/h.
RAIN_MM_H = 0.1
# Two spells with less than this between them are one: a single dry frame of the radar does
# not end the rain.
MERGE_GAP_S = 600

Bar = dict[str, Any]
Spell = dict[str, Any]


def of_bars(bars: list[Bar], step_s: int) -> list[Spell]:
    """Return the spells of rain within the bars, the first one first.

    A spell is `{"starts", "ends", "peak_mm_h"}`: the start of its first bar, the end of its
    last one, and its strongest rate. `ends` is None when it still rains as the bars end.
    """
    spells: list[Spell] = []
    for bar in bars:
        if bar["mm_h"] < RAIN_MM_H:
            continue
        end = bar["time"] + step_s
        if spells and bar["time"] - spells[-1]["ends"] < MERGE_GAP_S:
            spells[-1]["ends"] = end
            spells[-1]["peak_mm_h"] = max(spells[-1]["peak_mm_h"], bar["mm_h"])
        else:
            spells.append({"starts": bar["time"], "ends": end, "peak_mm_h": bar["mm_h"]})
    if spells and bars and spells[-1]["ends"] == bars[-1]["time"] + step_s:
        spells[-1]["ends"] = None
    return spells

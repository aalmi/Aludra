"""A text that the phone page and the display both have says the same on both.

Usage: python3 -m tests.static.texts_shared         (from the project directory)

The page (remote/page/js/texts) and the display (display/qml/Frame/texts) each carry their own
files, and many keys exist on both sides. One key with two values is how a wording drifts apart,
so it must be equal in every language, unless the key is in EXCEPTIONS with its reason. An entry
that no longer differs is reported too, so the list never keeps a stale excuse.

Run by the unit tests (service/tests/test_texts_shared.py); tests/static/texts.py asks for
the unexplained differences.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from tests.static.files import REPO

PAGE = "remote/page/js/texts"
DISPLAY = "display/qml/Frame/texts"
LANGUAGES = "service/frame_service/languages.json"
# Keys (path with dots, [n] for a list item) that may differ, each with why.
EXCEPTIONS = {
    "errors.unknown_photo": "the display has no photo of its own to name, it only says it is gone",
    "errors.unknown_device": "the display sees an unpaired device, the page an unknown one",
    "errors.clock_not_set": "the display sets the time of day, the page the clock as a whole",
    "durationShortest": "the page shows the value of a slider, the display the fixed first step",
    "durationLongest": "the page shows the value of a slider, the display the fixed last step",
    "photoCount.one": "the display names the single photo, the page has the count in it",
    "notSaved": "only the page can say why, the display has no room for the reason",
    "forgetWifiText": "only the page warns that the page itself becomes unreachable",
    "languageQuestionText": "the page adds where to change it later, the display only asks",
    "languageHint": "each side names itself: the page says this page, the display the phone page",
    "pairingTitle": "the page pairs with the frame, the display shows the code",
    "pairingHint": "the page says what to do there, the display what to do on the other device",
    "caption": "a button on the page, a long description of the setting on the display",
    "noPhotosTitle": "the page speaks of the device, the display of what it found",
    "noPhotosText": "the page says how to add photos, the display asks for an SD card",
    "dateAndClock": "German only: the display writes the time without Uhr, the page with it",
    "rotateHint": "only the page warns that the interface restarts",
}


def flat(value: Any, path: str = "") -> dict[str, Any]:
    """Return every text of a text file by its path ("errors.internal", "rows[0]")."""
    if isinstance(value, dict):
        items = [(join(path, key), item) for key, item in value.items()]
    elif isinstance(value, list):
        items = [(f"{path}[{index}]", item) for index, item in enumerate(value)]
    else:
        return {path: value}
    return {key: text for where, item in items for key, text in flat(item, where).items()}


def join(path: str, key: str) -> str:
    """Return the path of a key below another."""
    return f"{path}.{key}" if path else key


def read(path: Path) -> dict[str, Any]:
    """Return the texts of a file, by path."""
    return flat(json.loads(path.read_text(encoding="utf-8")))


def differing(root: Path) -> dict[str, list[str]]:
    """Return the keys with different values on both sides, and the languages that differ."""
    codes = [entry["code"] for entry in json.loads((root / LANGUAGES).read_text(encoding="utf-8"))]
    found: dict[str, list[str]] = {}
    for code in codes:
        page, display = read(root / PAGE / f"{code}.json"), read(root / DISPLAY / f"{code}.json")
        for key in page.keys() & display.keys():
            if page[key] != display[key] and key != "meta" and not key.startswith("meta."):
                found.setdefault(key, []).append(code)
    return found


def unexplained(root: Path = REPO, exceptions: dict[str, str] | None = None) -> list[str]:
    """Return the keys that differ without an exception in EXCEPTIONS."""
    allowed = EXCEPTIONS if exceptions is None else exceptions
    return [
        f"{key}: differs between page and display in {', '.join(codes)}: "
        "make it equal or add a reason to EXCEPTIONS"
        for key, codes in sorted(differing(root).items())
        if key not in allowed
    ]


def findings(root: Path = REPO, exceptions: dict[str, str] | None = None) -> list[str]:
    """Return unexplained differences, and exceptions without reason or without a difference."""
    allowed = EXCEPTIONS if exceptions is None else exceptions
    found = differing(root)
    result = unexplained(root, allowed)
    result += [
        f"EXCEPTIONS[{key}]: the texts are equal (or the key is gone), remove the entry"
        for key in sorted(allowed)
        if key not in found
    ]
    result += [
        f"EXCEPTIONS[{key}]: no reason" for key, why in sorted(allowed.items()) if not why.strip()
    ]
    return result


def main() -> int:
    """Print the findings. Exit status 1 if there are any."""
    found = findings()
    print("\n".join(found) if found else "texts_shared: shared keys say the same")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

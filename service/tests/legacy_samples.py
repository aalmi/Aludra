"""A device of the first version, built in a test directory: real shapes, invented values.

`build(root)` fills `root` (what `ALUDRA_TEST` names) the way such a device looks: the four
old files in `etc` (where they lay before the data area held the settings), the German names
in `data`, photos on the card and in the device, their shrunk copies under the names the first
version gave them, thumbnails and metadata.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import os
import shutil
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service import legacy_import
from service.frame_service.paths import Paths
from service.frame_service.photos.cache import copy_name
from service.frame_service.write_window import WriteWindow
from tests.lib import fixtures
from tests.lib.temp import temp_dir

# All 29 lines of the first version, none at its default where another value exists.
OLD_SETTINGS = {
    "dauer": "15",
    "zufall": "nein",
    "anpassung": "fuellen",
    "uebergang": "nein",
    "drehung": "270",
    "helligkeit": "60",
    "nacht_an": "ja",
    "nacht_von": "22:30",
    "nacht_bis": "06:15",
    "uhr": "nein",
    "wetter": "ja",
    "ort_name": "Musterstadt",
    "ort_lat": "50.1234",
    "ort_lon": "8.5678",
    "aktien": "ja",
    "aktien_liste": "ACME,GLOBX",
    "nachrichten": "ja",
    "bildinfo": "nein",
    "spalte_seite": "links",
    "haupt": "wetter",
    "waehrung": "usd",
    "muell": "ja",
    "muell_strasse": "1001",
    "muell_name": "Marktplatz",
    "himmel": "ja",
    "nachrichten_ar": "ja",
    "news_kat": "nrw",
    "foto_fest": "karte:/fotos/Urlaub/bild2.jpg",
    "grafik": "ja",
}
OLD_STOCKS = {"schluessel": fixtures.STOCK_KEY, "namen": {"ACME": "Acme Corp.", "GLOBX": "Globex"}}
WIFI_NAME, WIFI_PASSWORD = "Testnetz", "erfundenes-kennwort"
DEPARTED_TOKEN = "left with its plugin"  # noqa: S105 - invented
# What the service after version 1 wrote: the newer state where it holds a value.
FRAME: dict[str, Any] = {
    "core": {
        "main": "sky",
        "country": "AT",
        "language": "de",
        "place_names": False,
        "place_names_service": "https://names.example/reverse",
    },
    "order": ["weather", "sky", "clock"],
    "plugins": {
        "clock": {"enabled": True},
        "news": {"enabled": False, "settings": {"category": "sports", "region": "by"}},
        "stocks": {
            "enabled": True,
            "settings": {
                "key": "neuerer-" + fixtures.STOCK_KEY,
                "symbols": [{"value": "INIT", "label": "Initech"}],
            },
            "allow": {"place": False},
        },
        "departed": {"enabled": True, "settings": {"token": DEPARTED_TOKEN}},
    },
}
INTERNAL = ("20240506-101112-123-am-see.jpg", "20240507-090000-001-ohne.jpg")
CARD = ("bild1.jpg", "Urlaub/bild2.jpg")
METADATA = {
    INTERNAL[0]: {
        "zeit": "2024:05:06 10:11",
        "lat": 52.52,
        "lon": 13.405,
        "ort_hand": "Am See",
        "datum_hand": "2024-05-07",
    },
    INTERNAL[1]: {"zeit": "2023:12:24 18:00"},
}
PLACE_NAMES = {"52.52,13.40": "Berlin", "48.14,11.58": "München"}
PLACE_REQUESTS = {"day": "2026-11-20", "count": 7}
KEPT = {"prices": [1.719, 1.729]}
LAST_UPDATE = "0f3a\n"
# What a power cut in the middle of a write left behind in the first version.
UNFINISHED = (
    "etc/.einstellungen.txt.1-2.neu",
    "data/meta/.x.jpg.json.1-2.neu",
    "data/orte.json.neu",
)
OLD_INTERNAL_ROOT, OLD_CARD_ROOT = "/srv/fotorahmen/fotos", "/fotos"


def _write_lines(path: Path, values: dict[str, str]) -> None:
    lines = ["# Vom Fotorahmen verwaltet"] + [f"{key}={value}" for key, value in values.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _settings_files(folder: Path, frame: bool) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for left_over in ("settings.json", "secrets.json"):
        (folder / left_over).unlink(missing_ok=True)
    _write_lines(folder / "einstellungen.txt", OLD_SETTINGS)
    _write_lines(folder / "wlan.txt", {"ssid": WIFI_NAME, "passwort": WIFI_PASSWORD})
    (folder / "wlan.txt").chmod(0o600)
    (folder / "aktien.json").write_text(json.dumps(OLD_STOCKS), encoding="utf-8")
    (folder / "aktien.json").chmod(0o600)
    if frame:
        (folder / "frame.json").write_text(json.dumps(FRAME), encoding="utf-8")
        (folder / "frame.json").chmod(0o600)


def _copies(cache: Path, old_path: str, photo: Path, variants: str) -> None:
    """Put shrunk copies of a photo into the cache, named as the first version named them."""
    for variant in variants.split(","):
        shutil.copy(photo, cache / copy_name(old_path, photo.stat(), variant))


def _photos(root: Path) -> None:
    data, card = root / "data", root / "card"
    samples = sorted(fixtures.photo_cache().glob("bild*.jpg"))
    for folder in ("fotos", "thumbs", "meta", "cache", "eingang", "plugin-kept"):
        (data / folder).mkdir(parents=True, exist_ok=True)
    shutil.rmtree(card, ignore_errors=True)
    for number, name in enumerate(CARD):
        (card / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(samples[number], card / name)
        os.utime(card / name, (1_700_000_000 + number, 1_700_000_000 + number))
        _copies(data / "cache", f"{OLD_CARD_ROOT}/{name}", card / name, ",k")
    for number, name in enumerate(INTERNAL):
        shutil.copy(samples[2 + number], data / "fotos" / name)
        os.utime(data / "fotos" / name, (1_710_000_000 + number, 1_710_000_000 + number))
        shutil.copy(samples[2 + number], data / "thumbs" / name)
        (data / "meta" / f"{name}.json").write_text(json.dumps(METADATA[name]), encoding="utf-8")
        _copies(data / "cache", f"{OLD_INTERNAL_ROOT}/{name}", data / "fotos" / name, "k,t")


def build(root: Path, frame: bool = True) -> None:
    """Turn `root` into a device of the first version (`frame`: one the rebuild ran on too)."""
    _settings_files(root / "etc", frame)
    for left_over in ("settings.json", "secrets.json"):  # what the test service started with
        (root / fixtures.CONFIGURATION / left_over).unlink(missing_ok=True)
    (root / "run/aludra").mkdir(parents=True, exist_ok=True)
    (root / "run/aludra/card.version").write_text("1\n")
    _photos(root)
    data = root / "data"
    (data / "orte.json").write_text(json.dumps(PLACE_NAMES, ensure_ascii=False), encoding="utf-8")
    (data / "orte-abfragen.json").write_text(json.dumps(PLACE_REQUESTS), encoding="utf-8")
    (data / "plugin-kept/fuel.json").write_text(json.dumps(KEPT), encoding="utf-8")
    (data / "letztes-update").write_text(LAST_UPDATE)
    for unfinished in UNFINISHED:
        (root / unfinished).write_text("{")
    (data / "update.log").write_text("ok\n")


def identity(root: Path) -> dict[str, tuple[bytes, tuple[int, ...]]]:
    """Return every file and directory below `root` with content and all that says who it is.

    Mode, owner, size, modification time and inode. Left out: the change time and the link
    count (a hard link to the file alters both) and the access time (reading alters it).
    """
    found: dict[str, tuple[bytes, tuple[int, ...]]] = {}
    for path in sorted(root.rglob("*")):
        status = path.lstat()
        kept = (status.st_mode, status.st_uid, status.st_gid, status.st_mtime_ns, status.st_ino)
        size = status.st_size if path.is_file() else 0
        content = path.read_bytes() if path.is_file() else b""
        found[str(path.relative_to(root))] = (content, (*kept, size))
    return found


def snapshot(root: Path) -> dict[str, tuple[bytes, int]]:
    """Return every file below `root` with content and mode (directories with empty content)."""
    found = {}
    for path in sorted(root.rglob("*")):
        content = path.read_bytes() if path.is_file() else b""
        found[str(path.relative_to(root))] = (content, path.stat().st_mode)
    return found


def paths_of(root: Path) -> Paths:
    """Return the paths of a service whose data lie below `root`, its settings in `etc`.

    The import reads the settings wherever they lie. On the device they are moved onto the
    data area first (`data_area.py`), which the tests of the service show.
    """
    with mock.patch.dict(os.environ, {"ALUDRA_TEST": str(root)}):
        paths = Paths.from_environment()
    return dataclasses.replace(paths, configuration=paths.old_configuration)


def read(path: Path) -> Any:
    """Return the content of a JSON file."""
    return json.loads(path.read_text(encoding="utf-8"))


class ImportCase(unittest.TestCase):
    """A device of the first version in a temporary directory."""

    frame = False

    def setUp(self) -> None:
        """Build the device."""
        self.root = temp_dir(self)
        build(self.root, self.frame)
        self.paths = paths_of(self.root)
        self.window = WriteWindow(False)

    def run_import(self, root: Path | None = None) -> list[str]:
        """Run the import for this device (or the one below `root`). Return its report."""
        paths = paths_of(root) if root else self.paths
        with contextlib.redirect_stdout(io.StringIO()):
            return legacy_import.run(paths, self.window)

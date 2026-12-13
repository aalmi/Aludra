"""Updates from the photo card or a stick, without Wi-Fi (docs/updates.md).

The same bundle as on the web, `*.raucb` at the top of the card (/media/card, mounted read-only),
is checked and written the same way: RAUC checks its signature and update/pre-install its device,
its version and whether it failed here before. Called by check.py (`card-look`, `card`), which
holds the lock of the updates and hands what it has over as `base` (the tests load it under
another name, so it is not imported here):
- card-look reads every bundle on the card with `rauc info` (signature checked) and notes the one
  with the newest version for this device in /run/aludra/update-card.json, with what the
  device knows of it ("available" while it is new). The service starts it when a bundle comes
  onto the card and shows it in the settings.
- card writes that bundle into the free slot (asked for on a settings page). It then waits for
  the night like any other update, and check.json tells what came of it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import versions  # beside this file

CARD = Path("/media/card")
MOST = 4


def bundles(card: Path) -> list[Path]:
    """Return the bundles at the top of the card, at most four, by name."""
    try:
        return sorted(path for path in card.glob("*.raucb") if path.is_file())[:MOST]
    except OSError:
        return []


def newest(card: Path, command: Any, base: Any) -> tuple[Path | None, dict[str, Any]]:
    """Return the bundle with the newest version for this device, with what RAUC read of it."""
    best: tuple[Path | None, dict[str, Any]] = (None, {})
    refused = ""
    for path in bundles(card):
        try:
            info = base.bundle_info(str(path), command)
        except base.LookError as error:
            refused = refused or error.detail
            continue
        version = info.get("version")
        if info.get("compatible") != base.compatible() or not isinstance(version, str):
            refused = refused or f"{path.name} is for {info.get('compatible')!r}"
            continue
        if not versions.valid(version):
            continue
        if best[0] is None or versions.compare(version, str(best[1]["version"])) > 0:
            best = (path, info)
    return best if best[0] is not None else (None, {"detail": refused})


def note(content: dict[str, Any], base: Any) -> None:
    """Write what the card holds for the service (update-card.json), whole or not at all."""
    target: Path = base.CARD_NOTE
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = target.with_name(target.name + ".new")
    fresh.write_text(json.dumps(content) + "\n", encoding="utf-8")
    fresh.replace(target)


def look(update: Path, command: Any, base: Any, card: Path = CARD) -> dict[str, Any]:
    """Read the bundles on the card and note the newest for this device. Return the note."""
    base.busy("looking", source="card")
    path, info = newest(card, command, base)
    if path is None:
        found: dict[str, Any] = {"file": None, "version": None, "result": "refused"}
        first = bundles(card)
        found |= {"file": first[0].name if first else None, "detail": info.get("detail", "")}
    else:
        version = str(info["version"])
        known = base.known(version, update)
        found = {"file": path.name, "version": version, "result": known or "available"}
    note(found, base)
    return found | {"path": str(path) if path else ""}


def install(update: Path, command: Any, base: Any, card: Path = CARD) -> dict[str, Any]:
    """Write the newest bundle of the card. Return what came of it for check.json."""
    seen = look(update, command, base, card)
    found = {"source": "card", "version": seen["version"], "result": seen["result"]}
    if seen["result"] != "available":
        return found | ({"detail": seen["detail"]} if seen.get("detail") else {})
    result, detail = base.write(seen["path"], str(seen["version"]), command, "card")
    after = "waiting" if result == "installed" else "refused"
    note({key: seen[key] for key in ("file", "version")} | {"result": after}, base)
    return found | {"result": result} | ({"detail": detail} if detail else {})

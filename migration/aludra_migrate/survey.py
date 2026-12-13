"""What the device is now: which state, how far the migration has come, what is unexpected.

Two old states are known. **A** is `main` from before the rename: `fotorahmen-web.service`
starts the package `frame_service` itself, the data have the layout of today (`settings.json`).
**V1** is the device of the first version and of the rebuild until the legacy was removed:
`fotorahmen-web.service` starts `/usr/local/bin/fotorahmen-web` (a drop-in may switch it to
the package), the settings are still the files of version 1. Anything else is refused.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import layout, record, switch, units
from .host import Host
from .record import Record
from .units import Link

FRESH, OLD, PREPARING, PREPARED = "fresh", "old", "preparing", "prepared"
SWITCHING, NEW, CLEANING, UNKNOWN = "switching", "new", "cleaning", "unknown"
V1_START = "/usr/local/bin/fotorahmen-web"
A_START = "/usr/bin/python3 -m frame_service"
A_DIRECTORY = layout.OLD_PROGRAM + "/service"
NEW_PATHS = (layout.NEW_CONFIGURATION, layout.NEW_DATA, layout.NEW_PROGRAM)


@dataclass(frozen=True)
class Survey:
    """The state of the device as far as the migration is concerned."""

    phase: str
    kind: str = ""
    problem: str = ""
    record: Record | None = None
    intent: str | None = None
    old_links: list[Link] = field(default_factory=list)
    new_links: list[Link] = field(default_factory=list)


def _settings_of_unit(text: str) -> dict[str, str]:
    """Return the last value of every key of the [Service] section of a unit file."""
    found, section = {}, ""
    for line in (raw.strip() for raw in text.splitlines()):
        if line.startswith("["):
            section = line
        elif section == "[Service]" and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            found[key.strip()] = value.strip()
    return found


def old_kind(host: Host) -> tuple[str, str]:
    """Return ("A" or "V1", "") for a known old state, else ("", what is unexpected)."""
    unit = host.path(f"{layout.SYSTEM_UNITS}/{layout.OLD_SERVICE}")
    try:
        service = _settings_of_unit(unit.read_text(encoding="utf-8"))
    except OSError as error:
        return "", f"{layout.OLD_SERVICE} cannot be read: {error}"
    start = service.get("ExecStart", "")
    if start == V1_START:
        kind = "V1"
    elif start == A_START and service.get("WorkingDirectory") == A_DIRECTORY:
        kind = "A"
    else:
        return "", f"{layout.OLD_SERVICE} starts {start!r}, which no known version did"
    missing = [path for path, _ in layout.DATA_TREES if not host.path(path).is_dir()]
    if missing:
        return "", f"the data directory {missing[0]} is missing"
    return kind, ""


def _without_record(host: Host, old_links: list[Link], new_links: list[Link]) -> Survey:
    if new_links and not old_links:
        return Survey(FRESH, new_links=new_links)
    if not any(link.unit == layout.OLD_SERVICE for link in old_links) or new_links:
        problem = "neither the old nor the new state is enabled as a whole"
        return Survey(UNKNOWN, problem=problem, old_links=old_links, new_links=new_links)
    kind, problem = old_kind(host)
    started = host.path(layout.STARTED).exists()
    foreign = [path for path in NEW_PATHS if host.path(path).exists()]
    if not problem and foreign and not started:
        problem = f"{foreign[0]} exists, but the migration did not make it"
    phase = UNKNOWN if problem else (PREPARING if started else OLD)
    return Survey(phase, kind, problem, old_links=old_links)


def survey(host: Host) -> Survey:
    """Look at the device and tell its state."""
    old_links = units.enabled(host, tuple(layout.UNIT_SUCCESSORS))
    new_links = units.enabled(host, layout.NEW_UNITS)
    found = record.load(host)
    if found is None:
        return _without_record(host, old_links, new_links)
    towards = switch.intent(host)
    known = Survey(UNKNOWN, found.kind, "", found, towards, old_links, new_links)
    if host.path(layout.CLEANING).exists():
        return replace(known, phase=CLEANING)
    if towards:
        return replace(known, phase=SWITCHING)
    if new_links and not old_links:
        return replace(known, phase=NEW)
    if old_links and not new_links:
        return replace(known, phase=PREPARED)
    return replace(known, problem="the old and the new state are both, or neither, enabled")

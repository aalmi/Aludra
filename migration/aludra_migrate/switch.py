"""The switch between the old and the new state, decided by one file: the intent.

Before the intent is written the device boots into the state it had. Nothing of the other
state is enabled. Writing the intent (one rename) decides: from then on the switch is
finished in any case, by the run that wrote it or, after a power cut, by the resume unit early
in the next boot, before any unit of either state starts. The steps after the intent
are each idempotent, so finishing them twice does no harm:

1. units of the state left behind are disabled, those of the target state enabled.
2. the files that both states read get the target's content: configuration (`bundle.py`),
   the host name and /etc/hosts (`keep_host_name`), the drop-in of an installed system
   (`keep_installed`).

Then the intent is removed, and the resume unit is disabled.
"""

from __future__ import annotations

import stat

from . import layout, units
from .host import Host, MigrationError
from .record import Record

TOWARDS = ("new", "old")
HOSTS, HOST_NAME = "/etc/hosts", "/etc/hostname"
# Kept by every prepare (keep_host_name, keep_installed).
KEPT_ALWAYS = (HOSTS, HOST_NAME, layout.INSTALLED_DROP_IN)
OWN_ADDRESS = "127.0.1.1"


def intent(host: Host) -> str | None:
    """Return the state a switch has begun towards, None if no switch is under way."""
    try:
        towards = host.path(layout.INTENT).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    if towards not in TOWARDS:
        raise MigrationError(f"{layout.INTENT} says {towards!r} instead of new or old")
    return towards


def check_ready(host: Host, record: Record, towards: str) -> None:
    """Raise unless everything the steps after the intent need is there.

    Those steps cannot fail for a reason that is known before: the unit files to be enabled
    can be read and name their target, the files of the target state are kept.
    """
    targets = record.new_units() if towards == "new" else ()
    for unit in (*targets, layout.RESUME_UNIT):
        units.wanted_by(host, unit)
    files = [link.unit_file() for link in record.old_links]
    missing = [file for file in files if not host.path(file).is_file()]
    if towards == "old" and missing:
        raise MigrationError(f"{missing[0]} is missing")
    if not host.path(f"{layout.SWITCHED}/{towards}").is_dir():
        raise MigrationError(f"{layout.SWITCHED}/{towards} is missing: run prepare again")


def begin(host: Host, towards: str) -> None:
    """Enable the resume unit, then write the intent: from here on the switch is decided."""
    units.enable(host, layout.RESUME_UNIT)
    if intent(host) != towards:
        host.write(layout.INTENT, towards + "\n")


def finish(host: Host) -> None:
    """End a switch whose steps are done: intent first, then the unit that would resume it."""
    host.remove(layout.INTENT)
    units.disable(host, (layout.RESUME_UNIT,))


def apply(host: Host, record: Record, towards: str) -> None:
    """Do every step of the switch towards the new or the old state (again)."""
    if towards == "new":
        units.disable(host, tuple(layout.UNIT_SUCCESSORS))
        for unit in record.new_units():
            units.enable(host, unit)
    else:
        units.disable(host, layout.NEW_UNITS)
        units.restore(host, list(record.old_links))
    _place_switched(host, towards)


def keep(host: Host, path: str, new: tuple[bytes, int] | None) -> None:
    """Keep what the old state has at `path` now and what the new state will have there.

    `new` is content and mode, None if the new state has no such file. Called before the
    switch, while the old state is in place.
    """
    current = host.path(path)
    if current.is_file():
        old = (current.read_bytes(), stat.S_IMODE(current.stat().st_mode))
        host.place(f"{layout.SWITCHED}/old{path}", *old)
    else:
        host.remove(f"{layout.SWITCHED}/old{path}")  # the way back removes the file
    if new is None:
        host.remove(f"{layout.SWITCHED}/new{path}")
    else:
        host.place(f"{layout.SWITCHED}/new{path}", *new)


def keep_host_name(host: Host, coming: str) -> None:
    """Keep /etc/hostname and /etc/hosts of both states: the new name, and the old line renamed."""
    keep(host, HOST_NAME, (f"{coming}\n".encode(), 0o644))
    hosts = host.path(HOSTS)
    if hosts.is_file():
        lines = hosts.read_text(encoding="utf-8").splitlines()
        renamed = "\n".join(_renamed(line) for line in lines) + "\n"
        keep(host, HOSTS, (renamed.encode(), stat.S_IMODE(hosts.stat().st_mode)))


def keep_current(host: Host, coming: str) -> None:
    """Keep the files of the old state again as they are now (a commit, before the switch).

    The old state ran on since prepare and may have changed one: the way back restores what it
    has now, and /etc/hosts of the new state follows it. The new side of the other files comes
    from the bundle and stays.
    """
    for path in kept_paths(host):
        current = host.path(path)
        if current.is_file():
            kept = (current.read_bytes(), stat.S_IMODE(current.stat().st_mode))
            host.place(f"{layout.SWITCHED}/old{path}", *kept)
        else:
            host.remove(f"{layout.SWITCHED}/old{path}")
    keep_host_name(host, coming)


def keep_installed(host: Host) -> None:
    """Keep the drop-in that lets the display start whatever card is put in (new state only)."""
    keep(host, layout.INSTALLED_DROP_IN, (layout.INSTALLED_DROP_IN_TEXT.encode(), 0o644))


def kept_paths(host: Host) -> list[str]:
    """Return the paths on the device that the store of switched files keeps a side of."""
    store = host.path(layout.SWITCHED)
    kept = {
        "/" + str(path.relative_to(store / part))
        for part in TOWARDS
        for path in (store / part).rglob("*")
        if path.is_file()
    }
    return sorted(kept)


def drop(host: Host, path: str) -> None:
    """Forget both sides kept for `path`: the switch leaves that file alone."""
    for part in TOWARDS:
        host.remove(f"{layout.SWITCHED}/{part}{path}")


def _place_switched(host: Host, side: str) -> None:
    """Give every switched file the content it has in the state `side`, or remove it."""
    store = host.path(layout.SWITCHED)
    for path in kept_paths(host):
        source = store / side / path.lstrip("/")
        if source.is_file():
            host.place(path, source.read_bytes(), stat.S_IMODE(source.stat().st_mode))
        else:
            host.remove(path)


def _renamed(line: str) -> str:
    """Return a line of /etc/hosts with the old host name of the device replaced."""
    fields = line.split()
    if not fields or fields[0] != OWN_ADDRESS or layout.OLD_HOST not in fields:
        return line
    return " ".join(layout.NEW_HOST if field == layout.OLD_HOST else field for field in fields)

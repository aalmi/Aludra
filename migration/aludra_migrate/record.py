"""What prepare found and did, kept on the device until the cleanup (`prepared.json`).

It is written last by prepare and marks it complete. The switch reads from it which units the
old state had enabled and which host name it had, so that the way back restores exactly that.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from . import layout
from .host import Host, MigrationError
from .units import Link

FORMAT = 1


@dataclass(frozen=True)
class Record:
    """The old state as prepare found it, and the data the copy was made from."""

    kind: str  # "A" (main before the rename) or "V1" (the first version)
    old_links: tuple[Link, ...]
    host_name: str
    fingerprint: str  # of the old data directories when the copy was made
    bundle_version: str

    def new_units(self) -> tuple[str, ...]:
        """Return the units the new state enables: the successors of the old ones and more.

        The installer is not among them, even if the old state had its predecessor enabled.
        """
        followed = {layout.UNIT_SUCCESSORS[link.unit] for link in self.old_links}
        return tuple(sorted((followed | set(layout.NEW_ONLY_UNITS)) - set(layout.NOT_ENABLED)))

    def new_host_name(self) -> str:
        """Return the host name of the new state. A name the owner chose himself stays."""
        return layout.NEW_HOST if self.host_name == layout.OLD_HOST else self.host_name


def load(host: Host) -> Record | None:
    """Return the record, None if prepare has not completed."""
    path = host.path(layout.RECORD)
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise MigrationError(f"{layout.RECORD} cannot be read: {error}") from error
    if not isinstance(content, dict) or content.get("format") != FORMAT:
        raise MigrationError(f"{layout.RECORD} has an unknown format")
    try:
        links = tuple(Link(*map(str, entry)) for entry in content["old_links"])
        fields = (content[key] for key in ("kind", "host_name", "fingerprint", "version"))
        kind, host_name, fingerprint, version = (str(value) for value in fields)
    except (KeyError, TypeError) as error:
        raise MigrationError(f"{layout.RECORD} is incomplete or damaged ({error!r})") from error
    return Record(kind, links, host_name, fingerprint, version)


def save(host: Host, record: Record) -> None:
    """Write the record (completely or not at all)."""
    content = {
        "format": FORMAT,
        "kind": record.kind,
        "old_links": [[link.folder, link.unit, link.target] for link in record.old_links],
        "host_name": record.host_name,
        "fingerprint": record.fingerprint,
        "version": record.bundle_version,
    }
    host.write(layout.RECORD, json.dumps(content, indent=1) + "\n", 0o644)

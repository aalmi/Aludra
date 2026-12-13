"""The users of the device: read from /etc/passwd and /etc/group, changed with useradd/userdel."""

from __future__ import annotations

from collections.abc import Iterable

from . import layout
from .host import Host, MigrationError

MIN_FIELDS = 4


def _table(host: Host, name: str) -> dict[str, tuple[int, int]]:
    """Return name -> (id, group id) of /etc/passwd, or name -> (id, id) of /etc/group."""
    try:
        lines = host.path(f"/etc/{name}").read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise MigrationError(f"/etc/{name} cannot be read: {error}") from error
    found = {}
    for line in lines:
        fields = line.split(":")
        if len(fields) < MIN_FIELDS or not fields[2].isdigit():
            continue
        group = fields[3] if name == "passwd" else fields[2]
        found[fields[0]] = (int(fields[2]), int(group) if group.isdigit() else -1)
    return found


def users(host: Host) -> dict[str, tuple[int, int]]:
    """Return every user with its id and the id of its group."""
    return _table(host, "passwd")


def groups(host: Host) -> dict[str, int]:
    """Return every group with its id."""
    return {name: ids[0] for name, ids in _table(host, "group").items()}


def successors(host: Host) -> tuple[dict[int, int], dict[int, int]]:
    """Return the user and group ids of the old users mapped to those of their successors.

    Users and groups that are not there on both sides are left out.
    """
    known, named_groups = users(host), groups(host)
    user_ids, group_ids = {}, {}
    for old, new in layout.USER_SUCCESSORS.items():
        if old in known and new in known:
            user_ids[known[old][0]] = known[new][0]
        if old in named_groups and new in named_groups:
            group_ids[named_groups[old]] = named_groups[new]
    return user_ids, group_ids


def old_ids(host: Host) -> tuple[set[int], set[int]]:
    """Return the user and the group ids of the old users, whether a successor is there or not."""
    known, named_groups = users(host), groups(host)
    user_ids = {known[old][0] for old in layout.USER_SUCCESSORS if old in known}
    group_ids = {named_groups[old] for old in layout.USER_SUCCESSORS if old in named_groups}
    return user_ids, group_ids


def add_new(host: Host) -> None:
    """Add the users of the new state that are missing, as the image build makes them."""
    known = users(host)
    for name, options in layout.NEW_USERS.items():
        if name not in known:
            host.run("useradd", *layout.SYSTEM_USER, *options, name)


def remove(host: Host, names: Iterable[str]) -> None:
    """Remove users and then any group of the same name that outlived its user."""
    for name in names:
        if name in users(host):
            host.run("userdel", name)
        if name in groups(host):
            host.run("groupdel", name)

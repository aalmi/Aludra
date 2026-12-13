"""Stores the pictures of the news in the directory of the plugin. Displays load nothing foreign."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from collections.abc import Collection
from pathlib import Path
from typing import Any

from frame_kit import net

from .picture_shape import HEAD_BYTES, aspect_of, size_of
from .refused import FILE_NAME as REFUSED_FILE
from .refused import Refused

MAX_BYTES = 2_000_000
TOO_LARGE = -1  # in place of the size of a picture beyond MAX_BYTES
# The longest side of a picture that is kept. A small file can name a huge size, and the
# display of the 2 GB device would have to decode it. News pictures are far smaller.
SIDE_MAX = 4096
# What all files of the plugin may take together. The service allows 16 MiB and removes the
# whole directory beyond that, the record of the request budget included. The pictures stay
# well below, so that the files never reach that limit.
STORE_LIMIT_BYTES = 12_000_000
# The service ends a run after 30 s. Downloads start in the first 15 s and each one gives up
# after 10 s, so a slow source costs one run a few pictures, never the news.
BUDGET_S = 15
TIMEOUT_S = 10
MAX_FAILURES = 3
# Picture addresses of the sources are far shorter. Every item carries two of them in `data`,
# which the service refuses beyond 256 kB: a source naming huge ones would cost all the news.
ADDRESS_LENGTH_MAX = 500
READABLE_BY_SERVICE = 0o644  # the service that hands out the files runs as another user

Item = dict[str, Any]


def file_name(address: str) -> str:
    """Return the name a picture is stored under, derived from its address."""
    return hashlib.sha256(address.encode()).hexdigest()[:16] + ".jpg"


def is_address(value: object) -> bool:
    """Tell whether a source may name this address as a picture: https only, not overly long.

    In test mode (`ALUDRA_TEST`) the stand-ins for the sources serve pictures over http on this
    machine, so those addresses pass as well.
    """
    if not isinstance(value, str) or len(value) > ADDRESS_LENGTH_MAX:
        return False
    return value.startswith("https://") or (
        bool(os.environ.get("ALUDRA_TEST")) and net.is_loopback_http(value)
    )


def allowed_hosts() -> list[str]:
    """Return the hosts the plugin may load from: `network` of its plugin.json."""
    description = json.loads(Path(__file__).with_name("plugin.json").read_text(encoding="utf-8"))
    return [host.lower() for host in description["network"]]


def is_allowed(address: str, hosts: list[str]) -> bool:
    """Tell whether a picture may be requested: its host is listed (`*.` covers all names below)."""
    host = net.host_of(address)
    if os.environ.get("ALUDRA_TEST") and host in net.LOOPBACK_HOSTS:
        return True
    return net.host_matches(host, hosts)


def sync(
    shown: list[Item],
    others: list[Item],
    directory: Path,
    started: float,
    kept_files: Collection[str] = (),
) -> bool:
    """Bring the stored pictures in line with the items and tell whether pictures are still missing.

    Missing pictures are downloaded until the time of the run (begun at `started`, monotonic
    clock) is used up: small ones of the shown items first, then their large ones, then the small
    ones of the other items. Every item gets `image` and `image_large` set to what is stored, and
    `image_aspect` and `image_large_aspect` to the shapes of those. Files that no item refers to
    are deleted, except those named in `kept_files`.
    """
    small_shown = [item["image_url"] for item in shown]
    large_shown = [item["image_large_url"] for item in shown]
    small_others = [item["image_url"] for item in others]
    wanted = list(dict.fromkeys(small_shown + large_shown + small_others))
    kept = {*kept_files, REFUSED_FILE}
    names = {file_name(address) for address in wanted}
    # Pictures of news that are gone must not take the room of the new ones.
    _delete_unused(directory, names | kept)
    missing = _download_missing(wanted, directory, started, Refused(directory, names, _now()))
    for item in shown + others:
        item["image"] = _reference(item["image_url"], directory)
        item["image_large"] = None
    # Large pictures are kept for the shown list only: all of them would not fit into the 16 MB
    # a plugin may store.
    for item in shown:
        item["image_large"] = _reference(item["image_large_url"], directory)
    for item in shown + others:
        item["image_aspect"] = _aspect(item["image"], directory)
        item["image_large_aspect"] = _aspect(item["image_large"], directory)
    references = [item[key] for item in shown + others for key in ("image", "image_large")]
    used = {reference[len("file:") :] for reference in references if reference}
    _delete_unused(directory, used | kept)
    return missing


def _now() -> int:
    return int(time.time())


def _download_missing(
    addresses: list[str], directory: Path, started: float, refused: Refused
) -> bool:
    """Download the pictures that are not stored yet and tell whether one is still missing.

    A picture in `refused` is not asked for, and one refused in this run is noted there.
    """
    hosts = allowed_hosts()
    # Counted per host: a source whose pictures fail must not keep the others from loading.
    failures: dict[str, int] = {}
    missing = False
    room = STORE_LIMIT_BYTES - _stored_bytes(directory)
    for address in addresses:
        target = directory / file_name(address)
        host = net.host_of(address)
        if target.is_file() or target.name in refused or not is_allowed(address, hosts):
            continue
        late = time.monotonic() - started >= BUDGET_S
        if failures.get(host, 0) >= MAX_FAILURES or late or room <= 0:
            missing = True
            continue
        stored = _download(address, target, hosts, min(MAX_BYTES, room))
        if stored is None:
            failures[host] = failures.get(host, 0) + 1
            missing = True
        elif stored <= 0:
            # No picture to show, and asking again would bring the same: remembered, so that
            # the following runs do not download it again.
            refused.note(target.name, _now(), for_good=stored == TOO_LARGE)
        else:
            room -= stored
    # Not remembered: the next run asks again, so this one is reported as incomplete.
    return not _remember(refused, directory) or missing


def _remember(refused: Refused, directory: Path) -> bool:
    """Store the list of refused pictures if it changed. False if that failed."""
    unsaved = refused.unsaved()
    try:
        if unsaved is not None:
            write_atomically(directory / REFUSED_FILE, unsaved)
    except OSError:
        return False
    return True


def _stored_bytes(directory: Path) -> int:
    return sum(path.stat().st_size for path in directory.iterdir() if path.is_file())


def _download(address: str, target: Path, hosts: list[str], limit_bytes: int) -> int | None:
    """Store one picture of at most `limit_bytes` and return its size.

    0 if the answer arrived but is no picture that may be shown, TOO_LARGE if it is larger
    than any picture may be, None if it did not arrive or could not be stored, which may
    change soon (also when only the room that is left was too small for it).
    """
    try:
        data = net.get_bytes(
            address, limit_bytes=limit_bytes, timeout_s=TIMEOUT_S, redirect_hosts=hosts
        )
        if not _is_showable(data):
            return 0
        write_atomically(target, data)
    except net.FetchError as error:
        return TOO_LARGE if error.too_large and limit_bytes >= MAX_BYTES else None
    except OSError:
        # Handled by the caller: the item stays without picture and the run is reported as
        # incomplete, so the service asks again.
        return None
    return len(data)


def _is_showable(data: bytes) -> bool:
    """Tell whether the bytes are a picture that may be stored and shown."""
    if not _is_picture(data):
        return False
    # A picture whose size cannot be told is not stored either: the display would have to
    # decode it without knowing how large it is.
    size = size_of(data[:HEAD_BYTES])
    return size is not None and min(size) > 0 and max(size) <= SIDE_MAX


def _is_picture(data: bytes) -> bool:
    """Tell whether the bytes begin like a JPEG, PNG or WebP file."""
    is_webp = data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")) or is_webp


def write_atomically(target: Path, data: bytes) -> None:
    """Write a file completely or not at all."""
    # The dot keeps the unfinished file from being handed out (names must not begin with one).
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=".")
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        temporary.chmod(READABLE_BY_SERVICE)
        temporary.replace(target)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def _reference(address: str, directory: Path) -> str | None:
    """Return the `file:` reference of a picture, or None while it is not stored."""
    name = file_name(address)
    return f"file:{name}" if (directory / name).is_file() else None


def _aspect(reference: str | None, directory: Path) -> float | None:
    """Return width / height of a stored picture, None without one."""
    return aspect_of(directory / reference[len("file:") :]) if reference else None


def _delete_unused(directory: Path, used: set[str]) -> None:
    """Delete the files no item refers to (also what an interrupted run left behind)."""
    for path in directory.iterdir():
        if path.is_file() and path.name not in used:
            path.unlink()

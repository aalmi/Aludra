"""Settings no surface may read: a `secret`, and a list with an address that is one.

The private address of a calendar opens it to everybody who knows it, so a field of type `url`
may be declared `"secret": true`. A list with such a field is stored as a whole in
`secrets.json` (its order and its entries belong together). A surface gets a handle in place of
the address (`kept:<digest>`), which is no address and leads nowhere. It sends the handle back
with the entry it renames or moves, and the service puts the stored address in its place.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from typing import Any

from .setting_specs import SettingSpec

HANDLE = "kept:"
DIGEST_LENGTH = 32


def is_hidden(spec: SettingSpec) -> bool:
    """Tell whether the value of a setting belongs into the secret store."""
    return spec.type == "secret" or bool(_keys(spec))


def _keys(spec: SettingSpec) -> list[str]:
    """Return the keys of the secret fields of a list."""
    return [field.key for field in spec.fields if field.secret]


def held(specs: Iterable[SettingSpec], chosen: Any, secrets: dict[str, Any]) -> dict[str, Any]:
    """Return the stored values of a plugin, brought together from both files.

    `chosen` are those of `settings.json`. They win where both files name a key (the import of
    older files could not tell every text from a secret), but not for a hidden setting: one that
    became hidden keeps its old value there until it is written again. The other way round, a
    list whose addresses were given as secrets is left out once its description no longer calls
    them so: an update of a plugin must not show them to every paired device.
    """
    merged = {**secrets, **(chosen if isinstance(chosen, dict) else {})}
    for spec in specs:
        if spec.key not in secrets:
            continue
        if is_hidden(spec):
            merged[spec.key] = secrets[spec.key]
        elif merged[spec.key] is secrets[spec.key] and holds_address(merged[spec.key]):
            del merged[spec.key]
    return merged


def holds_address(value: Any) -> bool:
    """Tell whether a value of the secret store is a list with addresses (stored as https)."""
    entries = (
        [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []
    )
    texts = [text for entry in entries for text in entry.values() if isinstance(text, str)]
    return any(text.startswith("https://") for text in texts)


def handle(address: str) -> str:
    """Return what stands for a stored address outside the service."""
    return HANDLE + hashlib.sha256(address.encode()).hexdigest()[:DIGEST_LENGTH]


def masked(spec: SettingSpec, value: Any) -> Any:
    """Return the value of a setting as a surface may see it."""
    if spec.type == "secret":
        return bool(value)
    keys = _keys(spec)
    if not keys:
        return value
    return [{**entry, **{key: handle(entry[key]) for key in keys}} for entry in value]


def restored(spec: SettingSpec, given: Any, current: Any) -> Any:
    """Return a list as sent by a surface with the stored addresses for their handles.

    `current` is the list that holds, wherever it is stored. A handle of no stored address stays
    as it is. It is no address, so the check of the values refuses it.
    """
    if not _keys(spec) or not isinstance(given, list):
        return given
    return [restored_entry(spec, entry, current) for entry in given]


def restored_entry(spec: SettingSpec, given: Any, current: Any) -> Any:
    """Return one entry of a list with the stored addresses for its handles (`restored`)."""
    keys = _keys(spec)
    if not keys or not isinstance(given, dict):
        return given
    entries = (
        [entry for entry in current if isinstance(entry, dict)] if isinstance(current, list) else []
    )
    known = {
        handle(entry[key]): entry[key]
        for entry in entries
        for key in keys
        if isinstance(entry.get(key), str)
    }
    swapped = {key: known[given[key]] for key in keys if _is_known(given.get(key), known)}
    return {**given, **swapped}


def _is_known(value: Any, known: dict[str, str]) -> bool:
    return isinstance(value, str) and value in known


def answered(spec: SettingSpec, given: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """Return a checked entry for the surface that sent `given`.

    Where it sent a handle it gets the handle back, never the address. An address it typed
    itself comes back as it will be stored.
    """
    sent = {key: given[key] for key in _keys(spec) if str(given[key]).startswith(HANDLE)}
    return {**entry, **sent}

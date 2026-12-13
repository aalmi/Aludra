"""The paired phones and computers, `paired-devices.json` in the data area (mode 0600).

Each device gets a random token when it pairs. Only the SHA-256 of the token is stored: a
token has 256 bits of chance, so a slow hash would add nothing, and whoever reads the file
cannot pose as a device. A device is forgotten on the screen of the frame.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path
from typing import Any

from ..document_store import Document, DocumentStore
from ..write_window import WriteWindow

FILE_MODE = 0o600
MAX_DEVICES = 32
TOKEN_BYTES = 32
ID_BYTES = 4
KINDS = frozenset({"iphone", "ipad", "android", "mac", "windows", "linux", "other"})
# What a User-Agent header says, in the order it is asked: Android also says Linux.
SIGNS = (
    ("iPhone", "iphone"),
    ("iPad", "ipad"),
    ("Android", "android"),
    ("Macintosh", "mac"),
    ("Windows", "windows"),
    ("Linux", "linux"),
)


class TooManyDevicesError(Exception):
    """MAX_DEVICES are paired already. One must be forgotten first."""


def kind_of(user_agent: str) -> str:
    """Return what kind of device a browser runs on, as a key the surfaces translate."""
    return next((kind for sign, kind in SIGNS if sign in user_agent), "other")


def digest(token: str) -> str:
    """Return the SHA-256 of a token as hex: what the file keeps instead of the token."""
    return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()


def _entry(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    identifier, kind, paired = value.get("id"), value.get("kind"), value.get("paired_at")
    hashed = value.get("token_sha256")
    usable = isinstance(identifier, str) and isinstance(hashed, str) and len(hashed) == 64  # noqa: PLR2004 - hex of SHA-256
    if not usable or not isinstance(paired, int):
        return None
    return {
        "id": identifier,
        "kind": kind if kind in KINDS else "other",
        "paired_at": paired,
        "token_sha256": hashed,
    }


def shaped(document: Document) -> Document:
    """Return the document with only well-formed devices."""
    listed = document.get("devices")
    entries = [_entry(value) for value in listed] if isinstance(listed, list) else []
    return {"devices": [entry for entry in entries if entry is not None][:MAX_DEVICES]}


class PairedDevices(DocumentStore):
    """`paired-devices.json` in memory and on disk."""

    def __init__(self, path: Path, window: WriteWindow) -> None:
        """Create the store. The file is read on first use."""
        super().__init__(path, window, FILE_MODE, shaped)

    def add(self, kind: str, now: int) -> str:
        """Pair a device. Return its token, which is never stored and never shown again."""
        token = secrets.token_urlsafe(TOKEN_BYTES)
        entry = {
            "id": secrets.token_hex(ID_BYTES),
            "kind": kind if kind in KINDS else "other",
            "paired_at": now,
            "token_sha256": digest(token),
        }

        def mutation(document: Document) -> None:
            if len(document["devices"]) >= MAX_DEVICES:
                raise TooManyDevicesError
            document["devices"].append(entry)

        self.change(mutation)
        return token

    def full(self) -> bool:
        """Tell whether MAX_DEVICES are paired, so that no other one can be added."""
        return len(self.get()["devices"]) >= MAX_DEVICES

    def find(self, token: str) -> str | None:
        """Return the id of the device this token belongs to, None if it belongs to none.

        Every entry is compared, each in constant time: how long it takes tells nothing.
        """
        wanted = digest(token).encode()
        found = None
        for entry in self.get()["devices"]:
            if hmac.compare_digest(wanted, entry["token_sha256"].encode()):
                found = entry["id"]
        return found

    def forget(self, identifier: str) -> bool:
        """Forget a device: its token stops working at once. False if there is no such device."""
        old, new = self.change(
            lambda document: {
                "devices": [entry for entry in document["devices"] if entry["id"] != identifier]
            }
        )
        return len(new["devices"]) < len(old["devices"])

    def listed(self) -> list[dict[str, Any]]:
        """Return the devices as the display shows them: id, kind, when paired. No hash."""
        return [
            {"id": entry["id"], "kind": entry["kind"], "paired_at": entry["paired_at"]}
            for entry in self.get()["devices"]
        ]

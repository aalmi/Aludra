"""What must not be readable by everyone: `secrets.json`, mode 0600.

Two sections: `wifi` (the known networks, a list of `ssid`, `password`, `hidden`,
`last_connected`, see `known_networks.py`) and `plugins` (per plugin the values of its settings
of type `secret` and of its lists with a secret address, see `plugins/hidden.py`). Nothing else
holds a secret, and neither a password nor a secret address in here is ever sent to a surface.

One more value once the network of the card's Wi-Fi file was forgotten on the device:
`card_wifi_forgotten`, the mark of that file (`card_files.wifi_mark`, no password). A file with
this mark is neither offered to wpa_supplicant nor remembered again ("forgotten stays
forgotten"). A changed file is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from . import known_networks
from .document_store import Document, DocumentStore
from .known_networks import Network
from .write_window import WriteWindow

FILE_MODE = 0o600
CARD_FORGOTTEN = "card_wifi_forgotten"


def shaped(document: Document) -> Document:
    """Return the document with its two sections in the expected types."""
    plugins = document.get("plugins")
    plugins = plugins if isinstance(plugins, dict) else {}
    result: Document = {
        "wifi": known_networks.to_document(known_networks.from_document(document.get("wifi"))),
        "plugins": {
            name: dict(values) for name, values in plugins.items() if isinstance(values, dict)
        },
    }
    mark = forgotten_card_network(document)
    if mark:
        result[CARD_FORGOTTEN] = mark
    return result


def forgotten_card_network(document: Document) -> str:
    """Return the mark of the card's Wi-Fi file whose network was forgotten, '' if none was."""
    mark = document.get(CARD_FORGOTTEN)
    return mark if isinstance(mark, str) else ""


class SecretStore(DocumentStore):
    """`secrets.json` in memory and on disk. `change` is the only way to alter it."""

    def __init__(self, path: Path, window: WriteWindow) -> None:
        """Create the store. The file is read on first use."""
        super().__init__(path, window, FILE_MODE, shaped)

    def wifi_networks(self) -> list[Network]:
        """Return the known Wi-Fi networks, most recently connected first."""
        return known_networks.from_document(self.get()["wifi"])

    def forgotten_card_network(self) -> str:
        """Return the mark of the card's Wi-Fi file whose network was forgotten, '' if none was."""
        return forgotten_card_network(self.get())

    def change_wifi_networks(
        self, change: Callable[[list[Network]], list[Network]], card_forgotten: str = ""
    ) -> None:
        """Replace the known networks by what `change` makes of them.

        `card_forgotten`: the mark of the card's Wi-Fi file whose network goes with this change,
        kept in the same write ('' keeps the mark there is).
        """

        def mutation(document: Document) -> None:
            networks = known_networks.from_document(document["wifi"])
            document["wifi"] = known_networks.to_document(change(networks))
            if card_forgotten:
                document[CARD_FORGOTTEN] = card_forgotten

        self.change(mutation)

    def of_plugin(self, identifier: str) -> dict[str, Any]:
        """Return the secret values of one plugin."""
        values: dict[str, Any] = self.get()["plugins"].get(identifier, {})
        return values

"""The Wi-Fi networks the frame knows, as phones keep them.

A network becomes known when the frame got into it (or when it was carried over from an
earlier version, from the photo card or from the builder of the image). At most `MAX_KNOWN`
are kept. The one connected to longest ago drops out. They live in `secrets.json` (the
passwords must not be readable by everyone), most recently connected first. That order is
also their priority for wpa_supplicant, so after a restart or a lost connection the frame
takes the network in reach it was in last.
"""

from __future__ import annotations

import dataclasses
import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from .network_names import ssid_bytes
from .settings import CONTROL_CHARACTERS

MAX_KNOWN = 16
SSID_MAX_BYTES = 32
PASSPHRASE_BYTES = range(8, 64)
KEY_ROUNDS, KEY_BYTES = 4096, 32


@dataclass(frozen=True)
class Network:
    """A known network. `password` '' is an open network. `last_connected` 0 is never yet."""

    ssid: str
    password: str = ""
    hidden: bool = False
    last_connected: int = 0

    def connected_at(self, moment: float) -> Network:
        """Return the same network, connected at `moment` (Unix seconds)."""
        return dataclasses.replace(self, last_connected=int(moment))


class CredentialsError(ValueError):
    """The credentials cannot be used. `reason` is 'network' or 'password'."""

    def __init__(self, reason: str) -> None:
        """Remember which part is wrong."""
        super().__init__(reason)
        self.reason = reason


def checked(ssid: str, password: str, hidden: bool = False) -> Network:
    """Return the network for credentials typed by someone. Raises CredentialsError.

    The name: 1 to 32 bytes, not only spaces. The password: none (open network) or 8 to 63
    bytes. No control characters in either, so that nothing can break the configuration of
    wpa_supplicant. The name is taken as it is: spaces at its edges belong to it, and a
    network would never be found under a name without them.
    """
    too_long = len(ssid_bytes(ssid)) > SSID_MAX_BYTES
    if not ssid.strip() or too_long or CONTROL_CHARACTERS.search(ssid + password):
        raise CredentialsError("network")
    if password and len(password.encode()) not in PASSPHRASE_BYTES:
        raise CredentialsError("password")
    return Network(ssid, password, hidden)


def usable(network: Network) -> bool:
    """Tell whether wpa_supplicant can be given the network (what `checked` would accept)."""
    try:
        checked(network.ssid, network.password)
    except CredentialsError:
        return False
    return True


def key(network: Network) -> str:
    """Return the key of a secured network as hex digits (as `wpa_passphrase` derives it).

    PBKDF2 over the name: the password itself never has to be handed to wpa_supplicant.
    """
    derived = hashlib.pbkdf2_hmac(
        "sha1", network.password.encode(), ssid_bytes(network.ssid), KEY_ROUNDS, KEY_BYTES
    )
    return derived.hex()


def _entry(value: Any) -> Network | None:
    if not isinstance(value, dict) or not isinstance(value.get("ssid"), str):
        return None
    password, hidden, moment = (
        value.get("password"),
        value.get("hidden"),
        value.get("last_connected"),
    )
    return Network(
        value["ssid"],
        password if isinstance(password, str) else "",
        hidden is True,
        moment if isinstance(moment, int) and not isinstance(moment, bool) and moment > 0 else 0,
    )


def _ordered(networks: Iterable[Network], keep: str = "") -> list[Network]:
    """Most recently connected first (stable), each name once, at most MAX_KNOWN.

    `keep` names a network that stays even if it was never connected: the one just added.
    """
    unique: dict[str, Network] = {}
    for network in networks:
        unique.setdefault(network.ssid, network)
    ordered = sorted(unique.values(), key=lambda network: -network.last_connected)
    while len(ordered) > MAX_KNOWN:
        dropped = next(n for n in reversed(ordered) if n.ssid != keep)
        ordered.remove(dropped)
    return ordered


def from_document(value: Any) -> list[Network]:
    """Return the networks of the `wifi` section of `secrets.json`. Unfit entries are left out."""
    entries = value if isinstance(value, list) else []
    return _ordered(network for network in map(_entry, entries) if network and network.ssid)


def to_document(networks: Iterable[Network]) -> list[dict[str, Any]]:
    """Return the `wifi` section of `secrets.json` for the networks."""
    return [dataclasses.asdict(network) for network in networks]


def remembered(networks: Iterable[Network], network: Network) -> list[Network]:
    """Return the networks with `network` added, or in place of the one of the same name."""
    others = [known for known in networks if known.ssid != network.ssid]
    return _ordered([network, *others], keep=network.ssid)


def forgotten(networks: Iterable[Network], ssid: str) -> list[Network]:
    """Return the networks without the one named `ssid`."""
    return [network for network in networks if network.ssid != ssid]


def find(networks: Iterable[Network], ssid: str) -> Network | None:
    """Return the network named `ssid`, or None."""
    return next((network for network in networks if network.ssid == ssid), None)


def priorities(networks: list[Network]) -> dict[str, int]:
    """Return the priority of each network for wpa_supplicant: the most recent one highest."""
    return {network.ssid: len(networks) - number for number, network in enumerate(networks)}

"""Who is asking: the display, a paired device or a stranger, judged by the headers of a request.

The display sends `Authorization: Bearer <token of the display>` and must come from the device
itself. A paired browser sends its token in a cookie (`HttpOnly`, so no script of a page can
read it, and `SameSite=Strict`, so a foreign page cannot make the browser send it).
"""

from __future__ import annotations

import hmac
import re
from dataclasses import dataclass
from email.message import Message
from pathlib import Path

from ..write_window import WriteWindow
from . import display_token
from .codes import PairingCodes
from .devices import PairedDevices
from .links import PairingLinks

COOKIE = "frame_device"
# Browsers keep a cookie at most 400 days. Every visit of the page renews it.
COOKIE_AGE_S = 400 * 24 * 3600
# The addresses the display on the device asks from.
THIS_MACHINE = ("127.0.0.1", "::1")
BEARER = "Bearer "
# A token is `secrets.token_urlsafe`: letters, digits, "-" and "_", never quoted.
TOKEN_IN_HEADER = re.compile(rf"(?:^|;)[ \t]*{COOKIE}=([A-Za-z0-9_-]+)[ \t]*(?:;|$)")

DISPLAY, DEVICE, STRANGER = "display", "device", "stranger"


@dataclass(frozen=True)
class Caller:
    """The asker of one request: DISPLAY, DEVICE (with the id of the device) or STRANGER."""

    kind: str
    device: str = ""

    @property
    def is_display(self) -> bool:
        """Tell whether the display on the device asks."""
        return self.kind == DISPLAY

    @property
    def is_paired(self) -> bool:
        """Tell whether the asker may use the API: the display or a paired device."""
        return self.kind in (DISPLAY, DEVICE)


def from_this_machine(address: str) -> bool:
    """Tell whether a request from `address` comes from the device itself, not from the network.

    The one definition for requests that arrive: who can be the display (`Pairing.identify`),
    whose connections have places kept (`server/slots.py`) and who is not counted as an address
    of the network when asking for a pairing code. Deliberately the two addresses the display
    uses and not everything that is loopback: nothing else on the device has a claim to them.
    (Which addresses lead *to* this machine when the service or a data part asks a source is
    another question, answered by `frame_kit.hosts.is_loopback`.)
    """
    return address in THIS_MACHINE


def cookie_header(token: str, age_s: int = COOKIE_AGE_S) -> tuple[str, str]:
    """Return the Set-Cookie header that hands a browser its token. Age 0 takes it away."""
    value = f"{COOKIE}={token}; Max-Age={age_s}; Path=/; HttpOnly; SameSite=Strict"
    return ("Set-Cookie", value)


def cookie_token(header: str | None) -> str:
    """Return the token in a Cookie header, '' if there is none.

    The header is the browser's whole jar for this host: other programs on the same address
    leave cookies there too, in forms a strict reader gives up on (JSON as a value, brackets
    or umlauts in a name). So only the one cookie is looked for, whatever stands around it.
    """
    found = TOKEN_IN_HEADER.search(header or "")
    return found.group(1) if found else ""


class Pairing:
    """The token of the display, the pairing code, the pairing link and the paired devices."""

    def __init__(
        self, token_file: Path, display_group: str | None, devices_file: Path, window: WriteWindow
    ) -> None:
        """Prepare the token of the display. The list of devices is read on first use."""
        self._display_token = display_token.prepare(token_file, display_group)
        self.codes = PairingCodes()
        self.links = PairingLinks()
        self.devices = PairedDevices(devices_file, window)

    def identify(self, address: str, headers: Message) -> Caller:
        """Judge who sends a request from `address` with these headers."""
        authorization = headers.get("Authorization") or ""
        if authorization.startswith(BEARER):
            offered = authorization[len(BEARER) :].strip().encode("utf-8", "replace")
            right = hmac.compare_digest(offered, self._display_token.encode())
            return Caller(DISPLAY) if right and from_this_machine(address) else Caller(STRANGER)
        token = cookie_token(headers.get("Cookie"))
        device = self.devices.find(token) if token else None
        return Caller(DEVICE, device) if device else Caller(STRANGER)

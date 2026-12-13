"""What the mock service does for pairing: the code, the devices and the link (QR code).

Part of display/tests/mock_service.py (see there). The answer for an open link is built by
the function of the service, so the code the display draws is the one a frame would show.

The key `link` of a scenario says what opening a link gives. Without it: an address with its
code, valid five minutes. `{"remaining_ms": n}`: the same, valid that long. `"no_address"`:
the answer of a frame that is in no network.
"""

from __future__ import annotations

from typing import Any

from display.tests.mock_checks import Answer, error
from service.frame_service.api_v2 import pairing_routes
from service.frame_service.pairing.links import LINK_LIFETIME_S, Opened

# An invented address and token: the mock always shows the same code.
ADDRESS = "192.168.0.42"
TOKEN = "Zr3kQ0vN8aXw" * 2  # pairs nothing
OK: Answer = (200, {"ok": True})


def _open_link(pairing: dict[str, Any], scenario: dict[str, Any]) -> Answer:
    wanted = scenario.get("link", {})
    if wanted == "no_address":
        return (200, pairing_routes.NO_ADDRESS_ANSWER)
    pairing["link"] = True
    opened = Opened(TOKEN, int(wanted.get("remaining_ms", LINK_LIFETIME_S * 1000)))
    return (200, pairing_routes.link_answer(ADDRESS, pairing_routes.HTTP_PORT, opened))


def act(
    path: str, body: dict[str, Any], pairing: dict[str, Any], scenario: dict[str, Any]
) -> Answer:
    """Carry out a POST below /api/v2/pairing/ on the section `pairing` of the state."""
    if path == "/api/v2/pairing/cancel":
        pairing["code"] = pairing["expires"] = pairing["remaining_ms"] = None
    elif path == "/api/v2/pairing/forget":
        pairing["devices"] = [entry for entry in pairing["devices"] if entry["id"] != body["id"]]
    elif path == "/api/v2/pairing/link":
        return _open_link(pairing, scenario)
    elif path == "/api/v2/pairing/link/close":
        if not pairing_routes.TOKEN_FORM.fullmatch(str(body.get("token"))):
            return error(400, "bad_request", None)
        pairing["link"] = pairing["link"] and body["token"] != TOKEN
    else:
        return error(404, "not_found", "Das gibt es hier nicht.")
    return OK

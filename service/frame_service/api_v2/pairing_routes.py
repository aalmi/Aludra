"""Routes of API version 2 for pairing.

Errors of these routes carry no sentence (`message` is null): the surfaces choose it by
`code` in their language (docs/translations.md).
"""

from __future__ import annotations

import ipaddress
import math
import re
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from frame_kit import qr

from ..pairing.callers import DEVICE, cookie_header, cookie_token, from_this_machine
from ..pairing.codes import ACCEPTED, CODE_DIGITS, LOCKED, NO_CODE, NO_ROOM
from ..pairing.devices import TooManyDevicesError, kind_of
from ..pairing.links import NO_LINK, Opened
from ..server.http import DISPLAY, PUBLIC, Request, Route, route
from ..system.screen import OFF, ON, is_night

if TYPE_CHECKING:
    from ..app import App

CODE_FORM = re.compile(rf"[0-9]{{{CODE_DIGITS}}}")
# A token of a pairing link is `secrets.token_urlsafe`: letters, digits, "-" and "_".
TOKEN_FORM = re.compile(r"[A-Za-z0-9_-]{16,64}")
USER_AGENT_MAX = 300
HTTP_PORT = 80
# The address a test service is reached at when its machine names none in a network.
TEST_ADDRESS = "127.0.0.1"
# What the display gets when the frame has no address a phone could open.
NO_ADDRESS_ANSWER: dict[str, Any] = {"url": None, "token": None, "qr": None, "remaining_ms": None}


def _network_address(request: Request) -> str | None:
    """Return the address a request came from in the network, None for this machine itself."""
    address = request.client_address[0]
    return None if from_this_machine(address) else address


def get_pairing(request: Request) -> None:
    """GET /api/v2/pairing: whether this browser is paired. Renews the cookie of one that is.

    Also the language of the frame: the page asks for a code in it before it may see the state.
    """
    caller = request.caller
    headers: tuple[tuple[str, str], ...] = ()
    if caller.kind == DEVICE:
        # The browser keeps the cookie 400 days at most: every visit starts them anew.
        headers = (cookie_header(cookie_token(request.headers.get("Cookie"))),)
    language = request.app.settings.core()["language"]
    request.send_json({"paired": caller.is_paired, "language": language}, headers=headers)


def post_pairing_start(request: Request, _body: dict[str, Any]) -> None:
    """POST /api/v2/pairing/start: show a code and say for how long, 429 while there is none."""
    app = request.app
    started = app.pairing.codes.start(_network_address(request))
    if started.wait_s:
        retry = math.ceil(started.wait_s)
        request.send_error_json(429, "pairing_paused", None, retry_after_s=retry)
        return
    if started.locked_ms:  # the code shown is of no use to this address: no "a code is shown"
        request.send_error_json(429, "too_many_tries", None, remaining_ms=started.locked_ms)
        return
    if started.new:  # asked again for the code shown: the screen was woken for it already
        # Not out of the night rest: the code shows after a tap.
        mode = app.screen.wake_outside_night()
        app.state.touch()
    else:
        mode = app.screen.mode()
    # How long the code is valid still: the page counts down with it. Says nothing about the
    # code itself. That a code is shown anyone can learn from a try.
    shown = app.pairing.codes.shown()
    answer = {"ok": True, "remaining_ms": shown.remaining_ms if shown else None}
    request.send_json(answer | _screen_answer(mode, app.settings.core()))


def _screen_answer(mode: str, core: Mapping[str, Any]) -> dict[str, Any]:
    """Return whether the code can be read on the screen now, and if not, why not."""
    if mode == ON:
        return {"screen_woken": True, "screen_reason": None}
    if mode == OFF:  # only the power button switches it on
        return {"screen_woken": False, "screen_reason": "switched_off"}
    # Resting: a tap shows the code. In the night rest, or put to rest with `sleep` by day.
    return {"screen_woken": False, "screen_reason": "quiet_time" if is_night(core) else "resting"}


def post_pairing(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/pairing: `{"code": "123456"}` or `{"token": ...}` pairs this browser.

    The code is the one the frame shows to a phone that asked (typed there), the token the
    one of the QR code the owner opened on the frame (sent by the page that was scanned).
    """
    pairing = request.app.pairing
    if "token" in body:
        _pair_by_link(request, body)
        return
    code = body.get("code")
    if not isinstance(code, str) or not CODE_FORM.fullmatch(code):
        request.send_error_json(400, "bad_request", None)
        return
    # Asked before the code is used up: with all places taken it stays valid.
    room = lambda: not pairing.devices.full()  # noqa: E731 - one question, asked under the lock
    verdict = pairing.codes.attempt(code, _network_address(request), room)
    if verdict.outcome == NO_CODE:
        request.send_error_json(403, "no_code", None)
        return
    if verdict.outcome == NO_ROOM:
        request.send_error_json(403, "too_many_devices", None)
        return
    if verdict.outcome == LOCKED:
        request.send_error_json(429, "too_many_tries", None, remaining_ms=verdict.remaining_ms)
        return
    if verdict.outcome != ACCEPTED:
        request.send_error_json(403, "wrong_code", None, tries_left=verdict.tries_left)
        return
    _add_device(request)


def _add_device(request: Request) -> None:
    """Pair the browser that proved itself: list it and hand it its cookie."""
    user_agent = (request.headers.get("User-Agent") or "")[:USER_AGENT_MAX]
    try:
        token = request.app.pairing.devices.add(kind_of(user_agent), int(time.time()))
    except TooManyDevicesError:
        request.send_error_json(403, "too_many_devices", None)
        return
    request.app.state.touch()
    request.send_json({"paired": True}, headers=(cookie_header(token),))


def _pair_by_link(request: Request, body: dict[str, Any]) -> None:
    """Pair the browser that sends the token of the QR code on the frame.

    A browser that is paired already uses the link up as well, so the frame closes its code,
    but stays the device it is: it gets its cookie anew and no second entry in the list.
    """
    pairing = request.app.pairing
    token = body.get("token")
    if "code" in body or not isinstance(token, str) or not TOKEN_FORM.fullmatch(token):
        request.send_error_json(400, "bad_request", None)
        return
    known = request.caller.kind == DEVICE
    # Asked before the link is used up: with all places taken it stays valid.
    room = lambda: known or not pairing.devices.full()  # noqa: E731 - asked under the lock
    outcome = pairing.links.redeem(token, room)
    if outcome == NO_LINK:
        request.send_error_json(403, "no_link", None)
    elif outcome == NO_ROOM:
        request.send_error_json(403, "too_many_devices", None)
    elif known:
        headers = (cookie_header(cookie_token(request.headers.get("Cookie"))),)
        request.send_json({"paired": True}, headers=headers)
    else:
        _add_device(request)


def own_address(app: App) -> str:
    """Return the IPv4 address a phone in the network reaches the frame at, '' without one.

    The one the settings show (`device.wifi.address`): that of the Wi-Fi interface if it has
    one, otherwise that of another interface.
    """
    address = app.status.get().address
    try:
        usable = isinstance(ipaddress.ip_address(address), ipaddress.IPv4Address)
    except ValueError:
        usable = False
    if usable:
        return address
    return TEST_ADDRESS if app.paths.test else ""


def link_url(address: str, port: int, token: str) -> str:
    """Return what the QR code says: the page of the frame, the token behind the `#`.

    A browser sends what follows the `#` to nobody: not in the request for the page (so it
    reaches no log and no proxy) and not as `Referer`. The page reads it and sends it itself.
    """
    host = address if port == HTTP_PORT else f"{address}:{port}"
    return f"http://{host}/#pair={token}"


def post_pairing_link(request: Request, _body: dict[str, Any]) -> None:
    """POST /api/v2/pairing/link: the display opens a link and gets the QR code to show.

    Without an address in the network there is nothing a phone could open: no link is opened,
    and every value of the answer is null.
    """
    app = request.app
    address = own_address(app)
    if not address:
        request.send_json(NO_ADDRESS_ANSWER)
        return
    request.send_json(link_answer(address, app.paths.port, app.pairing.links.open()))


def link_answer(address: str, port: int, opened: Opened) -> dict[str, Any]:
    """Return what the display gets for an open link: address, token, QR code, time left."""
    url = link_url(address, port, opened.token)
    rows = qr.encode(url.encode("ascii")).rows
    drawn = {"size": len(rows), "rows": rows}
    return {"url": url, "token": opened.token, "qr": drawn, "remaining_ms": opened.remaining_ms}


def post_pairing_link_close(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/pairing/link/close: `{"token": ...}`. The display left the QR code."""
    token = body.get("token")
    if not isinstance(token, str) or not TOKEN_FORM.fullmatch(token):
        request.send_error_json(400, "bad_request", None)
        return
    request.app.pairing.links.close(token)
    request.send_json({"ok": True})


def post_pairing_cancel(request: Request, _body: dict[str, Any]) -> None:
    """POST /api/v2/pairing/cancel: the display closes the code. It stops working at once."""
    request.app.pairing.codes.cancel()
    request.send_json({"ok": True})


def post_pairing_forget(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/pairing/forget: `{"id": ...}`. That device must pair again."""
    identifier = body.get("id")
    if not isinstance(identifier, str) or not request.app.pairing.devices.forget(identifier):
        request.send_error_json(404, "unknown_device", None)
        return
    request.app.events.end_streams_of(identifier)
    request.app.state.touch()
    request.send_json({"ok": True})


ROUTES: list[Route] = [
    route("GET", r"/api/v2/pairing", get_pairing, access=PUBLIC),
    route("POST", r"/api/v2/pairing/start", post_pairing_start, json=True, access=PUBLIC),
    route("POST", r"/api/v2/pairing", post_pairing, json=True, access=PUBLIC),
    route("POST", r"/api/v2/pairing/cancel", post_pairing_cancel, json=True, access=DISPLAY),
    route("POST", r"/api/v2/pairing/link", post_pairing_link, json=True, access=DISPLAY),
    route(
        "POST", r"/api/v2/pairing/link/close", post_pairing_link_close, json=True, access=DISPLAY
    ),
    route("POST", r"/api/v2/pairing/forget", post_pairing_forget, json=True, access=DISPLAY),
]

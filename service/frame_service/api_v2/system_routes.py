"""Routes of API version 2 for Wi-Fi, the clock and the time zone."""

from __future__ import annotations

from typing import Any

from ..known_networks import CredentialsError
from ..server.http import Request, Route, route
from ..system import time_zone
from ..system.clock import ClockNotSetError
from ..system.wifi import UnknownNetworkError, Wpa3OnlyError
from .state import signal_percent

NO_NETWORK = "Bitte ein Netzwerk wählen."
BAD_PASSWORD = "Das Passwort muss 8 bis 63 Zeichen lang sein."  # noqa: S105 - a sentence, not a password
UNKNOWN_NETWORK = "Dieses Netz ist nicht gespeichert. Bitte das Passwort eingeben."
WPA3_ONLY = (
    "Dieses Netz verlangt WPA3, Aludra kann nur WPA2. Bitte im Router „WPA2/WPA3“ einstellen."
)
BAD_TIME = "Diese Uhrzeit ist ungültig."


def get_wifi_networks(request: Request) -> None:
    """GET /api/v2/wifi/networks: scan and list the networks in reach (takes some seconds)."""
    known = {network.ssid for network in request.app.wifi.known()}
    networks = [
        {
            "ssid": found["ssid"],
            "signal": signal_percent(int(str(found["signal_dbm"]))),
            "secured": found["secured"],
            "known": found["ssid"] in known,
        }
        for found in request.app.wifi.scan()
    ]
    request.send_json({"networks": networks})


def _done(request: Request) -> None:
    request.app.status.forget()
    request.app.state.touch()
    request.send_json({"ok": True})


def _refuse(request: Request, error: Exception) -> None:
    if isinstance(error, UnknownNetworkError):
        request.send_error_json(400, "unknown_network", UNKNOWN_NETWORK)
    elif isinstance(error, Wpa3OnlyError):
        request.send_error_json(400, "wpa3_only", WPA3_ONLY)
    elif isinstance(error, CredentialsError) and error.reason == "password":
        request.send_error_json(400, "invalid_password", BAD_PASSWORD)
    else:
        request.send_error_json(400, "invalid_network", NO_NETWORK)


def post_wifi(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/wifi: connect to a network. Without `password` to a known one."""
    try:
        request.app.wifi.connect(body.get("ssid"), body.get("password"), body.get("hidden"))
    except (CredentialsError, UnknownNetworkError, Wpa3OnlyError) as error:
        _refuse(request, error)
        return
    _done(request)


def post_wifi_forget(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/wifi/forget: forget the known network named `ssid`."""
    try:
        request.app.wifi.forget(body.get("ssid"))
    except (CredentialsError, UnknownNetworkError) as error:
        _refuse(request, error)
        return
    _done(request)


def post_clock(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/clock: set the clock by hand, `{"local": "YYYY-MM-DDTHH:MM"}`."""
    local = body.get("local")
    try:
        accepted = isinstance(local, str) and request.app.clock.set_local_time(local)
    except ClockNotSetError:
        request.send_error_json(500, "clock_not_set", None)
        return
    if not accepted:
        request.send_error_json(400, "invalid_time", BAD_TIME)
        return
    request.app.status.forget()
    request.app.state.clock_was_set()
    request.send_json({"ok": True})


def get_time_zones(request: Request) -> None:
    """GET /api/v2/time-zones: the zones that can be chosen (`time_zone` of the settings)."""
    request.send_json({"zones": list(time_zone.zones())})


ROUTES: list[Route] = [
    route("GET", r"/api/v2/wifi/networks", get_wifi_networks),
    route("POST", r"/api/v2/wifi", post_wifi, json=True),
    route("POST", r"/api/v2/wifi/forget", post_wifi_forget, json=True),
    route("POST", r"/api/v2/clock", post_clock, json=True),
    route("GET", r"/api/v2/time-zones", get_time_zones),
]

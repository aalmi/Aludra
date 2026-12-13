"""What the mock service answers about Wi-Fi: networks in reach, connecting, forgetting.

Part of display/tests/mock_service.py, contract docs/architecture.md. Everything is invented.
"""

from __future__ import annotations

import time
from typing import Any

from display.tests import mock_checks

Answer = tuple[int, Any]
OK: Answer = (200, {"ok": True})
# A password the mock never connects with.
WRONG_PASSWORD = "falsches-passwort"  # noqa: S105 - invented, for the test of a failed connection
NETWORKS = [
    {"ssid": "Lakeview", "signal": 84, "secured": True},
    {"ssid": "Gastnetz", "signal": 96, "secured": True},
    {"ssid": "Werkstatt", "signal": 72, "secured": True},
    {"ssid": "Leseecke", "signal": 58, "secured": False},
    {"ssid": "Gartenhaus", "signal": 34, "secured": True},
]


def networks(scenario: dict[str, Any], wifi: dict[str, Any]) -> Answer:
    """Answer GET /api/v2/wifi/networks after the scan time of the scenario."""
    time.sleep(float(scenario.get("scan_s", 0)))
    return 200, {"networks": in_reach(scenario.get("networks", NETWORKS), wifi)}


def in_reach(found: list[dict[str, Any]], wifi: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the networks of a search, each saying whether the frame knows it."""
    names = {network["ssid"] for network in wifi.get("known", [])}
    return [{**network, "known": network["ssid"] in names} for network in found]


def _join(wifi: dict[str, Any], ssid: str | None, secured: bool) -> None:
    """The frame is in `ssid` now (None: in none). A network it gets into becomes known first."""
    known = [network for network in wifi.get("known", []) if network["ssid"] != ssid]
    if ssid is not None:
        entry = {"ssid": ssid, "secured": secured, "hidden": False, "last_connected": 1795600000}
        known.insert(0, entry)
    signal = next((n["signal"] for n in NETWORKS if n["ssid"] == ssid), 50)
    wifi.update(
        ssid=ssid,
        connected=ssid is not None,
        signal=signal if ssid is not None else None,
        address="192.168.0.42" if ssid is not None else None,
        known=[{**network, "current": network["ssid"] == ssid} for network in known],
    )


def connect(wifi: dict[str, Any], body: dict[str, Any]) -> Answer:
    """Carry out a POST /api/v2/wifi: a wrong password changes nothing, as on the device."""
    ssid, password = body.get("ssid"), body.get("password")
    stored = next((n for n in wifi.get("known", []) if n["ssid"] == ssid), None)
    refusal = mock_checks.wifi(body, [network["ssid"] for network in wifi.get("known", [])])
    if refusal is not None:
        return refusal
    if password != WRONG_PASSWORD:
        _join(wifi, ssid, stored["secured"] if stored else bool(password))
    return OK


def forget(wifi: dict[str, Any], body: dict[str, Any]) -> Answer:
    """Carry out a POST /api/v2/wifi/forget: in use, the frame takes the next known network."""
    refusal = mock_checks.forget_wifi(body, [network["ssid"] for network in wifi.get("known", [])])
    if refusal is not None:
        return refusal
    left = [network for network in wifi.get("known", []) if network["ssid"] != body.get("ssid")]
    wifi["known"] = left
    if wifi.get("ssid") == body.get("ssid"):
        _join(wifi, left[0]["ssid"] if left else None, bool(left and left[0]["secured"]))
    return OK

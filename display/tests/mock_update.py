"""The updates in the mock service: `device.update` and its actions.

The example is a sealed system on version 1.3 that looked into its channel an hour ago and is up
to date. A scenario changes `device.update` like any other part of the state. The actions change
it as the service would. The restart of "now" is left out.
"""

from __future__ import annotations

from typing import Any

from display.tests import mock_checks

NOW = 1782288576  # as mock_base.NOW
BASE: dict[str, Any] = {
    "installable": True, "version": "1.3", "automatic": "install", "channel": "stable",
    "busy": None, "check": {"result": "up_to_date", "version": "1.3", "security": False,
                            "source": "network", "at": NOW - 3600},
    "waiting": None, "available": None, "last": None, "card": None, "own": None,
    "question": None, "hint": None, "channel_shown": False,
}  # fmt: skip
ACTIONS = ("look", "card", "tonight", "now", "later", "hint_seen", "show_channel")
UNAVAILABLE = (
    "Auf diesem Gerät gibt es noch keine Softwareupdates. Es wird per USB-Stick aktualisiert."
)


def _choose(update: dict[str, Any], moment: str) -> None:
    """Keep the choice for the version that waits or is offered. It answers the question."""
    update["question"] = None
    if update.get("waiting"):
        update["waiting"]["when"] = moment


def act(path: str, body: dict[str, Any], device: dict[str, Any]) -> tuple[int, Any]:
    """Carry out POST /api/v2/update and /api/v2/update/settings on `device.update`."""
    update = device.setdefault("update", dict(BASE))
    if not update.get("installable"):
        return mock_checks.error(422, "update_unavailable", UNAVAILABLE)
    if path == "/api/v2/update/settings":
        update.update({key: body[key] for key in ("automatic", "channel") if key in body})
        update["channel_shown"] = update.get("channel_shown") or update.get("channel") == "beta"
        return 200, {"ok": True}
    action = body.get("action")
    if action not in ACTIONS:
        return mock_checks.error(400, "unknown_action", "Diese Aktion kennt Aludra nicht.")
    if action == "look":
        update["check"] = {**(update.get("check") or {}), "result": "up_to_date", "at": NOW}
    elif action == "card":
        update["card"] = {**(update.get("card") or {}), "result": "waiting"}
    elif action == "hint_seen":
        if (update.get("hint") or {}).get("kind") in ("updated", "fell_back"):
            update["hint"] = None
    elif action == "show_channel":
        update["channel_shown"] = True
    else:
        _choose(update, str(action))
    return 200, {"ok": True}

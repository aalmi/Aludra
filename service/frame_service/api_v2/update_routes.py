"""Routes of API version 2 for the updates.

Every surface that may change the settings may do this: the display on the device and the
paired phones and computers (the choice is offered on the frame
and on the phone page). What the developer option adds (own certificates, an own address of the
channels) is set by hand on the data area and only shown here: a paired phone must not make the
frame trust another signer. The choice of the channel is revealed on the frame alone (seven taps
on the version), then both surfaces show it.
"""

from __future__ import annotations

from typing import Any

from ..server.http import LOCAL_ONLY, Request, Route, route
from ..system import update_files as names
from ..system.update_actions import UpdateRefusedError

# Not 409: the native display (XMLHttpRequest of Qt) gets no body of an answer 409 or 410.
UNPROCESSABLE = 422
UNKNOWN_ACTION = "Diese Aktion kennt Aludra nicht."
INVALID = "Diese Angabe passt nicht."


def post_update(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/update: `{"action": ...}`."""
    actions = request.app.update_actions
    action = str(body.get("action"))
    simple = {"look": actions.look, "card": actions.from_card, "hint_seen": actions.hint_seen}
    if action == "show_channel" and not request.caller.is_display:
        request.send_error_json(403, "local_only", LOCAL_ONLY)
        return
    try:
        if action in simple:
            simple[action]()
        elif action == "show_channel":
            actions.show_channel()
        elif action in names.WHEN:
            actions.choose(action)
        else:
            request.send_error_json(400, "unknown_action", UNKNOWN_ACTION)
            return
    except UpdateRefusedError as refused:
        request.app.state.touch()  # "now" without power has chosen the night instead
        request.send_error_json(UNPROCESSABLE, refused.code, refused.message, **refused.values)
        return
    request.app.state.touch()
    request.send_json({"ok": True})


def post_update_settings(request: Request, body: dict[str, Any]) -> None:
    """POST /api/v2/update/settings: `{"automatic", "channel"}`, either may be left out."""
    unknown = sorted(set(body) - {"automatic", "channel"})
    if unknown:
        request.send_error_json(
            400, "invalid_setting", f"{INVALID} ({unknown[0][:40]})", key=unknown[0][:40]
        )
        return
    try:
        request.app.update_actions.settings(body.get("channel"), body.get("automatic"))
    except UpdateRefusedError as refused:
        request.send_error_json(UNPROCESSABLE, refused.code, refused.message, **refused.values)
        return
    except ValueError:
        request.send_error_json(400, "invalid_setting", INVALID)
        return
    request.app.state.touch()
    request.send_json({"ok": True})


ROUTES: list[Route] = [
    route("POST", r"/api/v2/update", post_update, json=True),
    route("POST", r"/api/v2/update/settings", post_update_settings, json=True),
]

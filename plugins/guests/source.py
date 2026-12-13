"""Data part of the plugin `guests`: the QR code that lets a phone join the guest Wi-Fi.

It asks nobody and only calculates, and only when a setting changes. The code is the password
in readable form: plugin.json says so under `reveals`, and the service then gives `data` to
the display on the device alone. Nothing here is printed, so nothing reaches the log.
"""

from __future__ import annotations

from typing import Any

from frame_kit import qr

from . import wifi

# What keeps the code from being made, as keys of `messages` in plugin.json: the service shows
# the sentence to it in the language of the frame.
SETUP_NAME = "name"
SETUP_NAME_LENGTH = "name_length"
SETUP_PASSWORD = "password"  # noqa: S105 - a key of a sentence, not a password
SETUP_PASSWORD_FORM = "password_form"  # noqa: S105 - a key of a sentence, not a password
SETUP_TOO_LONG = "too_long"


def fetch(request: dict[str, Any]) -> dict[str, Any]:
    """Return the code for the network of the settings, or the key of what is missing."""
    settings = request["settings"]
    name = _text(settings.get("ssid"))
    secured = settings.get("security") != wifi.OPEN
    password = _text(settings.get("password")) if secured else None
    missing = _missing(name, password)
    if missing:
        return {"setup": missing}
    hidden = settings.get("hidden") is True
    try:
        code = qr.encode(wifi.text(name, password, hidden).encode("utf-8"))
    except ValueError:
        # Cannot happen within the limits checked above. Said in words all the same.
        return {"setup": SETUP_TOO_LONG}
    shown = password if settings.get("show_password") is True else None
    network = {
        "ssid": name,
        "security": wifi.SECURED if secured else wifi.OPEN,
        "hidden": hidden,
        "password": shown,
    }
    drawn = {
        "version": code.version,
        "level": code.level,
        "size": len(code.rows),
        "rows": code.rows,
    }
    tricky = wifi.is_tricky(name) or (password is not None and wifi.is_tricky(password))
    return {"data": {"wifi": network, "qr": drawn, "tricky": tricky}}


def _text(value: Any) -> str:
    # The service has checked the settings. A data part started by hand may be given anything.
    return value if isinstance(value, str) else ""


def _missing(name: str, password: str | None) -> str:
    """Return the key of what keeps the code from being made, "" if nothing does."""
    if not name:
        return SETUP_NAME
    if len(name.encode("utf-8")) > wifi.MAX_NAME_BYTES:
        return SETUP_NAME_LENGTH
    if password == "":
        return SETUP_PASSWORD
    if password is not None and not wifi.PASSWORD.fullmatch(password):
        return SETUP_PASSWORD_FORM
    return ""

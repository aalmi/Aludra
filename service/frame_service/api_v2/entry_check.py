"""POST /api/v2/plugins/<id>/check: the check of a new entry of a list before it is stored.

A list with `check` (the own feeds of the news) holds addresses the frame fetches itself. The
surface sends a new or changed entry here first. The data part fetches it once as a trial and
answers with the entry (completed, a name it found), or with the sentence why it cannot be
used. Only then does the surface store the list with POST /api/v2/plugins/<id>.
"""

from __future__ import annotations

from typing import Any

from .. import journal
from ..plugins import addresses
from ..plugins.errors import EntryRefusedError, SearchBusyError, SearchError, UnknownPluginError
from ..plugins.values import InvalidValueError
from ..server.http import Request, Route, route

UNPROCESSABLE = 422
INVALID = "Diese Angabe passt nicht."
UNKNOWN_PLUGIN = "Dieses Widget gibt es nicht."
CHECK_DOWN = "Die Adresse ließ sich gerade nicht prüfen."
KEY_MAX = 40
# Why an address is refused, as the code of the answer: the surfaces show their own sentence.
ADDRESS_CODES = {
    addresses.NOT_HTTPS: ("address_not_https", "Die Adresse muss mit https:// beginnen."),
    addresses.NOT_ALLOWED: ("address_not_allowed", "Diese Adresse darf Aludra nicht abrufen."),
    addresses.DUPLICATE: ("address_duplicate", "Diese Adresse steht schon in der Liste."),
}


def send_invalid(request: Request, error: InvalidValueError) -> None:
    """Answer 400 for a value that does not fit, with the code of a refused address if it is one."""
    code, message = ADDRESS_CODES.get(error.reason or "", ("invalid_setting", INVALID))
    request.send_error_json(400, code, f"{message} ({error.key})", key=error.key)


def post_entry_check(request: Request, identifier: str, body: dict[str, Any]) -> None:
    """POST /api/v2/plugins/<id>/check `{"key": ..., "entry": {...}}`: answers `{"entry": ...}`."""
    key = body.get("key")
    if set(body) != {"key", "entry"} or not isinstance(key, str) or len(key) > KEY_MAX:
        request.send_error_json(400, "invalid_setting", INVALID, key="check")
        return
    try:
        entry = request.app.plugins.check(identifier, key, body["entry"])
    except UnknownPluginError:
        request.send_error_json(404, "unknown_plugin", UNKNOWN_PLUGIN)
    except InvalidValueError as error:
        send_invalid(request, error)
    except SearchBusyError:
        request.send_error_json(503, "busy", None)
    except EntryRefusedError as error:
        manifest = request.app.plugins.view(identifier).entry.manifest
        language = request.app.settings.core()["language"]
        sentence = manifest.sentence(error.setup or "", language) if manifest else error.setup
        request.send_error_json(UNPROCESSABLE, "entry_refused", sentence)
    except SearchError as error:
        journal.note(f"check of plugin {identifier}", error)
        request.send_error_json(502, "check_unavailable", CHECK_DOWN)
    else:
        request.send_json({"entry": entry})


ID = r"([a-z][a-z0-9_]{1,30})"
ROUTES: list[Route] = [
    route("POST", rf"/api/v2/plugins/{ID}/check", post_entry_check, json=True),
]

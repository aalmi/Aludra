"""The statuses of error answers: only those whose sentence reaches every surface.

The native display reads answers with the XMLHttpRequest of Qt, which hands out no body for
the statuses 409 and 410. A sentence sent with one of them would never be shown. The display
checks that the body arrives for each status listed here (display/tests/logic,
tst_settings_sheet.qml). This test checks that the service uses no other.
"""

from __future__ import annotations

import re
import unittest

from tests.lib.paths import REPO

ERROR_CALL = re.compile(r"(?:send_error_json|reject)\(\s*([A-Z_]+|\d{3})\s*,")
# Also in the list of the display test. Whoever adds one here adds it there.
READABLE = {"400", "403", "404", "411", "413", "415", "422", "500", "502", "503", "507"}
# Never sent to the display: 401 goes to whoever lacks a valid token (the display always has
# one, and if the service was started anew with another, the network layer of the display reads it
# again, src/display_token.cpp), 429 only to POST /api/v2/pairing/start, which the phone sends.
NOT_FOR_THE_DISPLAY = {"401", "429"}
NAMED = {"UNPROCESSABLE": "422"}


class ErrorStatusTest(unittest.TestCase):
    """Every error the service sends has a status the display can read the sentence of."""

    def test_only_readable_statuses_are_used(self) -> None:
        used: dict[str, str] = {}
        for path in sorted((REPO / "service/frame_service").rglob("*.py")):
            for found in ERROR_CALL.findall(path.read_text(encoding="utf-8")):
                used.setdefault(NAMED.get(found, found), path.name)
        self.assertGreaterEqual(len(used), 8, used)
        allowed = READABLE | NOT_FOR_THE_DISPLAY
        unreadable = {status: name for status, name in used.items() if status not in allowed}
        self.assertEqual(unreadable, {})

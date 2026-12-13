"""Base class for tests that talk to the running service through its API."""

from __future__ import annotations

import json
import time
from typing import Any

from tests.lib.fixtures import CONFIGURATION
from tests.lib.service_case import ServiceCase

NOT_MODIFIED = 304


class ApiCase(ServiceCase):
    """A running service, with short ways to its state and to what it stored."""

    def state(self) -> dict[str, Any]:
        """Return the state."""
        status, state, _ = self.get("/api/v2/state")
        self.assertEqual(status, 200)
        result: dict[str, Any] = state
        return result

    def two_states(self, pause: float = 0.01) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return two states read one after the other, with nothing but the clock between them.

        Free space of the disk and plugin data still being fetched move the state on their
        own, and then its revision rises rightly. A pair in which something shown differs
        says nothing about the revision: read again (a few times).
        """
        for _ in range(10):
            first = self.state()
            time.sleep(pause)
            second = self.state()
            if _shown(first) == _shown(second):
                return first, second
        raise AssertionError("the state did not hold still for two readings")

    def quiet_revision(self) -> str:
        """Return a revision that the service still has after it was asked for it.

        `?since=` of a revision read just before answers 304 only if nothing moved by itself
        in between (free space of the disk, plugin data arriving): read again until it does.
        """
        for _ in range(10):
            revision = str(self.state()["revision"])
            if self.get(f"/api/v2/state?since={revision}")[0] == NOT_MODIFIED:
                return revision
        raise AssertionError("the revision did not hold still for two requests")

    def plugin(self, identifier: str) -> dict[str, Any]:
        """Return one plugin of the state."""
        found: dict[str, Any] = next(p for p in self.state()["plugins"] if p["id"] == identifier)
        return found

    def raw_get(self, path: str) -> tuple[int, dict[str, str], bytes]:
        """GET with access to headers and the raw body."""
        return self.client.request("GET", path)

    def _stored(self, name: str) -> dict[str, Any]:
        content: dict[str, Any] = json.loads(
            (self.stack.data_dir / CONFIGURATION / name).read_text(encoding="utf-8")
        )
        return content

    def stored_settings(self) -> dict[str, Any]:
        """Return the content of settings.json."""
        return self._stored("settings.json")

    def stored_secrets(self) -> dict[str, Any]:
        """Return the content of secrets.json."""
        return self._stored("secrets.json")


def _shown(state: dict[str, Any]) -> dict[str, Any]:
    """Return the state without what the clock alone changes (`revision` stays out as well)."""
    pairing = state["pairing"] and {
        k: v for k, v in state["pairing"].items() if k != "remaining_ms"
    }
    return {**state, "revision": None, "time": None, "pairing": pairing}

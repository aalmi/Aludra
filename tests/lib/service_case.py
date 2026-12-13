"""Base class for tests that talk to a running service."""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

from tests.lib.checks import CheckCase
from tests.lib.client import Client
from tests.lib.stack import ServiceStack


class ServiceCase(CheckCase):
    """Starts one service with mock sources for all tests of the class.

    Subclasses may set `settings` (core settings that differ from the default ones), `environment`
    (extra ALUDRA_* variables) and `broken` (sources that fail from the start), and override
    `prepare` to add to the data directory before the service starts.
    """

    settings: ClassVar[dict[str, Any]] = {}
    environment: ClassVar[dict[str, str]] = {}
    broken: ClassVar[list[str]] = []
    wait_for_sources: ClassVar[bool] = True
    stack: ClassVar[ServiceStack]
    client: ClassVar[Client]

    @classmethod
    def setUpClass(cls) -> None:
        """Start the stack. It is stopped and checked when the class is done."""
        cls.stack = ServiceStack(
            cls.settings, cls.environment, cls.broken, cls.wait_for_sources, cls.prepare
        )
        cls.addClassCleanup(cls._stop)
        cls.client = cls.stack.client

    @classmethod
    def prepare(cls, data_dir: Path) -> None:
        """Add to the data directory (`etc/`, `data/`, `card/`) before the service starts."""

    @classmethod
    def _stop(cls) -> None:
        log, blocked = cls.stack.log(), cls.stack.blocked_requests()
        cls.stack.close()
        if blocked:
            raise AssertionError(f"the service tried to reach the internet: {blocked}")
        if "Traceback" in log:
            raise AssertionError(f"the service reported an unexpected error:\n{log}")

    def get(self, path: str) -> tuple[int, Any, str]:
        """GET a path of the service. See Client.get."""
        return self.client.get(path)

    def post(self, path: str, payload: Any) -> tuple[int, Any]:
        """POST JSON the way the page does (with its own origin). See Client.post."""
        return self.client.post(path, payload, {"Origin": f"http://{self.client.authority}"})

"""Runs the service under test with mock sources in a fresh temporary data directory."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from types import TracebackType
from typing import Any, Callable

from tests.lib import fixtures
from tests.lib.client import Client
from tests.lib.mock_sources import MockSources
from tests.lib.paths import FONTS, REPO
from tests.lib.waiting import wait_until

TIME_ZONE = "Europe/Berlin"
START_ATTEMPTS = 4
SOURCES = ("weather", "news", "waste", "sky")


def free_port() -> int:
    """Return a TCP port that is free right now."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


def stop_process(process: subprocess.Popen[Any]) -> None:
    """Terminate a child process, killing it when it does not exit within five seconds."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


class ServiceStack:
    """Mock sources, a temporary data directory and the service process.

    Use as a context manager or call `close()`. Both stop the processes and delete the data.
    """

    def __init__(
        self,
        settings: dict[str, Any] | None = None,
        environment: dict[str, str] | None = None,
        broken: list[str] | None = None,
        wait_for_sources: bool = True,
        prepare: Callable[[Path], None] | None = None,
    ) -> None:
        """Start everything and wait until the service answers.

        `prepare(data_dir)` may add to the data directory before the service starts.
        """
        self.data_dir = Path(tempfile.mkdtemp(prefix="aludra-test-", dir=fixtures.temp_root()))
        self.log_path = self.data_dir / "service.log"
        self.mock = MockSources()
        self.mock.broken = list(broken or [])
        self.process: subprocess.Popen[bytes] | None = None
        try:
            fixtures.write_data_dir(self.data_dir, settings)
            if prepare:
                prepare(self.data_dir)
            self._start_on_free_port(environment or {}, SOURCES if wait_for_sources else ())
        except BaseException:
            self.close()
            raise

    def _start_on_free_port(self, extra: dict[str, str], sources: tuple[str, ...]) -> None:
        """Start the service and wait for it, taking another port when a parallel test took it.

        A port that was free a moment ago can be taken by another test before the service binds.
        """
        for attempt in range(START_ATTEMPTS):
            self.port = free_port()
            self.client = Client(self.port, self.data_dir / "run/aludra/display-token")
            self._start(extra)
            try:
                self._wait_ready(sources)
                return
            except RuntimeError as problem:
                if attempt == START_ATTEMPTS - 1 or "Address already in use" not in str(problem):
                    raise
                stop_process(self.process)  # type: ignore[arg-type]

    def _start(self, extra: dict[str, str]) -> None:
        environment = {
            **os.environ,
            **self.mock.environment(),
            "TZ": TIME_ZONE,
            "ALUDRA_TEST": str(self.data_dir),
            "ALUDRA_PORT": str(self.port),
            "ALUDRA_FONTS": str(FONTS),
            "ALUDRA_TEST_BLOCKED_LOG": str(self.data_dir / "blocked-network.log"),
            **extra,
        }
        with self.log_path.open("wb") as log:
            self.process = subprocess.Popen(
                [sys.executable, "-B", "-m", "tests.lib.service_launcher"],
                cwd=REPO,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
            )

    def _answers(self) -> dict[str, Any] | None:
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError("The service exited during start:\n" + self.log())
        try:
            return self.client.state()
        except OSError:
            return None

    def _wait_ready(self, sources: tuple[str, ...]) -> None:
        if not wait_until(self._answers, timeout=30):
            raise RuntimeError("The service did not answer within 30 s:\n" + self.log())
        if not wait_until(lambda: self._loaded(sources), timeout=30):
            raise RuntimeError("The service did not load its sources within 30 s:\n" + self.log())

    def _loaded(self, sources: tuple[str, ...]) -> bool:
        """Tell whether each of these plugins has data."""
        plugins = {plugin["id"]: plugin for plugin in self.client.state()["plugins"]}
        return all(plugins[name]["data"] for name in sources)

    def browser_environment(self) -> dict[str, str]:
        """Return the ALUDRA_TEST_* variables that let a script act as display or paired browser.

        `ALUDRA_TEST_DISPLAY_TOKEN`: the token of the display, for requests of the test itself.
        `ALUDRA_TEST_DEVICE_COOKIE`: the token of a browser paired just now (the value of the
        cookie `frame_device`), for the browser the test drives.
        """
        display = self.client.identity()["Authorization"].removeprefix("Bearer ")
        device = self.client.paired("Mozilla/5.0 (Macintosh)").cookie.split("=", 1)[1]
        return {"ALUDRA_TEST_DISPLAY_TOKEN": display, "ALUDRA_TEST_DEVICE_COOKIE": device}

    def log(self) -> str:
        """Return what the service has printed so far."""
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def blocked_requests(self) -> list[str]:
        """Return the addresses the service tried to reach outside the test machine."""
        # the service reports hosts its plugins tried to reach without declaring them
        undeclared = [line for line in self.log().splitlines() if "undeclared host" in line]
        try:
            blocked = (self.data_dir / "blocked-network.log").read_text(encoding="utf-8").split()
        except OSError:
            blocked = []
        return blocked + undeclared

    def close(self) -> None:
        """Stop the service and the mock and delete the data directory."""
        if self.process is not None:
            stop_process(self.process)
        self.mock.close()
        shutil.rmtree(self.data_dir, ignore_errors=True)

    def __enter__(self) -> ServiceStack:
        """Return the running stack."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Clean up, also after a failure."""
        self.close()

"""Helpers for the tests of data parts (`plugins/<id>/tests/test_*.py`).

A test of a data part needs no internet: `FakeNetwork` answers the requests of the kit
(`frame_kit.net`) from a table, and `SourceCase` adds a clock that stands still, a folder
for files and a way to run the data part in the real starter of the service.

    class Fetching(SourceCase):
        SOURCE = source

        def test_good_answer(self) -> None:
            self.network.answers["https://api.example.org/"] = b'{"value": 3}'
            self.assertEqual(self.fetch()["data"]["value"], 3)
"""

from __future__ import annotations

import inspect
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from collections.abc import Collection, Mapping
from email.message import Message
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Union
from unittest import mock

from frame_kit import net, timed

from service.frame_service.plugins.executor import Executor, Job, Outcome

NOW = 1_795_600_000  # 25 November 2026, 9:46:40 UTC, 10:46:40 in Berlin
TIME_ZONE = "Europe/Berlin"
# What a stand-in answers with: the body, an HTTP status the source answers with, or an error.
Answer = Union[bytes, int, Exception]
Download = Callable[..., bytes]
# Where a stand-in for the download gets the request headers: as its fifth argument.
HEADERS_POSITION = 5
# What a request says about the photos to a plugin that does not get any.
PHOTO_KEYS: dict[str, Any] = {"photos": [], "current_photo": None}


def offline() -> urllib.error.URLError:
    """Return the error urllib raises without a way into the network."""
    return urllib.error.URLError("no network in this test")


def refused() -> urllib.error.URLError:
    """Return the error urllib raises where the network guard refuses an address."""
    return urllib.error.URLError(PermissionError("refused in the test"))


def http_error(url: str, status: int) -> urllib.error.HTTPError:
    """Return the error urllib raises for an HTTP status. Like the real one it knows the address."""
    return urllib.error.HTTPError(url, status, "error", Message(), io.BytesIO())


def given(answer: Answer, url: str, limit_bytes: int = net.LIMIT_BYTES) -> bytes:
    """Hand out an answer the way a download would: return the body or raise like urllib."""
    if isinstance(answer, int):
        raise http_error(url, answer)
    if isinstance(answer, Exception):
        raise answer
    if len(answer) > limit_bytes:
        raise timed.TooLarge("answer larger than the limit")
    return answer


def _takes_headers(download: Download) -> bool:
    """Tell whether a stand-in has room for the request headers as its fifth argument."""
    kinds = [parameter.kind for parameter in inspect.signature(download).parameters.values()]
    positional = (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    enough = sum(kind in positional for kind in kinds) >= HEADERS_POSITION
    return enough or inspect.Parameter.VAR_POSITIONAL in kinds


def network_replaced(download: Download) -> Any:
    """Return a context in which `download` answers every request of the kit.

    It is called as `download(url, limit_bytes, timeout_s, redirect_hosts, headers)`.
    `headers` are the request headers the data part gave (already checked by the kit, without
    the ones the kit adds). A stand-in with only the first four parameters still works and is
    not told the headers. It stands in below the kit's own handling of errors: it returns the
    body or raises what urllib would raise, so a test also sees what the kit makes of a failure.
    """
    if _takes_headers(download):
        return mock.patch.object(net, "_download", download)

    def without_headers(
        url: str,
        limit_bytes: int,
        timeout_s: float,
        redirect_hosts: Collection[str],
        headers: Mapping[str, str],
    ) -> bytes:
        del headers  # this stand-in was written before data parts could give headers
        return download(url, limit_bytes, timeout_s, redirect_hosts)

    return mock.patch.object(net, "_download", without_headers)


def replace_network(case: unittest.TestCase, download: Download) -> None:
    """Let `download` answer every request of the kit until the test ends (`network_replaced`)."""
    patch = network_replaced(download)
    patch.start()
    case.addCleanup(patch.stop)


class FakeNetwork:
    """Answers requests from a table and notes them.

    `answers` maps the beginning of an address to its answer. The longest beginning wins.
    An address nobody listed fails like a missing network. `requests` holds the addresses
    asked and `headers`, entry for entry, the request headers the data part gave with them.
    """

    def __init__(self) -> None:
        """Start without answers and without requests."""
        self.answers: dict[str, Answer] = {}
        self.requests: list[str] = []
        self.headers: list[dict[str, str]] = []
        self.options: list[tuple[int, float, tuple[str, ...]]] = []

    def download(
        self,
        url: str,
        limit_bytes: int = net.LIMIT_BYTES,
        timeout_s: float = net.TIMEOUT_S,
        redirect_hosts: Collection[str] = (),
        headers: Mapping[str, str] | None = None,
    ) -> bytes:
        """Stand in for the download of the kit."""
        self.requests.append(url)
        self.headers.append(dict(headers or {}))
        self.options.append((limit_bytes, timeout_s, tuple(redirect_hosts)))
        beginnings = sorted((key for key in self.answers if url.startswith(key)), key=len)
        answer = self.answers[beginnings[-1]] if beginnings else offline()
        return given(answer, url, limit_bytes)

    def forget_requests(self) -> None:
        """Empty `requests` and `headers`, so that they tell of the next call only."""
        self.requests.clear()
        self.headers.clear()


class SourceCase(unittest.TestCase):
    """Base of the tests of a data part: fake network, standing clock, folder for files.

    Set `SOURCE` to the module `source` of the plugin. The clock stands at `NOW` (move it
    with `self.now`), local time is Berlin's, and variables `ALUDRA_*` that could redirect a
    source are cleared for the test.
    """

    SOURCE: ModuleType
    SETTINGS: dict[str, Any] = {}  # noqa: RUF012 - read only: the settings a request starts from
    CONTEXT: dict[str, Any] = {}  # noqa: RUF012 - read only

    def setUp(self) -> None:
        """Replace network and clock and create the folder for files."""
        super().setUp()
        self.network = FakeNetwork()
        self.now = NOW
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files_dir = Path(folder.name)
        kept = {key: value for key, value in os.environ.items() if not key.startswith("ALUDRA_")}
        self.addCleanup(time.tzset)  # runs after the environment is back as it was
        for patch in (
            mock.patch.dict(os.environ, {**kept, "TZ": TIME_ZONE}, clear=True),
            mock.patch.object(time, "time", lambda: float(self.now)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        time.tzset()
        replace_network(self, self.network.download)

    def request(self, **more: Any) -> dict[str, Any]:
        """Return a request as the service sends it. `settings` and `context` add to the usual."""
        settings = {**self.SETTINGS, **more.pop("settings", {})}
        context = {**self.CONTEXT, **more.pop("context", {})}
        usual = {"previous": None, "changed": False, "kept": None, "files_dir": str(self.files_dir)}
        folder = str(Path(str(self.SOURCE.__file__)).parent)
        around = {"plugin_dir": folder, "online": True, "allowed": []}
        return {"settings": settings, "context": context, **usual, **around, **PHOTO_KEYS, **more}

    def fetch(self, **more: Any) -> dict[str, Any]:
        """Call `fetch` of the data part and forget the requests of earlier calls."""
        self.network.forget_requests()
        result: dict[str, Any] = self.SOURCE.fetch(self.request(**more))
        return result

    def search(self, key: str, query: str, **more: Any) -> dict[str, Any]:
        """Call `search` of the data part for the setting `key`."""
        self.network.forget_requests()
        result: dict[str, Any] = self.SOURCE.search(self.request(key=key, query=query, **more))
        return result

    def later(self, data: dict[str, Any], seconds: int) -> dict[str, Any]:
        """Let time pass and return a copy of `data` as the service would hand it back."""
        self.now += seconds
        copy: dict[str, Any] = json.loads(json.dumps(data))
        return copy


def run_in_starter(directory: Path, request: dict[str, Any], function: str = "fetch") -> Outcome:
    """Run a data part once the way the service does: own process, limits, declared hosts only.

    `directory` is the folder of the plugin. Its `network` is read from plugin.json. Nothing
    is replaced in that process, so a request to a real source would really be sent: give
    settings with which the data part asks nobody, or redirect its sources (`ALUDRA_*`).
    """
    description = json.loads((directory / "plugin.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as folder:
        files_dir = Path(request.get("files_dir") or Path(folder) / "files")
        executor = Executor(test=True, scratch=Path(folder) / "scratch")
        network = tuple(description.get("network", []))
        usual: dict[str, Any] = {"previous": None, "changed": False, "kept": None}
        usual.update(online=True, allowed=[], **PHOTO_KEYS)
        full = {**usual, **request, "files_dir": str(files_dir), "plugin_dir": str(directory)}
        return executor.run(Job(directory, function, full, network, files_dir))

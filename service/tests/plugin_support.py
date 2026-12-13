"""Helpers of the plugin tests: tiny plugins in temporary directories and what runs them."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import textwrap
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service import journal
from service.frame_service.paths import Paths
from service.frame_service.plugins.catalog import read_catalog
from service.frame_service.plugins.executor import Executor, Job, Outcome
from service.frame_service.plugins.kept import KeptStore
from service.frame_service.plugins.manager import PluginManager
from service.frame_service.plugins.manifest import Manifest, parse_manifest
from service.frame_service.plugins.setting_specs import SettingSpec
from service.frame_service.plugins.worker import Inputs, PluginWorker
from service.frame_service.secret_store import SecretStore
from service.frame_service.settings import SettingsStore, defaults
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir

BERLIN = {"name": "Berlin", "lat": 52.52, "lon": 13.405}

# A data part that returns what the test wrote into `answer.json` next to it and shows in
# `data["seen"]` the request it got (of `previous` only the mark, so that data stays small).
CONTROLLED = """
    import json
    import pathlib

    def fetch(request):
        answer = json.loads((pathlib.Path(__file__).parent / "answer.json").read_text())
        if "raise" in answer:
            raise RuntimeError(answer["raise"])
        if "data" in answer:
            previous = request["previous"]
            answer["data"]["seen"] = dict(request, previous=previous and previous.get("mark"))
        return answer
"""
HEALTHY = "def fetch(request):\n    return {'data': {'value': 1}}\n"
# A data part with a search: the query decides what comes back.
SEARCHING = """
    def search(request):
        query = request["query"]
        if query == "setup":
            return {"setup": "Enter the key."}
        if query == "odd":
            return {"results": "none"}
        if query == "raise":
            raise RuntimeError("search down")
        words = [request["key"], request["settings"]["city"], request["context"]["language"]]
        return {"results": [{"value": query[:1].upper() * len(query), "label": " ".join(words)}]}
"""
# A data part that leaves as many files of 6 MB (sparse) as its setting `files` says.
WRITING = """
    def fetch(request):
        for number in range(request["settings"]["files"]):
            with open(f"part{number}", "wb") as file:
                file.truncate(6 * 2**20)
        return {"data": {}}
"""
# The broken plugins of the isolation test, by id.
BROKEN = {
    "hang": "def fetch(request):\n    while True:\n        pass\n",
    "crash": "import os\n\ndef fetch(request):\n    os._exit(9)\n",
    "nonsense": "def fetch(request):\n    return {'data': 'no object', 'next_s': 'soon'}\n",
    "toomuch": "def fetch(request):\n    return {'data': {'big': 'x' * 2_000_000}}\n",
    "syntax": "def fetch(request:\n",
}
# What the journal says about them when the time limit is 2.5 s.
BROKEN_SAID = (
    "plugin hang: RuntimeError: no answer within 2.5 s",
    "plugin crash: RuntimeError: ended with status 9",
    "plugin nonsense: RuntimeError: neither data nor setup",
    "plugin toomuch: RuntimeError: the answer is too large",
    "plugin syntax: RuntimeError: SyntaxError",
)


def description(identifier: str, **changes: Any) -> dict[str, Any]:
    """Return a valid description of a plugin without data part, with the given changes."""
    base = {"id": identifier, "name": {"de": "Probe", "en": "Sample"}, "version": "1.0", "api": 1}
    return {**base, **changes}


def parsed(has_source: bool = False, **changes: Any) -> Manifest:
    """Check a description of the plugin `probe` that differs from a valid one as given."""
    return parse_manifest(description("probe", **changes), "probe", has_source)


def spec(kind: str, **more: Any) -> SettingSpec:
    """Return the checked setting `k` of the given type."""
    return parsed(settings=[{"key": "k", "type": kind, **more}]).settings[0]


def write_plugin(
    root: Path,
    identifier: str,
    source: str | None = None,
    *,
    modules: dict[str, str] | None = None,
    **changes: Any,
) -> Path:
    """Create `<root>/<identifier>` with plugin.json and, given source text, source.py."""
    directory = root / identifier
    directory.mkdir(parents=True)
    texts = dict(modules or {})
    if source is not None:
        changes.setdefault("interval_s", 60)
        texts["source.py"] = source
    for name, text in texts.items():
        (directory / name).write_text(textwrap.dedent(text), encoding="utf-8")
    content = json.dumps(description(identifier, **changes))
    (directory / "plugin.json").write_text(content, encoding="utf-8")
    return directory


def set_answer(directory: Path, answer: dict[str, Any]) -> None:
    """Tell the plugin made from CONTROLLED what its next fetches return."""
    (directory / "answer.json").write_text(json.dumps(answer), encoding="utf-8")


class CountingExecutor(Executor):
    """An executor in test mode that remembers the jobs it ran."""

    def __init__(self, scratch: Path, time_limit_s: float = 20.0) -> None:
        """Create the executor. Nothing ran yet."""
        super().__init__(True, scratch, time_limit_s)
        self.jobs: list[Job] = []

    def run(self, job: Job) -> Outcome:
        """Note the job and run it."""
        self.jobs.append(job)
        return super().run(job)


def inputs(fingerprint: str, enabled: bool = True, **settings: Any) -> Inputs:
    """Return inputs of a worker as the manager would hand them out."""
    return Inputs(enabled, settings, {}, fingerprint)


class WorkerRig:
    """One worker around the plugin `probe` in a temporary directory. The test sets its inputs."""

    def __init__(
        self,
        case: unittest.TestCase,
        source: str = CONTROLLED,
        retry_base_s: float = 20.0,
        **changes: Any,
    ) -> None:
        """Write the plugin and wire a worker to it."""
        root = temp_dir(case)
        self.directory = write_plugin(root / "plugins", "probe", source, **changes)
        self.kept = KeptStore(root / "kept", WriteWindow(False))
        self.executor = CountingExecutor(root / "scratch")
        self.inputs = inputs("first")
        self.online = True
        self.news = 0
        self.ahead = 0.0  # seconds the clock of the worker is ahead of the real one
        self.live_left = 0.0  # seconds of live mode the worker is told are left
        self.files_dir = root / "files" / "probe"
        self.worker = PluginWorker(
            read_catalog(root / "plugins", root / "none")["probe"],
            executor=self.executor,
            files_dir=self.files_dir,
            retry_base_s=retry_base_s,
            inputs=lambda: self.inputs,
            changed=self._note,
            online=lambda: self.online,
            kept=self.kept,
            clock=self.clock,
            live_left=lambda: self.live_left,
        )

    def _note(self) -> None:
        self.news += 1

    def clock(self) -> float:
        """Return the time of the worker: the real one plus what the test let pass."""
        return time.monotonic() + self.ahead

    def step(self, answer: dict[str, Any] | None = None, due: bool = False) -> float:
        """Do one round of the worker's loop without its wait. Return the pause it asks for.

        `answer` is what the plugin returns from now on. `due` pretends the pause has passed.
        """
        if answer is not None:
            set_answer(self.directory, answer)
        if due:
            self.worker._pace._next = 0.0
        self.worker._pace.sleep(0)  # takes up what wake() and retry() asked for
        return self.worker.step()

    @property
    def fetches(self) -> int:
        """Return how often the data part was started."""
        return len(self.executor.jobs)


def runners_below(root: Path) -> list[str]:
    """Return the processes still running a data part of a plugin below `root`."""
    listed = subprocess.run(
        ["ps", "-A", "-o", "pid=,command="], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    return [line.strip() for line in listed if "plugin_runner.py" in line and str(root) in line]


def expect_no_runner_left(case: unittest.TestCase, root: Path) -> None:
    """Fail the test if a data part it started outlives it (a process nobody would end)."""

    def check() -> None:
        deadline = time.monotonic() + 15  # a run that is under way ends at its time limit
        while runners_below(root) and time.monotonic() < deadline:
            time.sleep(0.2)
        left = runners_below(root)
        if left:
            raise AssertionError(f"data parts outlived the test: {left}")

    case.addCleanup(check)


class ManagerRig:
    """A plugin manager over temporary directories: write plugins, then `build()`."""

    def __init__(self, case: unittest.TestCase) -> None:
        """Create the directories. `context` is what the frame tells the plugins."""
        self.root = temp_dir(case)
        expect_no_runner_left(case, self.root)
        self.plugins = self.root / "plugins"
        self.plugins.mkdir()
        self.context: dict[str, Any] = {"place": BERLIN, "country": "DE", "language": "de"}
        self.news = 0

    def build(self) -> PluginManager:
        """Read the catalog from the directories as they are now and return the manager."""
        environment = {"ALUDRA_TEST": str(self.root), "ALUDRA_PLUGINS": str(self.plugins)}
        with mock.patch.dict(os.environ, environment):
            self.paths = Paths.from_environment()
        window = WriteWindow(False)
        self.store = SettingsStore(self.paths.settings_file, window, defaults(0))
        self.secrets = SecretStore(self.paths.secrets_file, window)
        self.manager = PluginManager(self.paths, self.store, self.secrets, lambda: self.context)
        self.manager._executor = self.executor = CountingExecutor(self.paths.temporary)
        for worker in self.manager._workers.values():
            worker._executor = self.executor
        self.manager.changed = self._note
        return self.manager

    def _note(self) -> None:
        self.news += 1

    def step(self, identifier: str) -> float:
        """Do one round of a worker's loop without its wait (see WorkerRig.step)."""
        worker = self.manager._workers[identifier]
        worker._pace.sleep(0)
        return worker.step()

    def seen(self, identifier: str) -> dict[str, Any]:
        """Return the request the plugin made from CONTROLLED got at its last good fetch."""
        data = self.manager.view(identifier).state.data
        assert data is not None, self.manager.view(identifier).state  # noqa: S101 - test helper
        seen: dict[str, Any] = data["seen"]
        return seen


SETTINGS = [
    {"key": "city", "type": "text", "default": "Berlin"},
    {"key": "unit", "type": "choice", "options": ["c", "f"], "display_only": True},
    {"key": "token", "type": "secret"},
    {"key": "pick", "type": "search", "max": 3},
]
GOOD, FAILING = {"data": {"mark": 1}}, {"raise": "source down"}


class JournalCase(unittest.TestCase):
    """Base: the journal is captured and reports every failure (no quiet minute)."""

    def setUp(self) -> None:
        """Start capturing what the service prints."""
        journal._last_note.clear()
        self.journal = io.StringIO()
        capture = contextlib.redirect_stdout(self.journal)
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def near(self, seconds: float, pause: float) -> None:
        """Check that a pause the worker asks for is the expected one, less the time spent."""
        self.assertTrue(pause - 10 < seconds <= pause, f"{seconds} s is not about {pause} s")

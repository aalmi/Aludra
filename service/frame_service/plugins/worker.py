"""The worker of one plugin: decides when its data part runs and keeps what it brought.

Every plugin with a data part has a worker in a thread of its own, so a plugin that hangs
or fails delays nobody else. The plugin itself holds no loop and no state. Repetition,
growing pauses after failures and the last good data are the worker's business.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable

from .. import journal
from ..supervisor import SHORTEST_WAIT_S, Pace
from . import values
from .catalog import CatalogEntry
from .declarations import MIN_LIVE_INTERVAL_S
from .executor import Executor, Job, Outcome
from .files_limit import remove_files
from .kept import KeptStore
from .results import FetchResult, ResultError, check_fetch

IDLE_S = 3600.0
# The pause of a data part without `interval_s`: it is not due again by itself.
NEVER = math.inf
OK, STALE, EMPTY, SETUP, ERROR = "ok", "stale", "empty", "setup", "error"
# Undeclared hosts of one plugin that are named in the journal while the service runs: each is
# remembered so that it is named once, and a data part can make up new names at every run.
REPORTED_MAX = 100


@dataclass(frozen=True)
class Inputs:
    """What a data part works from. `fingerprint` changes when a fetch would differ."""

    enabled: bool
    settings: dict[str, Any]
    context: dict[str, Any]
    fingerprint: str
    allowed: tuple[str, ...] = ()  # the permissions the user grants the plugin


@dataclass(frozen=True)
class PluginState:
    """What a plugin shows right now."""

    status: str
    data: dict[str, Any] | None = None
    updated: int | None = None
    message: str | None = None
    # What the data suggests to the slideshow. Comes and goes with the data.
    suggest: tuple[dict[str, str], ...] = ()
    # Links to what the data shows (results.FetchResult). Come and go with the data as well.
    links: tuple[dict[str, Any], ...] | None = None


def _never_live() -> float:
    return 0.0


class PluginWorker:
    """Runs the data part of one plugin at its pace. `run` is the loop of its thread."""

    def __init__(  # noqa: PLR0913 - a worker is wired once with all it needs
        self,
        entry: CatalogEntry,
        *,
        executor: Executor,
        files_dir: Path,
        retry_base_s: float,
        inputs: Callable[[], Inputs],
        changed: Callable[[], None],
        online: Callable[[], bool],
        kept: KeptStore,
        clock: Callable[[], float] = time.monotonic,
        live_left: Callable[[], float] = _never_live,
        extras: Callable[[Inputs], dict[str, Any]] = lambda _inputs: {},
    ) -> None:
        """Create the worker. `inputs()` gives the current settings, `changed()` reports news.

        `online()` tells whether the device has a way into the network. `kept` holds what
        the data part keeps across restarts. `clock` counts seconds (tests set their own).
        `live_left()` gives the seconds for which the plugin may still be fetched at its
        `live_interval_s` (0: not at all). Who decides that is not the worker's business.
        `extras(inputs)` gives further keys of the request (the photos, where allowed).
        """
        self._extras = extras
        self._entry = entry
        self._executor = executor
        self.files_dir = files_dir
        self._inputs = inputs
        self._changed = changed
        self._online = online
        self._kept = kept
        self._clock = clock
        self._live_left = live_left
        self._started: float | None = None  # time of the last start of `fetch`, by the clock
        self._pace = Pace(retry_base_s, clock)
        self.state = PluginState(EMPTY)
        self._data_fingerprint: str | None = None  # the inputs the current data belongs to
        self._tried_fingerprint: str | None = None
        self._broken = False
        self._reported: set[str] = set()

    def wake(self) -> None:
        """From any thread: look at the inputs again now (something was changed)."""
        self._pace.look()

    def retry(self) -> None:
        """From any thread: repeat a failed or incomplete fetch now (the network is back)."""
        self._pace.retry_soon()

    def run(self) -> None:
        """Fetch whenever due, forever (background work)."""
        while True:
            self._pace.sleep(self.step())

    def step(self) -> float:
        """Do what is due now. Return the seconds until the next look."""
        inputs = self._inputs()
        if not inputs.enabled or self._broken:
            self._rest(inputs.enabled)
            return IDLE_S
        live = self._live()
        changed = inputs.fingerprint != self._tried_fingerprint
        if self._pace.due() or changed or (live and self._live_wait() <= 0):
            if self._needs_network(inputs) and not self._online():
                self._postpone(inputs)
                return self._pace.seconds_left()
            gap_left = self._gap_left()
            if gap_left > 0:
                return gap_left  # whatever asks for the fetch: not before the gap is over
            self._fetch(inputs, live)
        if live:  # look again in time for the next live fetch, that look also notices the end
            return min(self._pace.seconds_left(), max(SHORTEST_WAIT_S, self._live_wait()))
        return self._pace.seconds_left()

    def _live_interval(self) -> float | None:
        """Return the pause between two fetches in live mode, if the plugin declares one.

        Never below the hard lower bound, whatever a description says.
        """
        manifest = self._entry.manifest
        if manifest is None or manifest.live_interval_s is None:
            return None
        return float(max(MIN_LIVE_INTERVAL_S, manifest.live_interval_s))

    def _live(self) -> bool:
        """Tell whether the plugin is fetched at its live interval right now."""
        return self._live_interval() is not None and self._live_left() > 0

    def _live_wait(self) -> float:
        """Return the seconds until the next live fetch (at most 0: it is due).

        After a failure the growing pauses decide alone (`math.inf` here): live mode must
        not hammer a source that is down.
        """
        interval = self._live_interval()
        if interval is None or self._pace.failures:
            return math.inf
        return 0.0 if self._started is None else self._started + interval - self._clock()

    def _gap_left(self) -> float:
        """Return the seconds `fetch` may not be started yet (`min_gap_s` of the description)."""
        manifest = self._entry.manifest
        if self._started is None or manifest is None:
            return 0.0
        return self._started + manifest.min_gap_s - self._clock()

    def _needs_network(self, inputs: Inputs) -> bool:
        """Tell whether a fetch is pointless without a way into the network.

        A data part that names hosts but also works without them (`network_optional`) is
        called anyway. It reads `request["online"]` and reports `incomplete`. One whose only
        hosts are those the user named waits once there is one.
        """
        manifest = self._entry.manifest
        if manifest is None or manifest.network_optional:
            return False
        return bool(manifest.network or values.own_hosts(manifest, inputs.settings))

    def _postpone(self, inputs: Inputs) -> None:
        """Without a way into the network the fetch is not even tried.

        That is the normal case right after switching on, not an error: nothing is
        reported. What the plugin shows is the same as after a failed fetch, and the fetch
        follows as soon as the network is there (`retry`).
        """
        self._tried_fingerprint = inputs.fingerprint
        self._pace.postponed()
        self._show_failure(inputs)

    def _rest(self, enabled: bool) -> None:
        """A plugin that is switched off costs nothing: no data, no files, nothing kept."""
        if enabled:
            return  # broken: the fault stays visible
        # Switched on again, a data part that did not load is tried anew.
        self._broken = False
        self._tried_fingerprint = self._data_fingerprint = None
        if self.state != PluginState(EMPTY):
            self._set(PluginState(EMPTY))
        remove_files(self.files_dir)
        self._kept.forget(self._entry.id)

    def _set(self, state: PluginState) -> None:
        self.state = state
        self._changed()

    def _request(self, inputs: Inputs, live: bool) -> dict[str, Any]:
        """Return what `fetch` is called with (docs/plugins.md)."""
        differs = self.state.data is not None and self._data_fingerprint != inputs.fingerprint
        return {
            "settings": inputs.settings,
            "context": inputs.context,
            "previous": self.state.data,
            "changed": differs,
            "kept": self._kept.get(self._entry.id),
            "files_dir": str(self.files_dir),
            "plugin_dir": str(self._entry.directory),
            "online": self._online(),
            "allowed": list(inputs.allowed),
            "live": live,
            **self._extras(inputs),
        }

    def _fetch(self, inputs: Inputs, live: bool) -> None:
        started = self._started = self._clock()
        manifest = self._entry.manifest
        network = manifest.network if manifest else ()
        try:
            request = self._request(inputs, live)  # collects what the plugin may see (photos)
            own = values.own_hosts(manifest, inputs.settings) if manifest else ()
            job = Job(self._entry.directory, "fetch", request, network, self.files_dir, own)
            outcome = self._executor.run(job)
        except Exception as error:  # noqa: BLE001 - whatever a run raises is a failed fetch
            # Nothing the executor or the request foresaw. Left alone it would end this thread,
            # which starts again with the same fetch every 20 s. As a failure the pauses grow.
            self._tried_fingerprint = inputs.fingerprint
            journal.trace(f"plugin {self._entry.id}: the run failed unexpectedly:")
            self._failed(inputs, started, f"the run failed ({type(error).__name__})", False)
            return
        self._tried_fingerprint = inputs.fingerprint
        self._report_denied(outcome)
        try:
            result = self._checked(outcome)
        except ResultError as error:
            self._failed(inputs, started, str(error), outcome.not_loadable)
            return
        self._succeeded(inputs, started, result, live)

    def _checked(self, outcome: Outcome) -> FetchResult:
        if outcome.result is None:
            raise ResultError(outcome.error)
        return check_fetch(outcome.result)

    def _report_denied(self, outcome: Outcome) -> None:
        """Name each undeclared host once in the journal, up to `REPORTED_MAX` of them."""
        for host in outcome.denied:
            if host in self._reported or len(self._reported) >= REPORTED_MAX:
                continue
            self._reported.add(host)
            journal.log(f"plugin {self._entry.id}: tried to reach undeclared host {host}")
            if len(self._reported) == REPORTED_MAX:
                journal.log(f"plugin {self._entry.id}: further undeclared hosts are not named")

    def _interval(self) -> float:
        """Return the regular pause. Without `interval_s` the data part is not due by itself."""
        manifest = self._entry.manifest
        return float(manifest.interval_s) if manifest and manifest.interval_s else NEVER

    def _succeeded(self, inputs: Inputs, started: float, result: FetchResult, live: bool) -> None:
        pause = result.next_s or self._interval()
        if result.keeps:
            self._kept.put(self._entry.id, result.keep)
        if result.incomplete:
            # in live mode what is missing is asked for again no later than the next live fetch
            latest = min(pause, self._live_interval() or pause) if live else pause
            self._pace.failed(started, latest_s=latest)
        else:
            self._pace.succeeded(pause)
        if result.setup is not None:
            self._data_fingerprint = None
            self._set(PluginState(SETUP, message=result.setup))
            return
        self._data_fingerprint = inputs.fingerprint
        now = int(time.time())
        self._set(PluginState(OK, result.data, now, suggest=result.suggest, links=result.links))

    def _failed(self, inputs: Inputs, started: float, reason: str, not_loadable: bool) -> None:
        self._pace.failed(started)
        journal.note(f"plugin {self._entry.id}", RuntimeError(reason))
        if not_loadable:
            self._broken = True
            self._data_fingerprint = None
            self._set(PluginState(ERROR, message=reason))
            return
        self._show_failure(inputs)

    def _show_failure(self, inputs: Inputs) -> None:
        """Show the last data as stale if it still fits the inputs, otherwise nothing."""
        current = self.state
        if current.data is not None and self._data_fingerprint == inputs.fingerprint:
            if current.status != STALE:
                self._set(replace(current, status=STALE))
        elif current != PluginState(EMPTY):
            # the old data belongs to other settings: showing it would be wrong
            self._data_fingerprint = None
            self._set(PluginState(EMPTY))

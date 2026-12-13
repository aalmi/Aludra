"""The plugin manager: the one door to plugins for the rest of the service.

It knows the catalog, keeps what the user chose (on or off, settings, order) in the
settings store and the values of `secret` settings in the secret store, runs a worker per
data part and answers searches. Nothing in here knows a plugin by name.
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .. import journal
from ..document_store import Document
from ..paths import Paths
from ..secret_store import SecretStore
from ..settings import SettingsStore
from ..supervisor import Supervisor
from ..write_window import WriteWindow
from . import values
from .catalog import BUILTIN, CatalogEntry, read_catalog
from .changes import checked_change
from .declarations import ASKED_FIRST, CONTEXT_FIELDS, PERMISSIONS
from .errors import EntryRefusedError, SearchBusyError, SearchError, UnknownPluginError
from .executor import Executor, Job, Outcome
from .kept import KeptStore
from .manifest import Manifest
from .photo_access import Access
from .results import ResultError, check_entry, check_search
from .worker import EMPTY, ERROR, OK, Inputs, PluginState, PluginWorker

FILE_NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}")
QUERY_MAX = 80
# A search starts a Python process (up to 256 MB, 30 s). More at once would halt the Atom.
SEARCHES_AT_ONCE = 2


# Why the display switched a display part off (POST /api/v2/display, "failed"), as `message`.
DISPLAY_FAILURES = {
    "load": "the display part does not load",
    "blocked": "the display part blocked the display and was switched off",
}


@dataclass(frozen=True)
class PluginView:
    """One plugin as the API layers see it. `settings` holds the real values, secrets too."""

    entry: CatalogEntry
    enabled: bool
    settings: dict[str, Any]
    state: PluginState
    # What the user lets the plugin have or do, of the permissions it names under `uses`.
    allow: dict[str, bool] = field(default_factory=dict)
    # Why the display switched its display part off (a key of DISPLAY_FAILURES), if it did.
    display_failure: str | None = None

    @property
    def local_only(self) -> bool:
        """Tell whether the data make a secret visible and therefore stay on the device."""
        manifest = self.entry.manifest
        return bool(manifest and manifest.reveals)


class PluginManager:
    """Catalog, choices of the user and workers."""

    def __init__(
        self,
        paths: Paths,
        store: SettingsStore,
        secrets: SecretStore,
        context: Callable[[], dict[str, Any]],
        window: WriteWindow | None = None,
    ) -> None:
        """Read the catalog. `context()` gives place, country and language of the frame.

        `window` opens the write-protected system for what plugins keep across restarts.
        """
        self._paths = paths
        self._store = store
        self._secrets = secrets
        self._context = context
        self._executor = Executor.for_paths(paths)
        self._searches = threading.BoundedSemaphore(SEARCHES_AT_ONCE)
        self.catalog = read_catalog(paths.builtin_plugins, paths.user_plugins)
        window = window or WriteWindow(False)
        self.kept = KeptStore(paths.plugin_kept, window)
        self._workers: dict[str, PluginWorker] = {}
        # Display parts the display switched off (id -> reason): until the user switches the
        # plugin off or the service starts again (a display that starts again does not load them).
        self._display_failures: dict[str, str] = {}
        self.changed: Callable[[], None] = lambda: None
        # Whether the device has a way into the network. Without one, plugins that need it wait.
        self.online: Callable[[], bool] = lambda: True
        # Seconds for which a plugin may still be fetched at its live interval (its large view
        # is open on the device). Who knows that is set after construction.
        self.live_left: Callable[[str], float] = lambda _identifier: 0.0
        # What data parts get beyond settings and context: the photos, once the app sets it.
        self.access = Access()
        for entry in self.catalog.values():
            if entry.manifest is not None and entry.has_source:
                self._workers[entry.id] = self._worker(entry, entry.manifest)

    def _worker(self, entry: CatalogEntry, manifest: Manifest) -> PluginWorker:
        return PluginWorker(
            entry,
            executor=self._executor,
            files_dir=self._paths.plugin_files / entry.id,
            retry_base_s=self._paths.limits.retry_base_s,
            inputs=lambda: self._inputs(manifest),
            changed=self._notify,
            online=self._is_online,
            kept=self.kept,
            live_left=lambda: self.live_left(entry.id),  # looked up at call time, like `changed`
            extras=self._extras,
        )

    def _extras(self, inputs: Inputs) -> dict[str, Any]:
        return self.access.extras(inputs)  # looked up at call time, like `changed`

    def _notify(self) -> None:
        self.changed()  # looked up at call time: the receiver is set after construction

    def _is_online(self) -> bool:
        return self.online()  # looked up at call time, like `changed`

    def start(self, supervisor: Supervisor) -> None:
        """Start the workers as supervised background threads."""
        self.kept.tidy(set(self.catalog))
        supervisor.start("kept values of plugins", self.kept.run)
        for identifier, worker in self._workers.items():
            supervisor.start(f"plugin {identifier}", worker.run)

    def stop(self) -> None:
        """Write what plugins keep across restarts (the service is being stopped)."""
        self.kept.flush()

    def _choice(self, document: Document, manifest: Manifest) -> tuple[bool, dict[str, Any]]:
        chosen = document["plugins"].get(manifest.id)
        chosen = chosen if isinstance(chosen, dict) else {}
        stored, secrets = chosen.get("settings"), self._secrets.of_plugin(manifest.id)
        # The secret store holds the values of `secret` settings (and whatever the import of
        # older files could not tell from one). The settings file wins where both name a key,
        # but not for a `secret`: a text that became one keeps its old value there.
        hidden = {spec.key for spec in manifest.settings if spec.type == "secret"} & set(secrets)
        merged = {**secrets, **(stored if isinstance(stored, dict) else {})}
        merged |= {key: secrets[key] for key in hidden}
        return chosen.get("enabled") is True, values.complete(manifest, merged)

    def _inputs(self, manifest: Manifest) -> Inputs:
        document = self._store.get()
        enabled, settings = self._choice(document, manifest)
        allow = self._allow(document, self.catalog[manifest.id])
        allowed = tuple(name for name, granted in allow.items() if granted)
        everything = self._context()
        context = {name: everything.get(name) for name in manifest.uses if name in CONTEXT_FIELDS}
        relevant = {
            spec.key: settings[spec.key] for spec in manifest.settings if not spec.display_only
        }
        given = [relevant, context, allowed, self.access.version(allowed)]
        fingerprint = json.dumps(given, sort_keys=True, ensure_ascii=False)
        return Inputs(enabled, settings, context, fingerprint, allowed)

    def order(self) -> list[str]:
        """Return all plugin ids in the order of the user. Unplaced ones follow by name."""
        return self._order_in(self._store.get())

    def _order_in(self, document: Document) -> list[str]:
        wanted = [name for name in document["order"] if name in self.catalog]
        return wanted + sorted(set(self.catalog) - set(wanted))

    def view(self, identifier: str) -> PluginView:
        """Return one plugin with choices and state. Raises UnknownPluginError."""
        entry = self.catalog.get(identifier)
        if entry is None:
            raise UnknownPluginError(identifier)
        if entry.manifest is None:
            return PluginView(entry, False, {}, PluginState(ERROR, message=entry.fault))
        document = self._store.get()
        enabled, settings = self._choice(document, entry.manifest)
        worker = self._workers.get(identifier)
        if worker is None:
            state = PluginState(OK if enabled else EMPTY)
        else:
            state = worker.state if enabled else PluginState(EMPTY)
        failure = self._display_failures.get(identifier) if enabled else None
        if failure:
            state = PluginState(ERROR, message=DISPLAY_FAILURES[failure])
        allow = self._allow(document, entry)
        return PluginView(entry, enabled, settings, state, allow, failure)

    def is_display_failure(self, report: Any) -> bool:
        """Tell whether a report of the display names a known plugin and a known reason."""
        if not isinstance(report, dict):
            return False
        plugin, reason = report.get("plugin"), report.get("reason")
        named = isinstance(plugin, str) and plugin in self.catalog
        return named and isinstance(reason, str) and reason in DISPLAY_FAILURES

    def note_display_failure(self, identifier: str, reason: str) -> None:
        """Mark the display part of a plugin as switched off by the display (`error`)."""
        if self._display_failures.get(identifier) == reason:
            return
        self._display_failures[identifier] = reason
        journal.log(f"plugin {identifier}: {DISPLAY_FAILURES[reason]}")
        self.changed()

    def _allow(self, document: Document, entry: CatalogEntry) -> dict[str, bool]:
        """Return the permissions the plugin names, each with what the user decided.

        Until the user decides, a bundled plugin has them all. A plugin of the user has to
        be given the photos first.
        """
        manifest = entry.manifest
        if manifest is None:
            return {}
        chosen = document["plugins"].get(entry.id)
        decided = chosen.get("allow") if isinstance(chosen, dict) else None
        decided = decided if isinstance(decided, dict) else {}
        usual = {name: entry.origin == BUILTIN or name not in ASKED_FIRST for name in PERMISSIONS}
        return {
            name: decided[name] if isinstance(decided.get(name), bool) else usual[name]
            for name in manifest.uses
            if name in PERMISSIONS
        }

    def allowed(self, identifier: str, permission: str) -> bool:
        """Tell whether an enabled plugin names a permission and the user grants it."""
        entry = self.catalog.get(identifier)
        if entry is None or entry.manifest is None:
            return False
        document = self._store.get()
        enabled, _ = self._choice(document, entry.manifest)
        return enabled and self._allow(document, entry).get(permission) is True

    def views(self) -> list[PluginView]:
        """Return all plugins in the order of the user."""
        return [self.view(identifier) for identifier in self.order()]

    def _usable(self, identifier: str) -> tuple[CatalogEntry, Manifest]:
        entry = self.catalog.get(identifier)
        if entry is None or entry.manifest is None:
            raise UnknownPluginError(identifier)
        return entry, entry.manifest

    def reconsider(self) -> None:
        """Let every worker look at its inputs now (the context of the frame has changed)."""
        for worker in self._workers.values():
            worker.wake()

    def configure(self, changes: dict[str, dict[str, Any]]) -> None:
        """Apply `{id: {"enabled": bool, "settings": {...}, "allow": {...}, "position": n}}`.

        Every part is optional. Raises UnknownPluginError or values.InvalidValueError
        before anything is stored.
        """
        checked = {
            name: checked_change(self._usable(name)[1], change) for name, change in changes.items()
        }
        secret = {name: change.pop("secrets") for name, change in checked.items()}

        def keep_secrets(document: Document) -> None:
            for name, found in secret.items():
                if found:
                    document["plugins"].setdefault(name, {}).update(found)

        def apply(document: Document) -> None:
            for name, change in checked.items():
                self._apply(document, name, change)

        self._secrets.change(keep_secrets)  # first: whoever hears of the change finds them
        self._store.change(apply)
        for name, change in checked.items():
            if change.get("enabled") is False:
                self._display_failures.pop(name, None)  # switched on again, it gets a new chance
        for name in checked:
            if name in self._workers:
                self._workers[name].wake()
        self.changed()

    def _apply(self, document: Document, name: str, change: dict[str, Any]) -> None:
        chosen = document["plugins"].setdefault(name, {})
        if "enabled" in change:
            chosen["enabled"] = change["enabled"]
        if change.get("settings"):
            chosen["settings"] = {**chosen.get("settings", {}), **change["settings"]}
        if "allow" in change:
            chosen["allow"] = {**chosen.get("allow", {}), **change["allow"]}
        if "position" in change:
            order = [other for other in self._order_in(document) if other != name]
            order.insert(max(0, min(len(order), change["position"])), name)
            document["order"] = order

    def search(self, identifier: str, key: str, query: str) -> list[dict[str, str]]:
        """Ask the data part for the matches of a `search` setting. Raises SearchError."""
        entry, manifest = self._usable(identifier)
        spec = next((spec for spec in manifest.settings if spec.key == key), None)
        if spec is None or spec.type != "search" or not entry.has_source:
            raise UnknownPluginError(f"{identifier}.{key}")
        outcome = self._ask(entry, manifest, "search", {"key": key, "query": query[:QUERY_MAX]})
        if outcome.result is None:
            raise SearchError(outcome.error)
        try:
            results, setup = check_search(outcome.result)
        except ResultError as error:
            raise SearchError(str(error)) from error
        if setup is not None:
            raise SearchError(setup, setup)
        return results

    def check(self, identifier: str, key: str, given: Any) -> dict[str, Any]:
        """Let the data part check a new entry of a list with `check`, before it is stored.

        Returns the entry as the plugin completed it. The data part may reach the hosts of
        its addresses, not yet stored. Raises UnknownPluginError, values.InvalidValueError,
        EntryRefusedError and SearchError.
        """
        entry, manifest = self._usable(identifier)
        spec = next((spec for spec in manifest.settings if spec.key == key), None)
        if spec is None or not spec.check or not entry.has_source:
            raise UnknownPluginError(f"{identifier}.{key}")
        checked = values.checked_entry(spec, given)
        hosts = values.entry_hosts(spec, checked)
        outcome = self._ask(entry, manifest, "check", {"key": key, "entry": checked}, hosts)
        try:
            found, refused = check_entry(outcome.result or {}, manifest, spec, checked)
        except ResultError as error:
            raise SearchError(outcome.error or str(error)) from error
        if refused is not None:
            raise EntryRefusedError(refused, refused)
        return found or checked

    def _ask(
        self,
        entry: CatalogEntry,
        manifest: Manifest,
        function: str,
        given: dict[str, Any],
        hosts: tuple[str, ...] | None = None,
    ) -> Outcome:
        """Run a function of the data part once for a surface, SEARCHES_AT_ONCE at most.

        `hosts` are the own hosts it may reach, by default those of the stored settings.
        """
        inputs = self._inputs(manifest)
        files_dir = self._paths.plugin_files / entry.id
        request = {
            **given,
            "settings": inputs.settings,
            "context": inputs.context,
            "previous": self._workers[entry.id].state.data,
            "kept": self.kept.get(entry.id),
            "files_dir": str(files_dir),
            "plugin_dir": str(entry.directory),
            "online": self.online(),
            "allowed": list(inputs.allowed),
            **self.access.extras(inputs),
        }
        own = values.own_hosts(manifest, inputs.settings) if hosts is None else hosts
        job = Job(entry.directory, function, request, manifest.network, files_dir, own)
        if not self._searches.acquire(blocking=False):
            raise SearchBusyError(f"{SEARCHES_AT_ONCE} searches are running")
        try:
            return self._executor.run(job)
        finally:
            self._searches.release()

    def file(self, identifier: str, name: str) -> Path | None:
        """Return the path of a file a data part stored, or None if there is no such file.

        The name is never used as a path: it must be a plain file name, and what it names
        must be a regular file directly in the plugin's directory (no link out of it). The
        data part may swap it at any moment after this look, so the one that counts is made
        on the opened file (`open_regular`).
        """
        if identifier not in self._workers or not FILE_NAME.fullmatch(name):
            return None
        path = self._paths.plugin_files / identifier / name
        return path if path.is_file() and not path.is_symlink() else None

    def network_restored(self) -> None:
        """Repeat now what failed, is incomplete or waited for the network."""
        for worker in self._workers.values():
            worker.retry()

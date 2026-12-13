"""Checks one plugin without the tablet: its description, its files, its data part in the starter.

The part of `./check-plugin <id>` that needs neither Qt nor Docker (see that file for the
whole). Everything is read from the folder of the plugin. Nothing in here names a plugin.

A plugin may bring `tests/request.json` with the request its data part is tried with:
`{"settings": {...}, "context": {...}, "previous": ..., "kept": ...}`, every part optional.
What is missing is filled with the defaults of plugin.json and the example place Berlin. The
data part is granted every permission it names under `uses`.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from display.tests import mock_views
from service.frame_service.plugins import values
from service.frame_service.plugins.declarations import CONTEXT_FIELDS, PERMISSIONS
from service.frame_service.plugins.executor import Executor, Job, Outcome
from service.frame_service.plugins.manifest import (
    FILE_NAME,
    Manifest,
    ManifestError,
    load_manifest,
)
from service.frame_service.plugins.results import ResultError, check_fetch
from service.frame_service.plugins.setting_specs import SettingSpec

CONTEXT = {
    "place": {"name": "Berlin", "lat": 52.52, "lon": 13.405},
    "country": "DE",
    "night": {"enabled": True, "from": "23:00", "until": "07:00"},
}
LANGUAGE = "de"
REQUEST_FILE = "tests/request.json"
EXAMPLE_FILE = "tests/data/example.json"
# What goes onto the device (everything but the tests): pictures and shaders included.
FOLDER_LIMIT_BYTES = 16 * 1024 * 1024
LARGE_FILE_BYTES = 1024 * 1024
NOT_ON_THE_DEVICE = {"tests", "__pycache__"}
# A file above this size that is no code is data the plugin brings along: it names its origin.
LICENSED_FROM_BYTES = 100 * 1024
# Errors that are a mistake in the code of the data part, whether a host was refused or not.
CODE_ERRORS = {
    "AssertionError",
    "AttributeError",
    "ImportError",
    "IndexError",
    "KeyError",
    "ModuleNotFoundError",
    "NameError",
    "RecursionError",
    "TypeError",
    "UnboundLocalError",
    "ZeroDivisionError",
}
# A large JSON file is data (a table of towns, a recorded answer): plugin.json stays below 64 kB.
CODE_SUFFIXES = {".py", ".qml", ".js", ".frag", ".qsb", ".md"}


@dataclass
class Findings:
    """What a check found: lines to print, and whether anything is wrong."""

    lines: list[str] = field(default_factory=list)
    failed: bool = False

    def say(self, line: str) -> None:
        """Add a line that only informs."""
        self.lines.append(f"  {line}")

    def fault(self, line: str) -> None:
        """Add a line that says what is wrong."""
        self.lines.append(f"  FAULT: {line}")
        self.failed = True


def _json(path: Path, findings: Findings) -> Any:
    """Return the content of a JSON file, None (with a fault) if it cannot be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        findings.fault(f"{path.name} cannot be read: {error}")
        return None


def _check_files(directory: Path, manifest: Manifest, findings: Findings) -> None:
    """Say what a plugin of this description has to bring and does not."""
    has_source = manifest.has_source
    wanted = {
        "Card.qml": "the small card",
        "README.md": "source and its terms, settings, shape of `data`",
    }
    if manifest.detail:
        wanted["Detail.qml"] = '"detail": true promises a large view'
    if has_source:
        wanted[EXAMPLE_FILE] = "example `data` for the layout check and the pictures"
    for name, purpose in wanted.items():
        if not (directory / name).is_file():
            findings.fault(f"{name} is missing ({purpose})")
    if (directory / "Detail.qml").is_file() and not manifest.detail:
        findings.fault('Detail.qml is there but plugin.json does not say "detail": true')
    tests = directory / "tests"
    if has_source and not list(tests.glob("test_*.py")):
        findings.fault("tests/test_*.py is missing (tests of the data part)")
    if not list(tests.glob("tst_*.qml")):
        findings.fault("tests/tst_*.qml is missing (tests of the display part)")


def _device_files(directory: Path) -> dict[Path, int]:
    """Return what of a plugin goes onto the device: path inside the plugin -> bytes."""
    files = [path.relative_to(directory) for path in directory.rglob("*") if path.is_file()]
    kept = [name for name in files if not NOT_ON_THE_DEVICE & set(name.parts)]
    return {name: (directory / name).stat().st_size for name in kept}


def _check_size(sizes: dict[Path, int], findings: Findings) -> None:
    """A plugin is small: its folder without the tests holds at most 16 MB."""
    for name, size in sizes.items():
        if size > LARGE_FILE_BYTES:
            findings.say(f"note: {name} has {size // 1024} kB. Is it loaded at the size shown?")
    total = sum(sizes.values())
    if total > FOLDER_LIMIT_BYTES:
        findings.fault(f"the folder without tests has {total // 1024} kB, allowed are 16384")


def _setting_texts(spec: SettingSpec, what: str) -> dict[str, dict[str, str]]:
    """Return the texts of one setting by what they are, those of the fields of a list included."""
    texts = {f"label of {what}": spec.label}
    for option in spec.options:
        texts[f"option {option['value']} of {what}"] = option["label"]
    for inner in spec.fields:
        texts.update(_setting_texts(inner, f"field {inner.key} of {what}"))
    return texts


def _check_licenses(
    directory: Path, manifest: Manifest, sizes: dict[Path, int], findings: Findings
) -> None:
    """Data and pictures a plugin brings along name where they come from (`licenses`)."""
    named = [Path(entry["file"]) for entry in manifest.licenses]
    for what in named:
        if not (directory / what).exists():
            findings.fault(f"licenses: there is no {what} in the plugin")
    for name, size in sizes.items():
        code = name.suffix.lower() in CODE_SUFFIXES
        covered = any(what == name or what in name.parents for what in named)
        if size > LICENSED_FROM_BYTES and not code and not covered:
            findings.fault(
                f"{name} has {size // 1024} kB and no entry under `licenses` in plugin.json "
                "(origin and licence of data the plugin brings along)"
            )


def _describe_declarations(manifest: Manifest, findings: Findings) -> None:
    """Say what the plugin declares beyond its settings, so that it can be read at a glance."""
    findings.say(f"uses: {', '.join(manifest.uses) or 'nothing of the frame'}")
    if manifest.has_source:
        every = f"every {manifest.interval_s} s"
        rhythm = every if manifest.interval_s else "at the start, on changes and when it says"
        if manifest.live_interval_s:
            rhythm += f", every {manifest.live_interval_s} s while its large view is open"
        if manifest.network_optional:
            rhythm += ", also without a way into the network"
        findings.say(f"fetched: {rhythm}")
    if manifest.reveals:
        keys = ", ".join(manifest.reveals)
        findings.say(f"reveals the secrets: {keys}. Its data and files stay on the device")
    if manifest.area:
        south, west, north, east = manifest.area
        findings.say(f"area: south {south:g}, west {west:g}, north {north:g}, east {east:g}")
    for entry in manifest.licenses:
        findings.say(f"brings along: {entry['file']} from {entry['source']}")
        if not entry["what"].get(LANGUAGE):
            findings.fault(f"licenses: {entry['file']} has no text for '{LANGUAGE}' under `what`")


def _describe_listing(directory: Path, manifest: Manifest, findings: Findings) -> None:
    """Say where the settings list the plugin and what its content covers."""
    raw = _json(directory / FILE_NAME, findings)
    if isinstance(raw, dict) and "category" not in raw:
        findings.say(f"note: no `category`, the settings list it under {manifest.category}")
    else:
        findings.say(f"listed under: {manifest.category}")
    if manifest.content_languages:
        findings.say(f"content in: {', '.join(manifest.content_languages)}")
    if manifest.coverage:
        findings.say(f"coverage: {manifest.coverage.get(LANGUAGE, '')}")
    if manifest.source_countries:
        findings.say(f"sources of its own for: {', '.join(manifest.source_countries)}")
    if manifest.regions:
        countries = ", ".join(manifest.regions)
        findings.say(f"note: regions {countries}, in another country it cannot be switched on")
    if manifest.area:
        findings.say("note: area, with a place outside it the plugin cannot be switched on")


def _check_texts(manifest: Manifest, findings: Findings) -> None:
    """Every text of the description has to exist in the language of the frame."""
    texts = {"name": manifest.name}
    if manifest.coverage:
        texts["coverage"] = manifest.coverage
    for spec in manifest.settings:
        texts.update(_setting_texts(spec, f"setting {spec.key}"))
    for what, text in texts.items():
        if not text.get(LANGUAGE):
            findings.fault(f"{what} has no text for '{LANGUAGE}'")
    if not manifest.summary.get(LANGUAGE):
        findings.say("note: no `summary`, the settings show no sentence about the plugin")
    if manifest.icon is None:
        findings.say("note: no `icon`, the settings show a neutral tile")


def _kind(spec: SettingSpec) -> str:
    """Return the type of a setting as the summary names it: "list (text, date without year)"."""
    if spec.type == "list":
        return f"list ({', '.join(_kind(field) for field in spec.fields)})"
    return "date without year" if spec.type == "date" and not spec.year else spec.type


def _check_credits(manifest: Manifest, findings: Findings) -> None:
    """A plugin that asks hosts says where its data come from (shown on the page "Über")."""
    if manifest.network and not manifest.credits:
        findings.fault("`credits` is missing: a plugin that asks hosts names its sources")
    for credit in manifest.credits:
        if not credit["what"].get(LANGUAGE):
            findings.fault(f"credit of {credit['source']} has no text for '{LANGUAGE}'")


def check_description(directory: Path) -> tuple[Manifest | None, Findings]:
    """Check plugin.json and the files that belong to it. Return the description if it holds."""
    findings = Findings()
    try:
        manifest = load_manifest(directory)
    except ManifestError as error:
        findings.fault(f"plugin.json: {error}")
        return None, findings
    sizes = _device_files(directory)
    _check_files(directory, manifest, findings)
    _check_size(sizes, findings)
    _check_licenses(directory, manifest, sizes, findings)
    _check_texts(manifest, findings)
    _check_credits(manifest, findings)
    try:
        views = mock_views.views(directory)
    except mock_views.ViewsError as error:
        findings.fault(str(error))
        views = []
    kinds = ", ".join(_kind(spec) for spec in manifest.settings) or "none"
    findings.say(f"id {manifest.id}, version {manifest.version}, settings: {kinds}")
    _describe_declarations(manifest, findings)
    _describe_listing(directory, manifest, findings)
    findings.say(f"views for layout check and pictures: {', '.join(v['name'] for v in views)}")
    return manifest, findings


def example_request(directory: Path, manifest: Manifest, findings: Findings) -> dict[str, Any]:
    """Return the request the data part is tried with (tests/request.json over the defaults)."""
    given: Any = {}
    if (directory / REQUEST_FILE).is_file():
        given = _json(directory / REQUEST_FILE, findings)
    given = given if isinstance(given, dict) else {}
    stored = given.get("settings") if isinstance(given.get("settings"), dict) else {}
    everything = {**CONTEXT, "language": LANGUAGE, **(given.get("context") or {})}
    return {
        "settings": values.complete(manifest, stored),
        "context": {name: everything.get(name) for name in manifest.uses if name in CONTEXT_FIELDS},
        "previous": given.get("previous"),
        "changed": False,
        "kept": given.get("kept"),
        "allowed": [name for name in manifest.uses if name in PERMISSIONS],
    }


def _run(
    directory: Path, request: dict[str, Any], network: tuple[str, ...], online: bool
) -> Outcome:
    with tempfile.TemporaryDirectory() as folder:
        files_dir = Path(folder) / "files"
        executor = Executor(test=True, scratch=Path(folder) / "scratch")
        surroundings = {"files_dir": str(files_dir), "plugin_dir": str(directory), "online": online}
        full = {**request, **surroundings}
        return executor.run(Job(directory, "fetch", full, network, files_dir))


def _describe_result(directory: Path, result: dict[str, Any], findings: Findings) -> None:
    try:
        checked = check_fetch(result)
    except ResultError as error:
        findings.fault(f"the result of fetch is not usable: {error}")
        return
    if checked.setup is not None:
        findings.say(f"fetch answers setup: {checked.setup}")
        return
    data = checked.data or {}
    size = len(json.dumps(data, ensure_ascii=False).encode())
    findings.say(f"fetch answers data with {', '.join(sorted(data)) or 'no fields'} ({size} bytes)")
    example = directory / EXAMPLE_FILE
    expected = _json(example, findings) if example.is_file() else None
    if isinstance(expected, dict) and set(expected) != set(data):
        differing = sorted(set(expected) ^ set(data))
        findings.fault(f"{EXAMPLE_FILE} and the data part disagree about the fields {differing}")


def _failed_for_want_of_network(outcome: Outcome) -> bool:
    """Tell whether a run without network failed because a host was refused, not by a mistake."""
    kind = (outcome.error or "").split(":", 1)[0].strip()
    return bool(outcome.denied) and kind not in CODE_ERRORS


def check_data_part(directory: Path, manifest: Manifest, online: bool = False) -> Findings:
    """Run `fetch` once in the real starter of the service, with the limits of the service.

    Without `online` the starter lets the data part reach no host at all, so no source is
    asked. A data part that needs one is then only shown to fail cleanly.
    """
    findings = Findings()
    if not manifest.has_source:
        findings.say("no data part (no source.py): nothing to run")
        return findings
    request = example_request(directory, manifest, findings)
    outcome = _run(directory, request, manifest.network if online else (), online)
    if outcome.result is not None:
        _describe_result(directory, outcome.result, findings)
    elif outcome.not_loadable:
        findings.fault(f"source.py cannot be loaded: {outcome.error}")
    elif online or not manifest.network or not _failed_for_want_of_network(outcome):
        findings.fault(f"fetch failed: {outcome.error}")
    else:
        hosts = ", ".join(outcome.denied) or "none reached"
        findings.say(f"fetch needs its source and failed cleanly without it ({outcome.error})")
        findings.say(f"hosts it wanted: {hosts}. Run with --online to ask the real source")
    undeclared = [host for host in outcome.denied if online]
    if undeclared:
        findings.fault(f"hosts missing under `network` in plugin.json: {', '.join(undeclared)}")
    return findings

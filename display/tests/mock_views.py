"""What each plugin brings for the checks of the display: example `data` and its views.

Part of display/tests/mock_service.py (see there). Nothing in here names a plugin: whatever
lies in `plugins/` is found. A plugin describes itself in its own folder:

    plugins/<id>/tests/data/example.json   example `data` in the shape of its README
    plugins/<id>/tests/data/<name>.json    further examples (no place, breaking news ...)
    plugins/<id>/tests/views.json          optional: {"settings": {...}, "views": [...]}

`settings` are the settings of the example state where they differ from the defaults of
plugin.json (a secret is `true` or `false`, as a display sees it). A view is what the layout
check looks at and what a picture is taken of:

    {"name": "no-place", "data": "no-place", "open": false, "controls": false,
     "settings": {...}, "status": "ok", "message": null, "state": {...}}

Only `name` is required. `data` names a file of tests/data (default `example`), `open` shows
the large view, `controls` the control buttons, `state` changes the sections of the state
(device, context, slideshow, layout). Without `views` a plugin has the views `card` and, if
it has a large view, `large` and `large-controls`.

    python3 -m display.tests.mock_views <id>      the views of plugins/<id> as <id>-<name>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
PLUGINS = REPO / "plugins"
EXAMPLE = "example"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
VIEW_KEYS = {"name", "data", "open", "controls", "settings", "status", "message", "state"}


class ViewsError(ValueError):
    """The file tests/views.json of a plugin is not usable. The message says why."""


def plugin_folders(root: Path = PLUGINS) -> list[Path]:
    """Return the folders in `plugins/` that hold a plugin with a card, by name."""
    return sorted(
        folder
        for folder in root.iterdir()
        if (folder / "plugin.json").is_file() and (folder / "Card.qml").is_file()
    )


def read_data(folder: Path, name: str = EXAMPLE) -> Any:
    """Return an example `data` of a plugin (tests/data/<name>.json), None if there is none."""
    if not NAME.fullmatch(name):
        return None
    path = folder / "tests" / "data" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def described(folder: Path) -> dict[str, Any]:
    """Return the checked content of a plugin's tests/views.json ({} without the file).

    Raises:
        ViewsError: The file is there but not usable.
    """
    path = folder / "tests" / "views.json"
    if not path.is_file():
        return {}
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ViewsError(f"{folder.name}: tests/views.json is not valid JSON") from error
    usable = isinstance(content, dict) and isinstance(content.get("settings", {}), dict)
    if not usable or not isinstance(content.get("views", []), list):
        raise ViewsError(
            f"{folder.name}: tests/views.json needs an object `settings`, a list `views`"
        )
    for view in content.get("views", []):
        _check_view(folder, view)
    names = [view["name"] for view in content.get("views", [])]
    if len(set(names)) != len(names):
        raise ViewsError(f"{folder.name}: tests/views.json names a view twice")
    return dict(content)


def _check_view(folder: Path, view: Any) -> None:
    if not isinstance(view, dict) or not NAME.fullmatch(str(view.get("name", ""))):
        raise ViewsError(f"{folder.name}: a view needs a name of small letters, digits and hyphens")
    unknown = set(view) - VIEW_KEYS
    if unknown:
        raise ViewsError(f"{folder.name}: view {view['name']} has unknown keys {sorted(unknown)}")
    data = str(view.get("data", EXAMPLE))
    if "data" in view and read_data(folder, data) is None:
        raise ViewsError(
            f"{folder.name}: view {view['name']} names tests/data/{data}.json, missing"
        )


def example_settings(folder: Path) -> dict[str, Any]:
    """Return the settings of the example state that differ from the defaults. {} if unusable."""
    try:
        settings: dict[str, Any] = described(folder).get("settings", {})
    except ViewsError:
        return {}  # told by `views()`, which every check of the plugin's views calls
    return settings


def _default_views(folder: Path) -> list[dict[str, Any]]:
    views: list[dict[str, Any]] = [{"name": "card"}]
    try:
        description = json.loads((folder / "plugin.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ViewsError(f"{folder.name}: plugin.json cannot be read") from error
    if isinstance(description, dict) and description.get("detail") is True:
        views += [{"name": "large", "open": True}]
        views += [{"name": "large-controls", "open": True, "controls": True}]
    return views


def _view(plugin_id: str, view: dict[str, Any]) -> dict[str, Any]:
    """Return a view in the form the checks use: what to show and the scenario of the mock."""
    changes: dict[str, Any] = {"enabled": True}
    if "data" in view:
        changes["data_file"] = view["data"]
    changes.update({key: view[key] for key in ("settings", "status", "message") if key in view})
    if view.get("status") not in (None, "ok", "stale"):
        changes["data"] = None
    return {
        "plugin": plugin_id,
        "name": view["name"],
        "tag": f"{plugin_id}-{view['name']}",
        "open": view.get("open") is True,
        "controls": view.get("controls") is True,
        "scenario": {"plugins": {plugin_id: changes}, "state": view.get("state", {})},
    }


def views(folder: Path) -> list[dict[str, Any]]:
    """Return the views of the plugin in a folder. Raises ViewsError if they are not usable."""
    listed = described(folder).get("views") or _default_views(folder)
    return [_view(folder.name, view) for view in listed]


def _views_or_fault(folder: Path) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        return views(folder), []
    except ViewsError as error:
        return [], [str(error)]


def all_views(root: Path = PLUGINS) -> dict[str, Any]:
    """Return the views of every plugin in `plugins/`, and what is wrong with their files."""
    results = [_views_or_fault(folder) for folder in plugin_folders(root)]
    return {
        "views": [view for found, _ in results for view in found],
        "faults": [fault for _, faults in results for fault in faults],
    }


def main() -> int:
    """Print the views of the plugin named on the command line as <id>-<name>, one per line."""
    try:
        print("\n".join(view["tag"] for view in views(PLUGINS / sys.argv[1])))
    except ViewsError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())


def moment_cases() -> Any:
    """Return the table of cases of the moment rows (tests/moment_cases.json).

    The test of the display cannot read files, so it asks the mock for the table.
    """
    return json.loads((REPO / "tests/moment_cases.json").read_text(encoding="utf-8"))

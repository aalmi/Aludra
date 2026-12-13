"""The catalog: which plugins exist on this device.

Bundled plugins lie in the write-protected system and come with updates. Plugins of the
user lie in the data area. A directory whose description is not valid is listed all the
same, with the reason, so that the settings can show it as faulty.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .. import journal
from .manifest import ID, SOURCE_NAME, Manifest, ManifestError, load_manifest

BUILTIN, USER = "builtin", "user"


@dataclass(frozen=True)
class CatalogEntry:
    """One plugin directory: either a checked description or the reason it is unusable."""

    id: str
    origin: str
    directory: Path
    manifest: Manifest | None
    fault: str | None

    @property
    def has_source(self) -> bool:
        """Tell whether the plugin has a data part."""
        return self.manifest is not None and self.manifest.has_source

    @property
    def source(self) -> Path:
        """Return the path of the data part."""
        return self.directory / SOURCE_NAME


def _entry(directory: Path, origin: str) -> CatalogEntry:
    try:
        manifest = load_manifest(directory)
    except ManifestError as error:
        journal.log(f"plugin {directory.name}: not loaded: {error}")
        return CatalogEntry(directory.name, origin, directory, None, str(error))
    except Exception as error:  # noqa: BLE001 - one description must never stop all plugins
        # A value no check foresaw. The catalog is read when the service starts: an error
        # here would keep the whole frame from starting over one file of one plugin.
        fault = f"the description cannot be checked ({type(error).__name__})"
        journal.log(f"plugin {directory.name}: not loaded: {fault}")
        return CatalogEntry(directory.name, origin, directory, None, fault)
    return CatalogEntry(manifest.id, origin, directory, manifest, None)


def _directories(root: Path) -> list[Path]:
    try:
        found = [path for path in root.iterdir() if path.is_dir() and ID.fullmatch(path.name)]
    except OSError as error:
        journal.note(f"plugins in {root}", error, missing_ok=True)  # the user added none yet
        return []
    return sorted(found)


def read_catalog(builtin: Path, user: Path) -> dict[str, CatalogEntry]:
    """Return all plugins by id. A bundled plugin wins over one of the user with the same id."""
    catalog: dict[str, CatalogEntry] = {}
    for root, origin in ((builtin, BUILTIN), (user, USER)):
        for directory in _directories(root):
            if directory.name in catalog:
                journal.log(f"plugin {directory.name}: the name is taken by a bundled plugin")
                continue
            catalog[directory.name] = _entry(directory, origin)
    return catalog

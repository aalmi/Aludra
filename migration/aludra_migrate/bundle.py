"""The files the owner copies onto the device, and putting them in place before the switch.

The bundle (build/migration_bundle.py) holds `manifest.json`, the tool itself
(`aludra-migrate`) and `files/`, laid out as on the device: rootfs/, the program, the built
display. The manifest names every file with its checksum and mode. Nothing is installed from a
bundle that does not match it.

Where a file goes decides when it is placed:

- the program trees (`/usr/local/lib/aludra`, `/usr/local/share/aludra`), the scripts in
  /usr/local/bin and the unit files: at prepare. Nothing of the old state uses them. A unit
  does nothing until it is enabled.
- every other file below /etc (drop-ins, networks, udev rules): at the switch. Programs of the
  old state read these folders as well. Their new content, and what was there before, wait in
  the state folder of the migration (`switch.py` puts them in place).
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from . import layout, switch
from .host import Host, MigrationError, sync_directory

MANIFEST, FILES, TOOL = "manifest.json", "files", "aludra-migrate"
FORMAT = 1
CHUNK = 1024 * 1024
SHOWN = 5  # files named when the bundle does not match


@dataclass(frozen=True)
class Bundle:
    """An unpacked bundle: where it lies, its version and its files (path -> checksum, mode)."""

    folder: Path
    version: str
    tool: str
    files: dict[str, tuple[str, int]]

    def source(self, path: str) -> Path:
        """Return where a file of the bundle lies (path relative to the root of the device)."""
        return self.folder / FILES / path


def checksum(path: Path) -> str:
    """Return the SHA-256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def load(folder: Path) -> Bundle:
    """Read the manifest of the bundle in `folder`."""
    try:
        content = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise MigrationError(f"no bundle in {folder} ({MANIFEST}: {error})") from error
    if not isinstance(content, dict) or content.get("format") != FORMAT:
        raise MigrationError(f"{folder / MANIFEST} is not a manifest of format {FORMAT}")
    try:
        files = {
            str(path): (str(entry["sha256"]), int(entry["mode"]))
            for path, entry in content["files"].items()
        }
        return Bundle(folder, str(content["version"]), str(content["tool"]), files)
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise MigrationError(f"{folder / MANIFEST} is incomplete or damaged ({error!r})") from error


def verify(bundle: Bundle) -> None:
    """Check every file of the bundle against the manifest. Raise if one differs or is extra."""
    wrong = [
        path
        for path, (expected, _) in sorted(bundle.files.items())
        if not bundle.source(path).is_file() or checksum(bundle.source(path)) != expected
    ]
    base = bundle.folder / FILES
    present = {str(p.relative_to(base)) for p in base.rglob("*") if p.is_file() or p.is_symlink()}
    wrong += sorted(present - bundle.files.keys())
    if not (bundle.folder / TOOL).is_file() or checksum(bundle.folder / TOOL) != bundle.tool:
        wrong.append(TOOL)
    if wrong:
        shown = ", ".join(wrong[:SHOWN]) + (" ..." if len(wrong) > SHOWN else "")
        raise MigrationError(f"the bundle does not match its manifest: {shown}")


def _tree_of(path: str) -> str | None:
    for tree in layout.PROGRAM_TREES:
        if ("/" + path).startswith(tree + "/"):
            return tree
    return None


def switched_paths(bundle: Bundle) -> list[str]:
    """Return the files of the bundle that are placed at the switch (paths on the device)."""
    return sorted(
        "/" + path
        for path in bundle.files
        if path.startswith("etc/") and not ("/" + path).startswith(layout.EARLY_IN_ETC)
    )


def early_paths(bundle: Bundle) -> list[str]:
    """Return the single files of the bundle that are placed at prepare."""
    switched = set(switched_paths(bundle))
    return sorted(
        "/" + path for path in bundle.files if _tree_of(path) is None and "/" + path not in switched
    )


def _fill(bundle: Bundle, tree: str, target: Path) -> None:
    """Copy the files of one program tree into the empty folder `target`."""
    prefix = tree.lstrip("/") + "/"
    for path, (_, mode) in sorted(bundle.files.items()):
        if path.startswith(prefix):
            placed = target / path[len(prefix) :]
            placed.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(bundle.source(path), placed)
            placed.chmod(mode)
    sync_directory(target.parent)


def install_trees(host: Host, bundle: Bundle) -> None:
    """Put the program trees in place, each whole: built aside, then renamed into place."""
    for tree in layout.PROGRAM_TREES:
        staged, aside = tree + layout.STAGING, tree + layout.ASIDE
        host.remove_tree(staged)
        host.remove_tree(aside)
        host.change(f"copy the bundle's {tree}", partial(_fill, bundle, tree, host.path(staged)))
        if host.path(tree).exists():
            host.rename(tree, aside)
        host.rename(staged, tree)
        host.remove_tree(aside)


def placed(host: Host) -> list[str]:
    """Return the single files an earlier prepare put in place ([] before the first)."""
    try:
        text = host.path(layout.PLACED).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    return [line for line in text.splitlines() if line.startswith("/")]


def install_files(host: Host, bundle: Bundle) -> None:
    """Put the scripts and unit files in place, the tool and the unit that resumes a switch.

    A file an earlier prepare placed from another bundle that this one does not have is
    removed. The list of placed files names every file before it is placed, so that a cut
    leaves none that a later prepare would not know of.
    """
    earlier, now = placed(host), early_paths(bundle)
    host.write(layout.PLACED, "".join(f"{path}\n" for path in sorted({*earlier, *now})))
    for path in now:
        _, mode = bundle.files[path.lstrip("/")]
        host.place(path, bundle.source(path.lstrip("/")).read_bytes(), mode)
    for path in sorted(set(earlier) - set(now)):
        host.remove(path)
    host.write(layout.PLACED, "".join(f"{path}\n" for path in now))
    host.place(layout.INSTALLED_TOOL, (bundle.folder / TOOL).read_bytes(), 0o755)
    resume = f"{layout.SYSTEM_UNITS}/{layout.RESUME_UNIT}"
    host.place(resume, layout.RESUME_UNIT_TEXT.encode(), 0o644)


def old_switched(host: Host) -> list[str]:
    """Return the configuration files of the old state that leave with the switch."""
    found = set()
    for pattern in layout.OLD_SWITCHED:
        found |= {"/" + str(p.relative_to(host.root)) for p in host.root.glob(pattern.lstrip("/"))}
    return sorted(found)


def store_switched(host: Host, bundle: Bundle) -> None:
    """Keep the new content of the switched files and what the old state has there now.

    What an earlier prepare kept for a file that neither this bundle nor the old state
    switches is dropped: the switch would otherwise place, or remove, that file.
    """
    new_paths = switched_paths(bundle)
    wanted = {*new_paths, *old_switched(host), *switch.KEPT_ALWAYS}
    for path in sorted(set(switch.kept_paths(host)) - wanted):
        switch.drop(host, path)
    for path in sorted({*new_paths, *old_switched(host)}):
        source = path.lstrip("/")
        if path in new_paths:
            switch.keep(host, path, (bundle.source(source).read_bytes(), bundle.files[source][1]))
        else:
            switch.keep(host, path, None)


def compile_program(host: Host) -> None:
    """Compile the Python of the program now: on the write-protected system Python cannot."""
    folders = [
        str(host.path(folder)) for folder in (layout.NEW_SERVICE_PACKAGE, layout.NEW_PLUGINS)
    ]
    host.run("python3", "-m", "compileall", "-q", "--invalidation-mode", "unchecked-hash", *folders)

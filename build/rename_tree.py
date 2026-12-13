"""Planning and carrying out the rename of a whole checkout (build/rename-project.py).

The files are those git tracks. Untracked files (an own Wi-Fi file, built images) stay as they
are. A plan is made first and checked as a whole: nothing is written while a single target path, or
a folder on its way, already exists as something else. Then the files are moved with `git mv`
and the texts written at their new place. Links are never read or written through: the tool
moves a link itself and reports it, and it touches no file whose real place is outside the tree.
"""

from __future__ import annotations

import fnmatch
import os
import shutil
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from build.rename_rules import (
    KEEP_MARKER,
    KEEP_REASON,
    KEPT_PATHS,
    OLD,
    PICTURES,
    PRIVATE,
    PRIVATE_REASON,
)
from build.rename_text import UNUSUAL, Finding, Rewriter, new_path

SYMLINK_MODE = "120000"
SHOWN = 4  # files named where the new name stands already


class TreeError(Exception):
    """The folder cannot be renamed: no checkout, or not its top."""


@dataclass
class Plan:
    """Everything a rename would change, and what it leaves for a person to do."""

    edits: dict[str, str] = field(default_factory=dict)
    moves: list[tuple[str, str]] = field(default_factory=list)
    files_by_type: Counter[str] = field(default_factory=Counter)
    replaced_by_type: Counter[str] = field(default_factory=Counter)
    skipped: Counter[str] = field(default_factory=Counter)
    kept: list[Finding] = field(default_factory=list)
    ambiguous: list[Finding] = field(default_factory=list)
    warnings: list[Finding] = field(default_factory=list)
    pictures: list[str] = field(default_factory=list)
    binary: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)


def git(root: Path, *words: str) -> str:
    """Run git in `root` and return what it prints. Raise TreeError if it fails."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *words], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        raise TreeError(f"git {words[0]} in {root}: {detail.strip()}") from error
    return result.stdout


def check_root(root: Path) -> None:
    """Raise TreeError unless `root` is the top of a git checkout.

    The paths of the rules start at the top. From a folder below it the tool would see its
    own files under other names and rewrite them.
    """
    top = Path(git(root, "rev-parse", "--show-toplevel").strip()).resolve()
    if top != root.resolve():
        raise TreeError(f"{root} is not the top of its checkout ({top}), give --root {top}")


def changed_files(root: Path) -> list[str]:
    """Return the tracked files with changes not committed (git status, untracked left out)."""
    return git(root, "status", "--porcelain", "--untracked-files=no").splitlines()


def tracked(root: Path) -> list[tuple[str, str]]:
    """Return (mode, path) of every file git tracks below `root`."""
    output = git(root, "ls-files", "-s", "-z")
    entries = []
    for entry in output.split("\0"):
        if entry:
            info, path = entry.split("\t", 1)
            entries.append((info.split()[0], path))
    return entries


def kept_path(path: str, with_internal: bool) -> str:
    """Return why a path is left alone, or an empty text if it is renamed."""
    for rule in KEPT_PATHS:
        if fnmatch.fnmatchcase(path, rule.pattern):
            return rule.reason
    if not with_internal and path.split("/", 1)[0] == PRIVATE:
        return PRIVATE_REASON
    return ""


def kind(path: str) -> str:
    """Return the type of a file for the summary: its suffix, or the folder of a script."""
    name = path.rsplit("/", 1)[-1]
    suffix = Path(name).suffix.lower()
    if suffix:
        return suffix
    return "script" if "/" in path else name


def inside(root: Path, path: str) -> bool:
    """Tell whether a file is no link and really lies in the tree (no linked folder on its way)."""
    place = root / path
    return not place.is_symlink() and place.resolve().is_relative_to(root.resolve())


def plan_rename(root: Path, rewriter: Rewriter, with_internal: bool) -> Plan:
    """Read every tracked file and plan what the rename changes."""
    plan = Plan()
    for mode, path in tracked(root):
        reason = kept_path(path, with_internal)
        if reason:
            plan.skipped[reason] += 1
            continue
        if path.lower().endswith(PICTURES):
            plan.pictures.append(path)
        target = new_path(path, rewriter)
        if target != path:
            plan.moves.append((path, target))
        if mode == SYMLINK_MODE or (root / path).is_symlink():
            if OLD.lower() in str((root / path).readlink()).lower():
                plan.notes.append(f"{path}: a link whose target holds the old name")
            continue
        if not inside(root, path):
            plan.notes.append(f"{path}: lies outside the tree through a link, left alone")
            continue
        plan_text(root, path, rewriter, plan)
    check_moves(root, plan)
    return plan


def plan_text(root: Path, path: str, rewriter: Rewriter, plan: Plan) -> None:
    """Plan the new text of one file, or note it as binary if it holds the name."""
    data = (root / path).read_bytes()
    if OLD.lower().encode() not in data.lower():
        return
    if KEEP_MARKER.encode() in data:
        plan.skipped[KEEP_REASON] += 1
        plan.moves = [move for move in plan.moves if move[0] != path]
        return
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        plan.binary.append(path)
        return
    if "\0" in text:
        plan.binary.append(path)
        return
    result = rewriter.rewrite(path, text)
    plan.kept += result.kept
    plan.ambiguous += result.ambiguous
    plan.warnings += result.warnings
    if result.text != text:
        plan.edits[path] = result.text
        plan.files_by_type[kind(path)] += 1
        plan.replaced_by_type[kind(path)] += result.replaced


def check_moves(root: Path, plan: Plan) -> None:
    """Note every move whose target, or a folder on its way, is in the way."""
    targets = Counter(target for _, target in plan.moves)
    for source, target in plan.moves:
        if targets[target] > 1:
            plan.conflicts.append(f"{source}: {target} is the target of two files")
        elif os.path.lexists(root / target):
            plan.conflicts.append(f"{source}: {target} exists already")
        else:
            blocked = blocking_folder(root, target)
            if blocked:
                plan.conflicts.append(f"{source}: {blocked} is in the way of {target}")


def blocking_folder(root: Path, target: str) -> str:
    """Return the first folder on the way to `target` that exists as a file or a link."""
    parts = target.split("/")[:-1]
    for end in range(1, len(parts) + 1):
        folder = "/".join(parts[:end])
        place = root / folder
        if place.is_symlink() or (place.exists() and not place.is_dir()):
            return folder
    return ""


def apply_plan(root: Path, plan: Plan) -> None:
    """Move the files with git mv, then write the new texts, then drop folders left empty."""
    moved = dict(plan.moves)
    for source, target in plan.moves:
        (root / target).parent.mkdir(parents=True, exist_ok=True)
        git(root, "mv", "--", source, target)
    for path, text in plan.edits.items():
        place = moved.get(path, path)
        if not inside(root, place):
            raise TreeError(f"{place}: became a link or left the tree, not written")
        (root / place).write_bytes(text.encode("utf-8"))
    folders = {(root / source).parent for source, _ in plan.moves}
    for folder in sorted(folders, key=lambda path: len(path.parts), reverse=True):
        remove_empty(folder, root)


def tidy_python(root: Path, plan: Plan) -> list[str]:
    """Format the rewritten Python files with ruff, return the lines that are still too long.

    A longer name pushes code past the line length, which ruff format folds again. A string
    or a comment it cannot fold: those lines (ruff, E501) are returned for a person to shorten.
    """
    moved = dict(plan.moves)
    paths = [moved.get(path, path) for path in plan.edits if path.endswith(".py")]
    ruff = shutil.which("ruff")
    if not paths:
        return []
    if ruff is None:
        # A note, not a failure: a machine without ruff can still rename, a person formats later.
        print("  note: ruff is not installed, run `ruff format` over the rewritten Python files")
        return []
    subprocess.run([ruff, "format", "--quiet", *paths], cwd=root, check=False)
    lengths = subprocess.run(
        [ruff, "check", "--quiet", "--select", "E501", "--output-format", "concise", *paths],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return [line for line in lengths.stdout.splitlines() if "E501" in line]


def remove_empty(folder: Path, root: Path) -> None:
    """Remove a folder and its parents as long as they are empty, never `root` itself."""
    while folder != root and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def leftovers(root: Path, rewriter: Rewriter, with_internal: bool) -> list[str]:
    """Return the places that still hold the old name and that no rule keeps.

    That is the plan of a second run: it has to be empty after a rename.
    """
    plan = plan_rename(root, rewriter, with_internal)
    places = [f"{path}: would change" for path in sorted(plan.edits)]
    places += [f"{source}: would move to {target}" for source, target in plan.moves]
    places += [
        f"{item.path}:{item.line}: {item.remark}"
        for item in plan.ambiguous
        if item.remark.startswith(UNUSUAL)
    ]
    return places


def new_name_count(root: Path, name: str) -> tuple[int, str]:
    """Return how often the new name stands in the tracked texts already, and where."""
    try:
        output = git(root, "grep", "-I", "-i", "-c", "-F", name.lower(), "--", ".")
    except TreeError:
        return 0, ""  # git grep fails when it finds nothing
    counts = [line.rsplit(":", 1) for line in output.splitlines()]
    shown = ", ".join(path for path, _ in counts[:SHOWN]) + (", ..." if len(counts) > SHOWN else "")
    return sum(int(count) for _, count in counts), shown

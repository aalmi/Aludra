"""Finding the files of the project and telling what kind they are."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PYTHON_SHEBANG = re.compile(r"#!.*\bpython")
SHELL_SHEBANG = re.compile(r"#!\s*(/usr/bin/env\s+)?\S*\b(ba|da)?sh\b")


def git(*arguments: str) -> list[str] | None:
    """Run a git listing command in the project. Return its entries, None outside a checkout."""
    try:
        result = subprocess.run(
            ["git", *arguments, "-z"], cwd=REPO, capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None  # no git, or an unpacked archive instead of a checkout
    return [entry for entry in result.stdout.split("\0") if entry]


def patterns_of(ignore_file: Path, folder: str | None = None) -> list[str]:
    """Return the patterns of one .gitignore, as paths from the root of the project.

    The files of this project use plain patterns only (no "!", no "**"). That is all this
    understands. A pattern with a slash inside holds from its folder, one without anywhere.
    `folder` is the folder the patterns speak about, by default the one of the file.
    """
    patterns = []
    if folder is None:
        folder = ignore_file.parent.relative_to(REPO).as_posix()
    for line in ignore_file.read_text(encoding="utf-8").splitlines():
        pattern = line.strip().rstrip("/")
        if not pattern or pattern.startswith("#"):
            continue
        anchored = "/" in pattern
        prefix = "" if folder == "." else f"{folder}/"
        patterns.append(prefix + pattern.lstrip("/") if anchored else f"{prefix}**/{pattern}")
    return patterns


def ignored(path: str, patterns: list[str]) -> bool:
    """Tell whether a path or one of its folders matches one of the patterns."""
    parts = path.split("/")
    candidates = ["/".join(parts[: end + 1]) for end in range(len(parts))]
    return any(
        fnmatch.fnmatchcase(candidate, pattern)
        or fnmatch.fnmatchcase(candidate, pattern.replace("**/", "", 1))
        for candidate in candidates
        for pattern in patterns
    )


def local_exclude() -> Path | None:
    """Return the ignore list of this one checkout (.git/info/exclude), never published.

    In a worktree `.git` is a file that names the folder of the worktree, and that folder
    names the common one, where info/exclude lives.
    """
    dot_git = REPO / ".git"
    if dot_git.is_file():
        line = dot_git.read_text(encoding="utf-8").strip()
        if not line.startswith("gitdir:"):
            return None
        dot_git = (REPO / line.removeprefix("gitdir:").strip()).resolve()
        common = dot_git / "commondir"
        if common.is_file():
            dot_git = (dot_git / common.read_text(encoding="utf-8").strip()).resolve()
    exclude = dot_git / "info" / "exclude"
    return exclude if exclude.is_file() else None


def walked_files() -> list[str]:
    """Return the files below the project folder that the .gitignore files do not exclude.

    Ignored folders are not entered at all: a checkout holds build trees, node_modules and
    other working copies with far more files than the project itself. Walking from the top
    reads each .gitignore before the folders it speaks about.
    """
    exclude = local_exclude()
    patterns: list[str] = patterns_of(exclude, ".") if exclude else []
    found = []
    for folder, subfolders, names in os.walk(REPO):
        base = Path(folder).relative_to(REPO).as_posix()
        prefix = "" if base == "." else f"{base}/"
        if ".gitignore" in names:
            patterns += patterns_of(Path(folder) / ".gitignore")
        # .git is a folder in a checkout and a file in a worktree
        subfolders[:] = sorted(
            name for name in subfolders if not ignored(prefix + name, patterns) and name != ".git"
        )
        found += [
            prefix + name
            for name in sorted(names)
            if not (prefix == "" and name == ".git") and not ignored(prefix + name, patterns)
        ]
    return found


def project_files() -> list[str]:
    """Return all files of the project: tracked ones and new ones that git does not ignore.

    Outside a git checkout (an unpacked release archive) every file the .gitignore files do
    not exclude.
    """
    names = git("ls-files", "--cached", "--others", "--exclude-standard")
    if names is None:
        names = walked_files()
    return sorted(name for name in names if (REPO / name).is_file())


def tracked_files() -> set[str]:
    """Return the files in the git index (outside a checkout: every file of the project)."""
    names = git("ls-files")
    return set(walked_files() if names is None else names)


def first_line(path: str) -> str:
    """Return the first line of a file, or '' for binary and unreadable files."""
    try:
        with (REPO / path).open(encoding="utf-8") as file:
            return file.readline()
    except (OSError, UnicodeDecodeError):
        return ""


def python_files(files: list[str]) -> list[str]:
    """Return the Python files: *.py and scripts with a Python shebang."""
    return [
        path for path in files if path.endswith(".py") or PYTHON_SHEBANG.match(first_line(path))
    ]


def shell_files(files: list[str]) -> list[str]:
    """Return the shell files: *.sh and scripts with a shell shebang."""
    return [path for path in files if path.endswith(".sh") or SHELL_SHEBANG.match(first_line(path))]

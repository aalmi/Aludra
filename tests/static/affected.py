"""Which parts of ./check a change can affect (`./check --changed`).

The quick parts (lint, size, secrets, licences) always run. A part that runs tests runs when one
of the changed files is something it reads: a rule below names the paths and the parts that
read them, the first rule that fits a path decides. The rules follow what the tests of each part
open, import or start (for example: the unit tests read the documents, the display tools and the
page, the tests of the display start the real service and load every plugin), and where in doubt
they name more parts, not fewer. A path no rule knows affects every part, and so does a change
that cannot be found out (no git, no such base).
"""

from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path

QUICK = ("lint", "size", "secrets", "licences")
TESTS = ("unit", "system", "build", "remote", "display")
ALL = frozenset(TESTS)

# (pattern of fnmatch: `*` also crosses `/`, parts that read what fits). The first fitting wins.
RULES: tuple[tuple[str, frozenset[str]], ...] = (
    # Tests of one part, and the parts that import or read them as well: the system tests use
    # helpers of the build tests and samples of the service tests, the page tests the test
    # plugins of the display, the unit tests the mock of the display (test_display_mock_contract).
    # Their lists of files are also read by the unit test of these rules (test_affected.py).
    ("tests/system/test_card_file_names.py", frozenset({"system", "unit"})),
    # The unit test of the runner counts the jobs of the modules split per test method.
    ("tests/system/test_migration_cut_*", frozenset({"system", "unit"})),
    ("tests/system/*", frozenset({"system"})),
    ("tests/build/test_publish_tree.py", frozenset({"build", "system", "unit"})),
    ("tests/build/*", frozenset({"build", "system"})),
    ("remote/tests/*", frozenset({"remote"})),
    ("service/tests/*", frozenset({"unit", "system"})),
    ("display/tests/plugins/*", frozenset({"display", "unit", "remote"})),
    ("display/tests/*", frozenset({"display", "unit"})),
    # Texts: the unit tests read documents (publication, licences, routes), the system tests
    # the card file names (docs/getting-started.md, card-template/README.md).
    ("*.md", frozenset({"unit", "system"})),
    ("docs/*", frozenset({"unit", "system"})),
    ("website/*", frozenset({"unit", "build"})),
    ("migration/*", frozenset({"system", "build"})),
    # The page goes onto the device (build, migration bundle) and is served by the service.
    ("remote/page/*", frozenset({"unit", "system", "build", "remote"})),
    ("remote/*", frozenset({"unit", "remote", "display"})),
    ("display/*", frozenset({"unit", "system", "build", "display"})),
    ("card-template/*", frozenset({"unit", "system", "build"})),
    ("branding/*", frozenset({"unit", "build", "remote"})),
    (".github/*", frozenset({"build"})),
    # The system tests read the card file names it uses (test_card_file_names.py).
    ("write-stick.sh", frozenset({"build", "system"})),
    ("LICENSE", frozenset({"unit", "build"})),
    ("NOTICE", frozenset({"unit", "build"})),
    ("LICENSES/*", frozenset({"unit", "build"})),
    ("REUSE.toml", frozenset({"unit"})),
    ("eslint.config.mjs", frozenset({"unit"})),
    ("package.json", frozenset({"unit", "remote"})),
    ("package-lock.json", frozenset({"unit", "remote"})),
    ("tests/static/qml_rules.py", frozenset({"unit", "display"})),
    # The publication script runs the history check, its build test copies these files.
    ("tests/static/history.py", frozenset({"unit", "build"})),
    ("tests/static/files.py", frozenset({"unit", "build"})),
    ("tests/static/__init__.py", frozenset({"unit", "build"})),
    ("tests/static/*", frozenset({"unit"})),
    ("check-plugin", frozenset({"unit", "display"})),
    # Everything else the tests share or the device runs: service, plugins, rootfs, build,
    # tests/lib, ./check itself.
    ("service/*", ALL),
    ("plugins/*", ALL),
    ("rootfs/*", ALL),
    ("build/*", ALL),
    ("tests/*", ALL),
    ("check", ALL),
    (".gitignore", ALL),
    ("pyproject.toml", ALL),
)


def parts_for(path: str) -> frozenset[str]:
    """Return the test parts a change of one file (path in the project) can affect."""
    for pattern, parts in RULES:
        if fnmatch.fnmatchcase(path, pattern):
            return parts
    return ALL


def affected(paths: list[str] | None) -> list[str]:
    """Return the parts to run for the changed files, in the order of ./check."""
    tests = ALL if paths is None else frozenset().union(*map(parts_for, paths))
    return [*QUICK, *[part for part in TESTS if part in tests]]


def changed_files(repo: Path, base: str) -> list[str] | None:
    """Return the files changed since the fork point from `base`, or None if git cannot tell.

    Counted are commits, index, working tree and new files that git does not ignore.
    """

    def git(*arguments: str) -> list[str] | None:
        done = subprocess.run(
            ["git", *arguments], cwd=repo, capture_output=True, text=True, check=False
        )
        return done.stdout.splitlines() if done.returncode == 0 else None

    fork = git("merge-base", base, "HEAD")
    if not fork:
        return None
    changed = git("diff", "--name-only", "--no-renames", fork[0])
    new = git("ls-files", "--others", "--exclude-standard")
    if changed is None or new is None:
        return None
    return sorted({*changed, *new})

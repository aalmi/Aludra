#!/usr/bin/env -S python3 -B
"""Renames the project: replaces the name Aludra in every tracked file and path.

Usage:
  build/rename-project.py --name NEW [--dry-run]     what would change, nothing is written
  build/rename-project.py --name NEW --apply         move the files (git mv), write the texts

Options:
  --root DIR          the checkout to rename (default: the one this tool lies in)
  --rename-labels     rename the photo volume ALUDRA and the ext4 label aludra as well,
                      keeping the old names recognized (build/rename_rules.py says why)
  --with-internal     rename in the private working notes too
  --force             apply even with changes to tracked files not committed (no undo then)

--apply needs a clean checkout, so that git reset --hard undoes it. It exits with 1 while a
Python line grew too long (ruff, E501) or an unusual spelling of the old name is left.

Replaced are the spellings Aludra, ALUDRA and aludra, also inside longer names: file names
like aludra-backup, variables like ALUDRA_TEST, units, paths, aludra.local, the Python package
aludra_migrate, Docker images and the repository URL. What stays, and why, is listed in
build/rename_rules.py: the tool itself, the history of the names, names installed tablets
carry where an update does not reach, and the labels unless --rename-labels is given.

The report names the places where grammar depends on the name (elision in French and Italian,
endings) and what a person has to do: pictures, videos, the logo, legal texts, the repository
on GitHub. A second run after --apply changes nothing. docs/renaming.md explains the steps.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build.rename_report import report
from build.rename_rules import name_problem
from build.rename_text import Rewriter
from build.rename_tree import (
    Plan,
    TreeError,
    apply_plan,
    changed_files,
    check_root,
    leftovers,
    new_name_count,
    plan_rename,
    tidy_python,
)

RESTORE = "git reset --hard restores the checkout (it was clean when the rename started)."


def arguments(argv: list[str] | None) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description="Rename the project in every tracked file.")
    parser.add_argument("--name", required=True, help="the new name, as it is written")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="only report (the default)")
    mode.add_argument("--apply", action="store_true", help="write and move the files")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--rename-labels", action="store_true", help="rename the two labels")
    parser.add_argument("--with-internal", action="store_true", help="rename in the private notes")
    parser.add_argument(
        "--force", action="store_true", help="apply even with changes not committed (no undo)"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Plan the rename, report it, and carry it out with --apply."""
    options = arguments(argv)
    problem = name_problem(options.name)
    if problem:
        print(f"rename-project: {problem}", file=sys.stderr)
        return 2
    root = options.root.resolve()
    try:
        check_root(root)
        return run(options, root)
    except TreeError as error:
        print(f"rename-project: {error}", file=sys.stderr)
        return 2


def run(options: argparse.Namespace, root: Path) -> int:
    """Plan, report, and with --apply carry out the rename of the checkout at `root`."""
    rewriter = Rewriter(options.name, options.rename_labels)
    plan = plan_rename(root, rewriter, options.with_internal)
    report(plan, options.rename_labels)
    count, files = new_name_count(root, options.name)
    if count:
        print(f"\nNote: {options.name} stands {count} times in the tree already ({files}).")
        print("A later rename could not tell these places from the renamed ones.")
    if not options.apply:
        print("\nDry run: nothing was written. --apply carries it out.")
        return 1 if plan.conflicts else 0
    if plan.conflicts:
        print("\nNothing was written: a target or a folder on its way exists.", file=sys.stderr)
        return 1
    changed = changed_files(root)
    if changed and not options.force:
        print("\nNothing was written: commit or stash these changes first,", file=sys.stderr)
        print("so that git reset --hard can undo the rename (--force skips this):", file=sys.stderr)
        print("\n".join(f"  {line}" for line in changed[:10]), file=sys.stderr)
        return 1
    return carry_out(options, root, rewriter, plan)


def carry_out(options: argparse.Namespace, root: Path, rewriter: Rewriter, plan: Plan) -> int:
    """Write and move, then report what is still to do. Exit 1 if anything is."""
    try:
        apply_plan(root, plan)
    except (OSError, TreeError) as error:
        print(f"\nrename-project: stopped halfway: {error}", file=sys.stderr)
        print(RESTORE, file=sys.stderr)
        return 1
    long_lines = tidy_python(root, plan)
    for place in long_lines:
        print(f"  too long now: {place}")
    left = leftovers(root, rewriter, options.with_internal)
    print(f"\nWritten: {len(plan.edits)} files, moved: {len(plan.moves)}.")
    for place in left:
        print(f"  still there: {place}")
    return 1 if left or long_lines else 0


if __name__ == "__main__":
    sys.exit(main())

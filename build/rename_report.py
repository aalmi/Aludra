"""The report of build/rename-project.py: summary, ambiguous places, manual work."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Callable

from build.rename_rules import FOLLOW_UPS, LABEL_HISTORY
from build.rename_text import LABEL_COMPAT, LABEL_RENAMED, LABEL_TEST, Finding
from build.rename_tree import Plan

SHOWN_FILES = 4  # files named per warning, the rest is counted (all for the labels)

LABEL_WARNING = """\
WARNING: the labels are renamed. The photo volume of new sticks and the system partition of new
images get the new name. Sticks, cards and tablets made before keep the old one: the places
that recognize a volume now name the new label and the old ones (LABEL_COMPAT). Check every
line below that still holds the old label, and test an old stick with the new build.
The other direction breaks: an aludra-backup installed before the rename looks only for ALUDRA
and FOTOS and does not find a stick with the new label, and write-stick.sh refuses a stick head
built before the rename. The tests of the old labels now test the new one (listed below), and
the sentences about the history of the label need new words by hand: """ + ", ".join(LABEL_HISTORY)

LABELS_KEPT = """\
The labels stay (photo volume ALUDRA, system partition aludra): --rename-labels renames them,
see build/rename_rules.py for what that means for sticks and tablets already out there."""


def summary(plan: Plan, out: Callable[[str], None]) -> None:
    """Print files and replacements per type of file, moves and skipped files."""
    out("Changes per type of file (files, replacements):")
    for suffix, count in sorted(plan.files_by_type.items(), key=lambda item: -item[1]):
        out(f"  {suffix:<14} {count:>5} {plan.replaced_by_type[suffix]:>7}")
    total = sum(plan.replaced_by_type.values())
    out(f"  {'together':<14} {len(plan.edits):>5} {total:>7}")
    out(f"Files and folders moved with git mv: {len(plan.moves)}")
    for reason, count in plan.skipped.items():
        out(f"Left alone, {count} files: {reason}")
    kept: dict[str, list[Finding]] = defaultdict(list)
    for item in plan.kept:
        kept[item.remark].append(item)
    for reason, items in sorted(kept.items(), key=lambda entry: -len(entry[1])):
        out(f"Kept {len(items)} times: {reason}")
        for item in items:
            out(f"    {item.path}:{item.line}")


def ambiguous(plan: Plan, out: Callable[[str], None]) -> None:
    """Print the places where grammar or meaning depends on the name."""
    out(f"Ambiguous places ({len(plan.ambiguous)}), replaced but worth a look:")
    for item in sorted(plan.ambiguous, key=lambda found: (found.path, found.line)):
        out(f"  {item.path}:{item.line}: {item.remark}")
        out(f"      {item.text}")
    out("Also check the texts in fr, it, es and ar for words that agree with the name")
    out("(today it is treated as masculine: connecté, aggiornato, conectado, موصول).")


def warnings(plan: Plan, out: Callable[[str], None]) -> None:
    """Print names that installed tablets, sticks and phones know by the old name."""
    grouped: dict[str, list[Finding]] = defaultdict(list)
    for item in plan.warnings:
        grouped[item.remark].append(item)
    if not grouped:
        return
    out("Renamed, but known by the old name out there (a release needs a migration step):")
    for remark, items in grouped.items():
        files = sorted({item.path for item in items})
        most = len(files) if remark in (LABEL_RENAMED, LABEL_TEST) else SHOWN_FILES
        shown = ", ".join(files[:most]) + (", ..." if len(files) > most else "")
        out(f"  {remark}: {len(items)} lines in {len(files)} files ({shown})")


def manual(plan: Plan, out: Callable[[str], None]) -> None:
    """Print what the tool cannot change: pictures, binary files, links, follow-ups."""
    out("Manual work:")
    folders = Counter(path.rsplit("/", 1)[0] for path in plan.pictures)
    out(f"  Pictures and videos ({len(plan.pictures)}), check for the old name on screen:")
    for folder, count in sorted(folders.items()):
        out(f"    {folder}/ ({count})")
    for path in plan.binary:
        out(f"  Binary file that holds the old name: {path}")
    for note in plan.notes + plan.conflicts:
        out(f"  {note}")
    for follow_up in FOLLOW_UPS:
        out(f"  {follow_up}")


def report(plan: Plan, rename_labels: bool, out: Callable[[str], None] = print) -> None:
    """Print the whole report of a dry run or of a rename."""
    summary(plan, out)
    out("")
    out(LABEL_WARNING if rename_labels else LABELS_KEPT)
    if rename_labels:
        for item in plan.kept:
            if item.remark == LABEL_COMPAT:
                out(f"  {item.path}:{item.line}: {item.text}")
    out("")
    ambiguous(plan, out)
    out("")
    warnings(plan, out)
    out("")
    manual(plan, out)

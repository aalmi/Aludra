"""Replacing the old name in one text, keeping what the rules keep (build/rename_rules.py).

The name is replaced as a part of words, not as a whole word only: it stands glued to other
letters in many places (`90aludra`, `aludraErrors`, `-DALUDRA_...`). No word of
the six languages holds the letters "aludra", so that hits nothing else. Three spellings are
replaced: Aludra, ALUDRA and aludra. Any other mix of capitals is left and reported.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from build.rename_rules import (
    AMBIGUOUS,
    DEVICE_CONTRACT,
    DEVICE_WARNINGS,
    LABEL_COMPAT_TESTS,
    LABELS,
    LOCK_FILES,
    LOCK_LINE,
    OLD,
    label_compat,
)

LABEL_COMPAT = "old label still recognized beside the new one"
LABEL_RENAMED = "label renamed here: is the old one still recognized where it is read?"
UNUSUAL = "unusual spelling"
LABEL_TEST = "test of the old labels: now tests the new one, add a case of ALUDRA by hand"

IGNORED_BOTH = "ignore pattern kept for the old name: own files by that name may hold passwords"


def ignore_both(old_line: str, new_line: str, text: str) -> str:
    """Return the old ignore line followed by the new one, unless the new one is there already.

    A file a developer made under the old name (an own Wi-Fi file with its password) must stay
    ignored after the rename, so the old pattern stays beside the new one.
    """
    if new_line in text.split("\n"):
        return old_line
    return f"{old_line}\n{new_line}"


@dataclass
class Finding:
    """One place the tool reports: a line with a remark."""

    path: str
    line: int
    remark: str
    text: str


@dataclass
class TextResult:
    """What rewriting one text did."""

    text: str
    replaced: int = 0
    kept: list[Finding] = field(default_factory=list)
    ambiguous: list[Finding] = field(default_factory=list)
    warnings: list[Finding] = field(default_factory=list)


class Rewriter:
    """Replaces the old name by a new one, line by line."""

    def __init__(self, new: str, rename_labels: bool) -> None:
        """Prepare the patterns for the new name. `rename_labels` renames the two labels."""
        self.forms = {OLD: new, OLD.upper(): new.upper(), OLD.lower(): new.lower()}
        self.compat = label_compat(new.upper()) if rename_labels else ()
        kept = list(DEVICE_CONTRACT) + ([] if rename_labels else list(LABELS))
        self.kept_reasons = [rule.reason for rule in kept]
        parts = [f"(?P<c{i}>{pattern})" for i, (pattern, _) in enumerate(self.compat)]
        parts += [f"(?P<k{i}>{rule.pattern})" for i, rule in enumerate(kept)]
        parts.append(f"(?P<name>(?i:{re.escape(OLD)}))")
        self.scanner = re.compile("|".join(parts))
        self.ambiguous = [(re.compile(rule.pattern), rule.reason) for rule in AMBIGUOUS]
        self.warned = [(re.compile(rule.pattern), rule.reason) for rule in DEVICE_WARNINGS]
        self.labels = [re.compile(rule.pattern) for rule in LABELS] if rename_labels else []

    def rewrite(self, path: str, text: str) -> TextResult:
        """Return the text with the new name and what was kept or is worth a look."""
        result = TextResult(text="")
        lines = text.split("\n")
        lock = path.rsplit("/", 1)[-1] in LOCK_FILES
        for number, line in enumerate(lines, start=1):
            if OLD.lower() not in line.lower():
                continue
            if lock and re.search(LOCK_LINE.pattern, line):
                result.kept.append(Finding(path, number, LOCK_LINE.reason, line.strip()[:160]))
                continue
            lines[number - 1] = self.rewrite_line(path, number, line, result)
            if lines[number - 1] != line:
                self.report(path, number, line, result)
            if path.rsplit("/", 1)[-1] == ".gitignore" and lines[number - 1] != line:
                lines[number - 1] = ignore_both(line, lines[number - 1], text)
                result.kept.append(Finding(path, number, IGNORED_BOTH, line.strip()[:160]))
        result.text = "\n".join(lines)
        return result

    def report(self, path: str, number: int, line: str, result: TextResult) -> None:
        """Note ambiguous grammar and names installed tablets know, before the line changes."""
        shown = line.strip()[:160]
        for pattern, reason in self.ambiguous:
            if pattern.search(line):
                result.ambiguous.append(Finding(path, number, reason, shown))
        for pattern, reason in self.warned:
            if pattern.search(line):
                result.warnings.append(Finding(path, number, reason, shown))
        if any(pattern.search(line) for pattern in self.labels):
            remark = LABEL_TEST if path in LABEL_COMPAT_TESTS else LABEL_RENAMED
            result.warnings.append(Finding(path, number, remark, shown))

    def rewrite_line(self, path: str, number: int, line: str, result: TextResult) -> str:
        """Return one line with the new name, counting replacements and kept places."""

        def replace(match: re.Match[str]) -> str:
            group = match.lastgroup or ""
            found = match.group(0)
            if group.startswith("c"):
                result.replaced += 1
                result.kept.append(Finding(path, number, LABEL_COMPAT, line.strip()[:160]))
                return self.compat[int(group[1:])][1]
            if group.startswith("k"):
                reason = self.kept_reasons[int(group[1:])]
                result.kept.append(Finding(path, number, reason, line.strip()[:160]))
                return found
            if found in self.forms:
                result.replaced += 1
                return self.forms[found]
            remark = f"{UNUSUAL} {found!r}, left as it is"
            result.ambiguous.append(Finding(path, number, remark, line.strip()[:160]))
            return found

        return self.scanner.sub(replace, line)


def new_path(path: str, rewriter: Rewriter) -> str:
    """Return the path with the new name in its folder and file names."""
    return rewriter.scanner.sub(
        lambda match: (
            rewriter.forms.get(match.group(0), match.group(0))
            if match.lastgroup == "name"
            else match.group(0)
        ),
        path,
    )

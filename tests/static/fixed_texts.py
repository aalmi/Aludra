"""No visible text is written in the code: it belongs in the text files of its part.

Usage: python3 -m tests.static.fixed_texts         (from the project directory)

Reads the string literals of the QML and JavaScript of the display, the plugins and the page
for phone and computer, and the setup sentences of the data parts of the plugins. A literal that
reads like German (umlauts, ß, frequent short words) or holds Arabic letters is a text that a
translation would miss (docs/translations.md). Not
read: the text files and text objects themselves (`texts/`, `Texts*.qml`, `*Words.qml`), tests,
comments, and lines that only write to the journal. A literal that is no text for the user
although it looks like one is marked in its line with `// fixed text: <why>`.

Run by the unit tests (service/tests/test_texts_complete.py), as tests/static/texts.py.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from tests.static.files import REPO

SOURCES = ("display/qml", "plugins", "remote/page/js")
SUFFIXES = (".qml", ".js", ".mjs")
DATA_PARTS = "plugins/*/*.py"
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\]|\\.)*)`')
WORDS = (
    "der|die|das|und|nicht|ist|eine?|mit|für|von|zu|im|den|dem|uhr|std|min|bei|am|noch|heute|"
    "morgen|keine?|wird|sich|auf|aus|über|bitte|jetzt|gerade|wählen|eintragen|einstellungen"
)
TEXT = re.compile(rf"[äöüÄÖÜß]|[\u0600-\u06ff]|(?i:\b({WORDS})\b)")
MARK = "fixed text:"
JOURNAL = re.compile(r"console\.|journal\.|\bprint\(|warn\(|Error\(")
# What a data part names when a setting is missing: a key of `messages` in plugin.json.
SETUP_SENTENCE = re.compile(r'^[ \t]*SETUP_\w+[ \t]*=[ \t]*"[^"\n]* [^"\n]*"', re.MULTILINE)


def is_text_file(path: Path) -> bool:
    """The files that hold the texts: there they belong."""
    parts = path.parts
    return "texts" in parts or path.name.startswith("Texts") or path.name.endswith("Words.qml")


def code_lines(text: str) -> list[str]:
    """The lines of a file without comments ("" in their place, so numbers stay)."""
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(("//", "*", "/*", "#")):
            lines.append("")
            continue
        lines.append(re.sub(r"\s//\s.*$", "", line))
    return lines


def file_findings(path: Path, root: Path) -> list[str]:
    """The literals of one file that read like a text for the user."""
    found = []
    raw = path.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(code_lines("\n".join(raw)), 1):
        if MARK in raw[number - 1] or JOURNAL.search(line) or line.lstrip().startswith("import"):
            continue
        for match in LITERAL.finditer(line):
            literal = next(group for group in match.groups() if group is not None)
            if TEXT.search(literal):
                name = path.relative_to(root).as_posix()
                found.append(f"{name}:{number}: text in the code: {literal[:60]}")
    return found


def findings(root: Path = REPO) -> list[str]:
    """Return every visible text found in the code. Empty if there is none."""
    found = []
    for source in SOURCES:
        for path in sorted((root / source).rglob("*")):
            relative = path.relative_to(root).parts
            if path.suffix not in SUFFIXES or "tests" in relative or is_text_file(path):
                continue
            found += file_findings(path, root)
    for path in sorted(root.glob(DATA_PARTS)):
        for match in SETUP_SENTENCE.finditer(path.read_text(encoding="utf-8")):
            name = path.relative_to(root).as_posix()
            found.append(f"{name}: a sentence instead of a key of `messages`: {match.group()[:60]}")
    return found


def main() -> int:
    """Print the findings. Exit status 1 if there are any."""
    found = findings()
    print("\n".join(found) if found else "fixed texts: none")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

"""The size rule (CONTRIBUTING.md): a file has at most 400 lines, a function 40.

Function length is measured here for Python (by its syntax tree), shell, QML and C++ (by the layout
their formatters give: a function ends at the closing brace with its indentation). The functions
of QML tests (a folder `tests`) are not measured: their tables of cases are long by nature.
JavaScript is measured by eslint (`max-lines-per-function`, eslint.config.mjs). A function counts
with the functions inside it, as Python's syntax tree measures it.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Callable

from tests.static.files import REPO, python_files, shell_files

MAX_FILE_LINES = 400
MAX_FUNCTION_LINES = 40
CODE_SUFFIXES = {
    ".py",
    ".sh",
    ".mjs",
    ".js",
    ".html",
    ".css",
    ".qml",
    ".yml",
    ".yaml",
    ".cpp",
    ".h",
}
SHELL_FUNCTION = re.compile(r"^(\s*)(?:function\s+)?([A-Za-z_]\w*)\s*\(\)\s*\{\s*(#.*)?$")
# QML as qmlformat writes it: `function name(...) {` and handlers `onName: {`, also with
# `function (...)` or an arrow. The closing brace stands alone with the same indentation.
QML_FUNCTION = re.compile(
    r"^(\s*)(?:function\s+(\w+)\s*\(.*"
    r"|(on[A-Z]\w*)\s*:\s*(?:function\s*\(.*\)\s*|\(.*\)\s*=>\s*)?)\{\s*$"
)
# The name of a C++ function in the line before its opening brace: the word before "(".
CPP_NAME = re.compile(r"([~\w:]+)\s*\(")
Measure = Callable[[str], dict[str, int]]


def python_functions(path: str) -> dict[str, int]:
    """Return the length in lines of every function of a Python file."""
    tree = ast.parse((REPO / path).read_text(encoding="utf-8"))
    return {
        node.name: (node.end_lineno or node.lineno) - node.lineno + 1
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def shell_functions(path: str) -> dict[str, int]:
    """Return the length in lines of every function of a shell file.

    Understands the usual layout: 'name() {' on one line, the closing '}' on a line of its
    own with the same indentation. A function written on one line counts as one line.
    """
    lengths = {}
    lines = (REPO / path).read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines):
        start = SHELL_FUNCTION.match(line)
        if start:
            closing = start.group(1) + "}"
            rest = range(number + 1, len(lines))
            end = next((i for i in rest if lines[i].rstrip() == closing), number)
            lengths[start.group(2)] = end - number + 1
    return lengths


def _closing(lines: list[str], start: int, indent: str) -> tuple[int, str] | None:
    """Return index and text of the first line after `start` that closes a block of `indent`."""
    for index in range(start + 1, len(lines)):
        if lines[index].rstrip() in (indent + "}", indent + "};"):
            return index, lines[index].strip()
    return None


def qml_functions(path: str) -> dict[str, int]:
    """Return the length in lines of every function and signal handler of a QML file."""
    lengths = {}
    lines = (REPO / path).read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines):
        start = QML_FUNCTION.match(line)
        closed = _closing(lines, number, start.group(1)) if start else None
        if start and closed:
            name = f"{start.group(2) or start.group(3)} (line {number + 1})"
            lengths[name] = closed[0] - number + 1
    return lengths


def cpp_functions(path: str) -> dict[str, int]:
    """Return the length in lines of every function of a C++ file, its signature included.

    Understands the layout of the project (Qt style): the opening brace of a function stands
    alone in the line under the signature, the closing one alone with the same indentation. A
    block that ends with "};" is a class, struct or enum and is left out.
    """
    lengths = {}
    lines = (REPO / path).read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines):
        if number == 0 or line.strip() != "{":
            continue
        closed = _closing(lines, number, line[: len(line) - len(line.lstrip())])
        if closed is None or closed[1] == "};":
            continue
        head = number - 1  # a signature over several lines: the line that opens it
        while head > 0 and "(" not in lines[head] and lines[head - 1].strip():
            head -= 1
        found = CPP_NAME.findall(lines[head])
        name = f"{found[-1] if found else lines[head].strip()} (line {head + 1})"
        lengths[name] = closed[0] - head + 1
    return lengths


def _measured(files: list[str]) -> dict[str, Measure]:
    """Return the files whose functions are measured here, with how each is measured."""
    measure: dict[str, Measure] = {}
    for path in files:
        if path.endswith((".cpp", ".h")):
            measure[path] = cpp_functions
        elif path.endswith(".qml") and "tests" not in Path(path).parts:
            measure[path] = qml_functions
    measure.update(dict.fromkeys(shell_files(files), shell_functions))
    measure.update(dict.fromkeys(python_files(files), python_functions))
    return measure


def _file_length(path: str) -> list[str]:
    with (REPO / path).open(encoding="utf-8", errors="replace") as file:
        lines = sum(1 for _ in file)
    if lines > MAX_FILE_LINES:
        return [f"{path}: {lines} lines, allowed are {MAX_FILE_LINES}"]
    return []


def check_size(files: list[str]) -> list[str]:
    """Return a message for every file and every function that is too long."""
    messages = []
    measure = _measured(files)
    for path in files:
        if path not in measure and Path(path).suffix not in CODE_SUFFIXES:
            continue
        messages += _file_length(path)
        if path in measure:
            messages += [
                f"{path}: function {name} has {length} lines, allowed are {MAX_FUNCTION_LINES}"
                for name, length in measure[path](path).items()
                if length > MAX_FUNCTION_LINES
            ]
    return messages

"""The few parts of GRUB's script language the embedded configuration of the sealed system uses.

build/grub.sh writes a configuration that GRUB runs before every start of the device and that is
never updated: which slot starts is decided there. Its tests run that text here, with the commands
of GRUB that reach outside as stand-ins: environment files are dictionaries (load_env, save_env),
partitions have made-up UUIDs (probe), and `source` ends the run as the start of the chosen system.
Understood: `set`, `if [ ... ]; then ... else ... fi`, `for ... in ...; do ... done`, the tests
`-z`, `-n`, `=`, `!=` joined by `-a`, and $name or ${name} in words. Anything else is an error.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from typing import Union

DISK = "hd0"
VARIABLE = re.compile(r"\$\{(\w+)\}|\$(\w+)")
QUIET = {"insmod", "echo", "sleep"}


@dataclass
class Command:
    """One command and its words, not yet expanded."""

    words: list[str]


@dataclass
class If:
    """A test and what runs when it holds, and when not."""

    test: list[str]
    then: list[Node]
    otherwise: list[Node] = field(default_factory=list)


@dataclass
class For:
    """A loop over the words of an expanded value."""

    name: str
    over: str
    body: list[Node]


Node = Union[Command, If, For]


@dataclass
class Machine:
    """What GRUB sees: its variables and the environment files of the EFI partition."""

    files: dict[str, dict[str, str] | None]
    variables: dict[str, str] = field(default_factory=dict)
    sourced: str = ""
    saved: list[str] = field(default_factory=list)


def statements(text: str) -> list[list[str]]:
    """Return the statements of a script as word lists, keywords as statements of their own."""
    found = []
    for line in text.splitlines():
        lexer = shlex.shlex(line, posix=True, punctuation_chars=";")
        lexer.whitespace_split = True
        words = list(lexer)
        current: list[str] = []
        for word in [*words, ";"]:
            if word == ";":
                if current:
                    found.append(current)
                current = []
            elif word in ("then", "do", "else") and not current:
                found.append([word])
            else:
                current.append(word)
    return found


def parse(
    items: list[list[str]], at: int = 0, until: tuple[str, ...] = ()
) -> tuple[list[Node], int]:
    """Return the nodes from statement `at` up to one that begins with a word of `until`."""
    nodes: list[Node] = []
    while at < len(items) and items[at][0] not in until:
        words = items[at]
        if words[0] == "if":
            if items[at + 1] != ["then"]:
                raise ValueError(f"no then after {words}")
            then, at = parse(items, at + 2, ("else", "fi"))
            otherwise: list[Node] = []
            if items[at][0] == "else":
                otherwise, at = parse(items, at + 1, ("fi",))
            nodes.append(If(words[2:-1], then, otherwise))
        elif words[0] == "for":
            if words[2] != "in" or items[at + 1] != ["do"]:
                raise ValueError(f"not a loop: {words}")
            body, at = parse(items, at + 2, ("done",))
            nodes.append(For(words[1], words[3], body))
        else:
            nodes.append(Command(words))
        at += 1
    return nodes, at


def expand(word: str, variables: dict[str, str]) -> str:
    """Return the word with its variables put in (an unset one is empty, as in GRUB)."""
    return VARIABLE.sub(lambda m: variables.get(m.group(1) or m.group(2), ""), word)


def holds(test: list[str], variables: dict[str, str]) -> bool:
    """Tell whether a test of `[` holds: -z, -n, =, != joined by -a."""
    words = [expand(word, variables) for word in test]
    parts: list[list[str]] = [[]]
    for word in words:
        if word == "-a":
            parts.append([])
        else:
            parts[-1].append(word)
    results = []
    for part in parts:
        if part[0] in ("-z", "-n") and len(part) == 2:  # noqa: PLR2004 # an operator and a word
            results.append((part[1] == "") == (part[0] == "-z"))
        elif len(part) == 3 and part[1] in ("=", "!="):  # noqa: PLR2004 # word, operator, word
            results.append((part[0] == part[2]) == (part[1] == "="))
        else:
            raise ValueError(f"test not understood: {part}")
    return all(results)


def uuid_of(partition: str) -> str:
    """Return the made-up partition UUID of '(hd0,gptN)'."""
    number = re.fullmatch(r"\(hd0,gpt(\d)\)", partition)
    if number is None:
        raise ValueError(f"no partition: {partition}")
    return f"0000000{number.group(1)}-0000-4000-8000-000000000000"


def environment(name: str, rest: list[str], machine: Machine) -> None:
    """Run load_env or save_env (`--file <file> <names>`) on the blocks of the machine."""
    block = machine.files.get(rest[1])
    if block is None:
        return  # GRUB cannot read or write the file: an error, and the script goes on
    if name == "load_env":
        machine.variables.update({key: block[key] for key in rest[2:] if key in block})
    else:
        block.update({key: machine.variables.get(key, "") for key in rest[2:]})
        machine.saved.append(rest[1])


def command(words: list[str], machine: Machine) -> bool:
    """Run one command. False when the script ends here (source, reboot)."""
    name, rest = words[0], [expand(word, machine.variables) for word in words[1:]]
    if name in QUIET:
        return True
    if name == "set":
        key, value = rest[0].split("=", 1)
        machine.variables[key] = value
    elif name == "regexp":
        machine.variables["disk"] = DISK
    elif name in ("load_env", "save_env"):
        environment(name, rest, machine)
    elif name == "probe":
        machine.variables[rest[0].split("=", 1)[1]] = uuid_of(rest[2])
    elif name in ("source", "reboot"):
        machine.sourced = machine.variables.get("root", "") if name == "source" else "reboot"
        return False
    else:
        raise ValueError(f"command not understood: {words}")
    return True


def run(nodes: list[Node], machine: Machine) -> bool:
    """Run the nodes. False once the script has ended."""
    for node in nodes:
        if isinstance(node, Command):
            going = command(node.words, machine)
        elif isinstance(node, If):
            chosen = node.then if holds(node.test, machine.variables) else node.otherwise
            going = run(chosen, machine)
        else:
            going = True
            for value in expand(node.over, machine.variables).split():
                machine.variables[node.name] = value
                going = run(node.body, machine)
                if not going:
                    break
        if not going:
            return False
    return True


def start(script: str, files: dict[str, dict[str, str] | None]) -> Machine:
    """Run the script once, as GRUB at a start, on these environment files. Return the machine."""
    machine = Machine(files, {"fw_path": f"({DISK},gpt1)/EFI/BOOT"})
    nodes, _ = parse(statements(script))
    run(nodes, machine)
    return machine

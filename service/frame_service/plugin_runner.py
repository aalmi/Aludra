"""Runs the data part of one plugin once, in a process of its own.

Usage: python3 -I plugin_runner.py <plugin directory>

The service starts this file for every fetch, search and check. The order comes as one JSON
object on standard input: `{"function": "fetch" | "search" | "check", "request": {...},
"limits": {...}, "network": [...], "own_hosts": [...], "loopback": bool, "broker_fd": int,
"confine": {...}}`. `own_hosts` are names the user gave in the settings (on port 443 only).
The answer is one JSON object on standard output: `{"ok": true, "result": {...}}` or
`{"ok": false, "kind": "confine" | "load" | "call", "error": "..."}`, in both cases with
`"denied"` (hosts the plugin tried to reach without naming them in plugin.json),
`"limits"` (which limits could be set) and `"usage"` (the most address space the process
took, `peak_bytes`, where the system tells it, and the most threads it had, `threads_max`).

`confine` (`{"hide": [...], "keep": [...], "write": [...], "uid": n, "gid": n,
"handle_fd": n}`, only when the service is root) locks the process in before the plugin is
loaded (`frame_runner.confinement`). If that fails, the plugin does not run. Through the
socket `handle_fd` the service gets its handle on the confined process. `broker_fd` is the
channel to the connection broker of the service, the only way into the network
(`frame_runner.guard`).

The file is started with `-I`, so neither the service nor anything from the working
directory can be imported by a plugin. Besides the standard library it offers the kit for
data parts (`from frame_kit import net`, the package in `kit/` next to this file) and uses
its own parts (`runner/frame_runner`).
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.machinery
import importlib.util
import json
import os
import resource
import socket
import sys
import threading
import traceback
from pathlib import Path
from typing import Any, Callable

EXIT_OK, EXIT_FAILED, EXIT_NOT_LOADABLE, EXIT_NOT_CONFINED, EXIT_USAGE = 0, 1, 3, 4, 64
PACKAGE = "frame_plugin"
HERE = Path(__file__).resolve().parent
# `kit` holds the package `frame_kit` and nothing else, `runner` the package `frame_runner`.
for _directory in (HERE / "kit", HERE / "runner"):
    if str(_directory) not in sys.path:
        sys.path.append(str(_directory))

from frame_runner import confinement  # noqa: E402 - found through the lines above
from frame_runner.guard import NetworkGuard  # noqa: E402

ERROR_MAX = 300
LIMITS = {
    "memory_bytes": resource.RLIMIT_AS,
    "file_bytes": resource.RLIMIT_FSIZE,
    "processes": getattr(resource, "RLIMIT_NPROC", None),
    # Ends the process by itself should the service that started it be gone (killed hard, a
    # test that was stopped): a data part caught in a loop must not run on for ever.
    "cpu_seconds": resource.RLIMIT_CPU,
}


def apply_limits(wanted: dict[str, Any]) -> dict[str, bool]:
    """Set the resource limits of this process. Return which ones the system accepted."""
    applied = {}
    for name, limit in LIMITS.items():
        value = wanted.get(name)
        if limit is None or not isinstance(value, int):
            continue
        try:
            resource.setrlimit(limit, (value, value))
        except (ValueError, OSError):
            applied[name] = False  # this system cannot limit it (macOS: address space)
        else:
            applied[name] = True
    with contextlib.suppress(ValueError, OSError):  # no core files, nothing depends on it
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # Every thread reserves its stack in the address space (the service chooses how much).
    stack = wanted.get("stack_bytes")
    if isinstance(stack, int):
        threading.stack_size(stack)
    return applied


class ThreadCount:
    """Counts the most threads the process had at once: started threads are looked at."""

    def __init__(self) -> None:
        """Begin with the one thread there is."""
        self.most = threading.active_count()

    def install(self) -> None:
        """Note the number of threads after every start of one."""
        begin = threading.Thread.start
        count = self

        def counted(thread: threading.Thread) -> None:
            begin(thread)
            count.most = max(count.most, threading.active_count())

        threading.Thread.start = counted  # type: ignore[method-assign,assignment]  # same call


def peak_bytes() -> int | None:
    """Return the most address space this process took (`VmPeak`), None without `/proc`."""
    try:
        status = Path("/proc/self/status").read_text(encoding="ascii", errors="replace")
    except OSError:
        return None  # macOS: no such file, and no such limit either
    for line in status.splitlines():
        if line.startswith("VmPeak:"):
            return int(line.split()[1]) * 1024
    return None


def load_function(directory: Path, function: str) -> Callable[[dict[str, Any]], Any]:
    """Import `source.py` of the plugin as part of a package and return the wanted function.

    The package exists only in this process, so the plugin's modules can import each other
    relatively (`from . import feeds`) whatever its directory is called.
    """
    spec = importlib.machinery.ModuleSpec(PACKAGE, None, is_package=True)
    package = importlib.util.module_from_spec(spec)
    package.__path__ = [str(directory)]
    sys.modules[PACKAGE] = package
    module = importlib.import_module(f"{PACKAGE}.source")
    found = getattr(module, function, None)
    if not callable(found):
        raise ImportError(f"source.py has no function {function}()")
    return found  # type: ignore[no-any-return]  # checked to be callable


def confine(wanted: Any) -> None:
    """Lock the process in as the order says (nothing without `confine`)."""
    if not isinstance(wanted, dict):
        return
    confinement.enter(
        [str(path) for path in wanted.get("hide") or []],
        [str(path) for path in wanted.get("keep") or []],
        [str(path) for path in wanted.get("write") or []],
        (int(wanted["uid"]), int(wanted["gid"])),
        int(wanted["handle_fd"]),
    )


def broker_channel(fd: Any) -> socket.socket | None:
    """Return the channel to the connection broker named in the order, if there is one."""
    if isinstance(fd, bool) or not isinstance(fd, int):
        return None
    channel = socket.socket(fileno=fd)
    channel.set_inheritable(False)  # programs the plugin starts get no way of their own
    return channel


def run(directory: Path, order: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Carry out one order. Return the exit status and the answer, with what it used."""
    threads = ThreadCount()
    threads.install()
    status, answer = _carry_out(directory, order)
    answer["usage"] = {"peak_bytes": peak_bytes(), "threads_max": threads.most}
    return status, answer


def _carry_out(directory: Path, order: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    limits = apply_limits(dict(order.get("limits") or {}))
    broker = broker_channel(order.get("broker_fd"))
    own_hosts = [str(host) for host in order.get("own_hosts") or []]
    guard = NetworkGuard(
        list(order.get("network") or []), bool(order.get("loopback")), broker, own_hosts
    )
    answer: dict[str, Any] = {"ok": False, "limits": limits, "denied": guard.denied}
    try:
        confine(order.get("confine"))
    except (confinement.ConfinementError, OSError, KeyError, ValueError) as error:
        answer.update(kind="confine", error=f"not confined: {error}"[:ERROR_MAX])
        return EXIT_NOT_CONFINED, answer
    guard.install()
    try:
        function = load_function(directory, str(order.get("function")))
    except Exception as error:  # noqa: BLE001 - whatever importing foreign code raises is the plugin's failure
        traceback.print_exc()
        answer.update(kind="load", error=f"{type(error).__name__}: {error}"[:ERROR_MAX])
        return EXIT_NOT_LOADABLE, answer
    try:
        result = function(dict(order.get("request") or {}))
        json.dumps(result)
    except Exception as error:  # noqa: BLE001 - whatever foreign code raises is a failed call
        traceback.print_exc()
        answer.update(kind="call", error=f"{type(error).__name__}: {error}"[:ERROR_MAX])
        return EXIT_FAILED, answer
    answer.update(ok=True, result=result)
    return EXIT_OK, answer


def main() -> int:
    """Read the order, run it and write the answer. What the plugin prints goes to stderr."""
    if len(sys.argv) != 2:  # noqa: PLR2004 - program name and plugin directory
        print(__doc__, file=sys.stderr)
        return EXIT_USAGE
    order = json.load(sys.stdin)
    # Keep the real standard output for the answer and point file descriptor 1 at standard
    # error, so that nothing the plugin prints can get into the answer.
    with os.fdopen(os.dup(1), "w", encoding="utf-8") as answer_stream:
        os.dup2(2, 1)
        status, answer = run(Path(sys.argv[1]), order if isinstance(order, dict) else {})
        json.dump(answer, answer_stream, ensure_ascii=False)
    return status


if __name__ == "__main__":
    sys.exit(main())

"""Running the data part of a plugin in a process of its own, within fixed limits.

Whatever the plugin does (hangs, crashes, floods its output, eats memory), the service
only ever sees an `Outcome`. Order and answer travel through temporary files, never
through pipes: a plugin that does not read or write cannot block the service. The one
channel that is a socket belongs to the connection broker (`broker.py`). The executor
answers it while it waits for the process to end.

On the device (the service is root) the starter confines itself before it loads the plugin:
its own network and mount namespace, the photos, settings, the card, `/tmp` and the files of
the other plugins covered, then the plugin user (`frame_runner.confinement`). Without that
user the plugin does not run at all.
"""

from __future__ import annotations

import json
import math
import os
import pwd
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import IO, Any

from .. import journal
from ..paths import Paths
from .broker import DENIED_MAX, Broker
from .files_limit import exceeds_limit, remove_files
from .files_mount import mount_bounded
from .results import ResultError, parsed_answer
from .watch import TIMED_OUT, Started, wait

RUNNER = Path(__file__).resolve().parents[1] / "plugin_runner.py"
PLUGIN_USER = "aludra-plugin"
TIME_LIMIT_S = 30
MEMORY_LIMIT_BYTES = 256 * 1024 * 1024
FILE_LIMIT_BYTES = 8 * 1024 * 1024
# Tasks (processes and threads) of one run: the scope systemd starts it in (`TasksMax`).
PROCESS_LIMIT = 32
# Tasks of the plugin user, all data parts together (`RLIMIT_NPROC` counts per account): only a
# backstop, as large as the slice of all data parts allows (rootfs/.../aludra-plugins.slice).
# At 32 for all of them, eleven data parts with their threads and two searches failed with
# "can't start new thread" after a wake-up.
ACCOUNT_PROCESS_LIMIT = 512
SYSTEMD_RUN = "/usr/bin/systemd-run"
# Every thread reserves its stack in the address space: with the 8 MB of the system, the timers
# of the kit used up the 256 MB of a data part (news on the tablet, "can't start new thread").
# 1 MB is far more than Python code in a thread needs.
THREAD_STACK_BYTES = 1024 * 1024
# glibc gives other threads arenas of their own, each reserving 64 MB of address space, for a
# moment twice that: with its default the 256 MB held four threads (the kit's timers need
# them), with two arenas the first thread that allocates took the address space from 31 to
# 159 MB. With one, all threads share the arena of the process (measured in the tools container:
# 33 threads with kit requests took 75 MB, `test_plugin_limits.py`). Data parts wait for the
# network, not for the lock of the arena.
MALLOC_ARENAS = "1"
# A run that takes more of the address space than this share is named in the journal: it is
# on its way to the limit (on the device a fetch that fails, on the computer a warning).
USAGE_NOTED_SHARE = 0.6
# In test mode with this variable set, every run is named in the journal with what it used.
USAGE_VARIABLE = "ALUDRA_TEST_USAGE"
ANSWER_LIMIT_BYTES = 400_000  # 256 kB of data plus the envelope
ERROR_MAX = 300
ERROR_TAIL_BYTES = 4000
NOT_LOADABLE = 3
# Processor time beyond the time limit before a data part ends by itself: only reached when
# nobody is left to kill it at the time limit.
CPU_MARGIN_S = 5
FILES_REMOVED = "its files exceed the limit and were removed"


@dataclass(frozen=True)
class Outcome:
    """What a run brought: a result, or the reason there is none."""

    result: dict[str, Any] | None = None
    error: str = ""
    not_loadable: bool = False  # the plugin itself is broken, not its sources
    denied: list[str] = field(default_factory=list)
    # What the run used: `peak_bytes` (address space, Linux only), `threads_max`, `duration_s`.
    # Not part of what the run brought, so two outcomes with the same result are equal.
    usage: dict[str, Any] = field(default_factory=dict, compare=False)


@dataclass(frozen=True)
class Job:
    """One call of a data part."""

    directory: Path
    function: str
    request: dict[str, Any]
    network: tuple[str, ...]
    files_dir: Path
    # Hosts the user named in the settings (own feeds): on port 443 only (broker.py).
    own_hosts: tuple[str, ...] = ()


class MissingAccountError(Exception):
    """The service is root, but the user for data parts does not exist."""


class Executor:
    """Starts the runner for a job and reads its answer."""

    def __init__(
        self,
        test: bool,
        scratch: Path,
        time_limit_s: float = TIME_LIMIT_S,
        hidden: tuple[Path, ...] = (),
        slice_unit: str | None = None,
    ) -> None:
        """Create the executor. Temporary files go to `scratch` (memory on the device).

        `hidden` are the directories a confined data part does not see. Its own folder and
        its `files_dir` are bound back where they lie inside. `slice_unit`: a confined run is
        started in a scope of its own in this slice of systemd (none: as a child of the service).
        """
        self._test = test
        self._scratch = scratch
        self.time_limit_s = time_limit_s
        self._hidden = hidden
        self._slice = slice_unit
        self._confines = not test and os.geteuid() == 0
        self._note_every_run = test and bool(os.environ.get(USAGE_VARIABLE))
        self._account = self._plugin_account()

    @classmethod
    def for_paths(cls, paths: Paths) -> Executor:
        """Return the executor of the service: scratch, hidden places and slice of `paths`."""
        hidden, slice_unit = paths.hidden_from_plugins, paths.plugin_slice
        return cls(paths.test, paths.temporary, hidden=hidden, slice_unit=slice_unit)

    def _plugin_account(self) -> pwd.struct_passwd | None:
        """Return the unprivileged user for data parts, if the service is root."""
        if not self._confines:
            return None
        try:
            return pwd.getpwnam(PLUGIN_USER)
        except KeyError:
            journal.log(f"user {PLUGIN_USER} is missing: data parts of plugins do not run")
            return None

    def prepare_files_dir(self, files_dir: Path) -> None:
        """Create the directory a data part may write to. Confined, bounded by the kernel."""
        files_dir.mkdir(parents=True, exist_ok=True)
        if self._account:
            mount_bounded(files_dir, self._account.pw_uid, self._account.pw_gid)
            os.chown(files_dir, self._account.pw_uid, self._account.pw_gid)
            files_dir.chmod(0o755)

    def _environment(self, files_dir: Path) -> dict[str, str]:
        """Return the few variables a data part gets. In test mode also the ALUDRA_* ones."""
        # TMPDIR: /tmp is covered for a confined data part. Its files belong in files_dir.
        home = str(files_dir)
        environment = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": home, "TMPDIR": home}
        if MALLOC_ARENAS:
            environment["MALLOC_ARENA_MAX"] = MALLOC_ARENAS
        if "TZ" in os.environ:
            environment["TZ"] = os.environ["TZ"]
        if self._test:
            environment.update({k: v for k, v in os.environ.items() if k.startswith("ALUDRA_")})
        return environment

    def _order(self, job: Job, broker_fd: int, handle_fd: int) -> dict[str, Any]:
        limits = {
            "memory_bytes": MEMORY_LIMIT_BYTES,
            "file_bytes": FILE_LIMIT_BYTES,
            "cpu_seconds": math.ceil(self.time_limit_s) + CPU_MARGIN_S,
            "stack_bytes": THREAD_STACK_BYTES,
        }
        order: dict[str, Any] = {
            "function": job.function,
            "request": job.request,
            "limits": limits,
            "network": list(job.network),
            "own_hosts": list(job.own_hosts),
            "loopback": self._test,
            "broker_fd": broker_fd,
        }
        if self._confines:
            if self._account is None:
                raise MissingAccountError(f"the user {PLUGIN_USER} is missing")
            limits["processes"] = ACCOUNT_PROCESS_LIMIT  # per user: only for the plugin user
            order["confine"] = {
                "hide": [str(path) for path in self._hidden],
                "keep": [str(job.directory), str(job.files_dir)],
                "write": [str(job.files_dir)],
                "uid": self._account.pw_uid,
                "gid": self._account.pw_gid,
                "handle_fd": handle_fd,
            }
        return order

    def _start(
        self, job: Job, files: tuple[IO[bytes], ...], sockets: tuple[socket.socket, ...]
    ) -> Any:
        """Start the runner (on the device as root: it confines itself before anything else).

        `sockets`: the channel to the broker and the one for the handle on the namespace. The
        second goes only to a runner that confines itself, which closes it before the plugin.
        """
        order, answer, errors = files
        passed = sockets if self._confines else sockets[:1]
        return subprocess.Popen(
            self._command(job),
            stdin=order,
            stdout=answer,
            stderr=errors,
            pass_fds=tuple(one.fileno() for one in passed),
            cwd=job.files_dir,
            env=self._environment(job.files_dir),
            # Its own process group, killed at the end. Confined, it also gets a process
            # namespace (confinement.py), ended first (`ending.end_namespace`): there even
            # what leaves the group ends with it.
            start_new_session=True,
        )

    def _command(self, job: Job) -> list[str]:
        """Return the command line of the runner. Confined, in a scope of the slice.

        `systemd-run --scope` registers the scope for its own process and then becomes the
        runner (same process, same group, same open files), so everything below holds as well.
        """
        runner = [sys.executable, "-I", str(RUNNER), str(job.directory)]
        if not (self._confines and self._slice):
            return runner
        scope = ["--scope", "--quiet", "--collect", f"--slice={self._slice}"]
        scope += [f"--property=TasksMax={PROCESS_LIMIT}"]
        scope += [f"--description=Aludra data part {job.directory.name}"]
        return [SYSTEMD_RUN, *scope, "--", *runner]

    def run(self, job: Job) -> Outcome:
        """Run a job to its end or to the time limit and return what came of it."""
        started = time.monotonic()
        outcome = self._run(job)
        # After a search as well: files beyond the limit would stop the next run at once.
        if exceeds_limit(job.files_dir):
            remove_files(job.files_dir)
            outcome = replace(outcome, result=None, error=FILES_REMOVED, not_loadable=False)
        usage = {**outcome.usage, "duration_s": round(time.monotonic() - started, 3)}
        _note_usage(job, usage, self._note_every_run)
        return replace(outcome, usage=usage)

    def _run(self, job: Job) -> Outcome:
        try:
            self.prepare_files_dir(job.files_dir)
            self._scratch.mkdir(parents=True, exist_ok=True)
            ours, theirs = socket.socketpair()
            handle, handed = socket.socketpair()
            with (
                ours,
                handle,
                tempfile.TemporaryFile(dir=self._scratch) as order,
                tempfile.TemporaryFile(dir=self._scratch) as answer,
                tempfile.TemporaryFile(dir=self._scratch) as errors,
            ):
                with theirs, handed:  # the runner holds its own copies, ours would keep them open
                    text = json.dumps(self._order(job, theirs.fileno(), handed.fileno()))
                    order.write(text.encode())
                    order.seek(0)
                    process = self._start(job, (order, answer, errors), (theirs, handed))
                deadline = time.monotonic() + self.time_limit_s
                with Broker(job.network, self._test, deadline, job.own_hosts) as broker:
                    stopped = wait(Started(process, handle), deadline, ours, broker, job.files_dir)
                if stopped == TIMED_OUT:
                    return Outcome(error=f"no answer within {self.time_limit_s:g} s")
                if stopped:
                    return Outcome(error=stopped)
                raw = _head(answer, ANSWER_LIMIT_BYTES + 1)
                return _with_denied(_outcome(process.returncode, raw, errors), broker.denied)
        except MissingAccountError as error:
            return Outcome(error=str(error))
        except (OSError, subprocess.SubprocessError) as error:
            return Outcome(error=f"could not be started: {error}"[:ERROR_MAX])


def _head(file: IO[bytes], limit: int) -> bytes:
    file.seek(0)
    return file.read(limit)


def _last_line(file: IO[bytes]) -> str:
    """Return the last line written to this file: the end of a traceback names the error."""
    size = file.seek(0, os.SEEK_END)
    file.seek(max(0, size - ERROR_TAIL_BYTES))
    lines = file.read().decode("utf-8", "replace").strip().splitlines()
    return lines[-1] if lines else "no output"


def _outcome(status: int, raw: bytes, errors: IO[bytes]) -> Outcome:
    """Turn exit status and answer of the runner into an outcome."""
    if len(raw) > ANSWER_LIMIT_BYTES:
        return Outcome(error="the answer is too large")
    try:
        answer = parsed_answer(raw)
    except ResultError as refused:
        return Outcome(error=str(refused)[:ERROR_MAX])
    if answer is None:
        last = journal.plain(_last_line(errors))
        return Outcome(error=f"ended with status {status}: {last}"[:ERROR_MAX])
    named = answer.get("denied")  # anything but a list is no list of hosts
    hosts = (named if isinstance(named, list) else [])[:DENIED_MAX]
    denied = [journal.plain(str(host)[:100]) for host in hosts]
    usage = _usage(answer.get("usage"))
    result = answer.get("result")
    if answer.get("ok") is True and isinstance(result, dict):
        return Outcome(result=result, denied=denied, usage=usage)
    # The text is the data part's own: it goes into the journal and onto the screen.
    error = journal.plain(str(answer.get("error") or f"ended with status {status}")[:ERROR_MAX])
    return Outcome(error=error, not_loadable=status == NOT_LOADABLE, denied=denied, usage=usage)


def _usage(reported: Any) -> dict[str, Any]:
    """Return the numbers of what the runner reports it used. Anything else is left out."""
    if not isinstance(reported, dict):
        return {}
    names = ("peak_bytes", "threads_max")
    return {
        name: reported[name]
        for name in names
        if isinstance(reported.get(name), int) and not isinstance(reported[name], bool)
    }


def _note_usage(job: Job, usage: dict[str, Any], every_run: bool) -> None:
    """Write what a run used into the journal: near the limit, or for `every_run`."""
    peak = usage.get("peak_bytes")
    share = peak / MEMORY_LIMIT_BYTES if isinstance(peak, int) else None
    if not every_run and (share is None or share <= USAGE_NOTED_SHARE):
        return
    space = (
        "unknown" if share is None else f"{share * MEMORY_LIMIT_BYTES / 2**20:.0f} MB ({share:.0%})"
    )
    journal.log(
        f"plugin {job.directory.name}: {job.function} took {usage['duration_s']:g} s, "
        f"address space at most {space} of {MEMORY_LIMIT_BYTES // 2**20} MB, "
        f"{usage.get('threads_max', '?')} threads at most"
    )


def _with_denied(outcome: Outcome, denied: list[str]) -> Outcome:
    """Add the hosts the broker refused to those the runner reported."""
    names = list(outcome.denied)
    names.extend(name for name in map(journal.plain, denied) if name not in names)
    return replace(outcome, denied=names[:DENIED_MAX])

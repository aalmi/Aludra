"""Running the converter (ffmpeg) on pictures from outside: without rights and within limits.

The pictures come from a card or an upload, so a fault in a decoder of ffmpeg must not become
one of the service. ffmpeg therefore opens no file: the service opens the picture and the
output and hands both over as open files (the picture through the `fd` protocol, the output
as standard output). On the device it is confined like the data part of a plugin, by the same
code (`converter_starter.py`, `frame_runner.confinement`): namespaces of its own for network
(none there), mounts, processes and SysV memory. Photos, settings, the card, `/run`, `/tmp`,
`/proc` and more are covered by empty file systems and every mount is read-only. It runs as
its own user without rights and without supplementary groups, with `no_new_privs`. Each run
gets a scope of its own in a slice of systemd that caps the memory in use, and `prlimit`
bounds address space, processor time and output: a small PNG that claims 30 000 x 30 000
pixels fails instead of filling the 2 GB of the device. Where the account or `prlimit` is
missing, or the confinement fails, the device converts nothing at all.

Each kind of picture is read by its own demuxer, and only its own decoders may open
(`INPUTS`): an MP4 film whose header names a HEIF brand never reaches a video decoder.
"""

from __future__ import annotations

import os
import pwd
import shutil
import signal
import socket
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, BinaryIO

from .. import journal
from ..plugins import ending
from . import outcome, tiles
from .outcome import Shrunk

CONVERT_USER = "aludra-convert"
STARTER = Path(__file__).resolve().parents[1] / "converter_starter.py"
SYSTEMD_RUN = "/usr/bin/systemd-run"
TIMEOUT_S = 180
# Address space, not memory in use: every thread counts with its stack and its arena of malloc,
# and ffmpeg 7 runs a thread per decoder, one per tile of a HEIC photo. Measured with Debian's
# ffmpeg 7.1 (trixie container, 28.11.2026), with the stack and arenas below: a HEIC of 48 MP
# (192 tiles) shrinks with 594 MB in use and needs more than 1 GiB of address space. One of
# 12 MP (48 tiles) uses 272 MB, a JPEG of 8000 x 6000 142 MB. A PNG of 30 000 x 30 000 would need
# well over 2 GB and fails here instead (service/tests/test_converter_limits.py).
MEMORY_LIMIT_BYTES = 1536 * 1024 * 1024
STACK_BYTES = 2 * 1024 * 1024
# glibc gives every thread an arena of 64 MB address space. Two are enough for one picture.
ENVIRONMENT = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "MALLOC_ARENA_MAX": "2"}
CPU_LIMIT_S = 120
OUTPUT_LIMIT_BYTES = 64 * 1024 * 1024
# What is kept of the error output (the end, where ffmpeg says why it gave up) and of the
# description of the tiles. A damaged file cannot make the service hold more of either.
ERROR_TAIL_BYTES = 4096
PROBE_LIMIT_BYTES = 1024 * 1024
READ_CHUNK = 65536
# What `converter_starter.py` ends with when it could not confine itself or was called wrongly.
STARTER_FAILED = (4, 64)


# Per kind of picture (images.kind_of): the demuxer that reads it and the decoders it may use.
# HEIF holds HEVC (HEIC) or AV1 (AVIF), and dav1d is Debian's decoder of AV1.
INPUTS = {
    "jpeg": ("jpeg_pipe", "mjpeg"),
    "png": ("png_pipe", "png"),
    "gif": ("gif", "gif"),
    "webp": ("webp_pipe", "webp"),
    "heif": ("mov", "hevc,libdav1d"),
    "bmp": ("bmp_pipe", "bmp"),
    "tiff": ("tiff_pipe", "tiff"),
}


# What a description of the tiles that is not ffprobe's ends in: no JSON, other shapes, JSON
# nested deeper than Python goes (RecursionError), a turn that is no number of degrees
# (OverflowError for infinity).
UNREADABLE_PROBE = (
    *(ValueError, KeyError, TypeError, IndexError, AttributeError),
    *(RecursionError, OverflowError),
)


class TilesUnknownError(Exception):
    """Whether a HEIF picture is stored in tiles could not be told."""


@dataclass(frozen=True)
class Done:
    """How a run of ffmpeg or ffprobe ended: exit status, the kept output and error output.

    `reached`: the program itself ran. False if what stands before it failed (the scope of
    systemd, the starter that confines it): that says nothing about the picture.
    """

    returncode: int
    stdout: bytes
    stderr: bytes
    reached: bool = True


def _account() -> pwd.struct_passwd | None:
    """Return the user without rights ffmpeg runs as, None if it is missing."""
    try:
        return pwd.getpwnam(CONVERT_USER)
    except KeyError:
        return None


def _limits() -> list[str] | None:
    """Return the start of the command that bounds what ffmpeg may take, None without prlimit."""
    prlimit = shutil.which("prlimit")
    if prlimit is None:
        return None
    return [
        prlimit,
        f"--as={MEMORY_LIMIT_BYTES}",
        f"--stack={STACK_BYTES}",
        f"--cpu={CPU_LIMIT_S}",
        f"--fsize={OUTPUT_LIMIT_BYTES}",
        "--",
    ]


@dataclass(frozen=True)
class Surroundings:
    """Where the converter runs: on the device or not, what it must not see, and its slice.

    `device`: the service runs on the device (not in test mode). `hidden`: the directories a
    confined converter does not see. `slice_unit`: the slice of systemd a confined run gets a
    scope of its own in (None: it stays a child of the service).
    """

    device: bool
    hidden: tuple[Path, ...] = ()
    slice_unit: str | None = None


def _confinement(limits: list[str], where: Surroundings) -> list[str] | None:
    """Return the start of the command that locks the converter in, None without its account.

    Started as root: `systemd-run --scope` registers a scope for its own process and becomes
    the starter (same process, same open files), which confines itself and becomes `limits`.
    """
    account = _account()
    if account is None:
        return None
    scope = [SYSTEMD_RUN, "--scope", "--quiet", "--collect", f"--slice={where.slice_unit}"]
    scope += ["--description=Aludra image converter", "--"]
    starter = [sys.executable, "-I", "-S", str(STARTER), str(account.pw_uid), str(account.pw_gid)]
    hidden = [str(path) for path in where.hidden]
    return [*(scope if where.slice_unit else []), *starter, *hidden, "--", *limits]


def start_of_command(where: Surroundings) -> list[str] | None:
    """Return what goes before ffmpeg, None if the converter must not run at all.

    On the device, as root, ffmpeg runs confined or not at all. In tests and development
    whatever is there is used: without root there is nobody to switch to.
    """
    limits = _limits()
    if os.geteuid() != 0:
        if limits is None:
            journal.log("prlimit is missing: the converter runs without limits")
        return limits or []
    confined = _confinement(limits, where) if limits is not None else None
    if confined is not None:
        return confined
    missing = f"user {CONVERT_USER} or prlimit is missing"
    if where.device:
        journal.log(f"{missing}: the converter does not run")
        return None
    journal.log(f"{missing}: the converter runs unconfined (test mode)")
    return limits or []


class Ffmpeg:
    """One ffmpeg of the system, started for one picture at a time."""

    def __init__(self, program: str, where: Surroundings) -> None:
        """Remember the program. How it is confined is looked up once, here.

        ffprobe, which lies next to it, tells how a HEIC picture is laid out in tiles.
        `where`: on the device ffmpeg runs confined or not at all (`start_of_command`).
        """
        self._program = program
        self._probe = str(Path(program).with_name("ffprobe"))
        self._start_of_command = start_of_command(where)
        # The starter takes the socket for the handle on its namespace as standard input.
        self._confined = str(STARTER) in (self._start_of_command or [])

    @property
    def usable(self) -> bool:
        """Tell whether the converter may run here (False: on the device, not confinable)."""
        return self._start_of_command is not None

    def command(
        self, picture: int, wanted: list[str], low: bool, kind: str, threads: int = 2
    ) -> list[str]:
        """Return the command that converts the first frame of the open file `picture`.

        `wanted` says what to make of it (filters, codec). The result goes to standard output.
        `kind`: the kind of picture (`INPUTS`). `threads`: for decoding and encoding (a picture
        in tiles has a decoder per tile).
        """
        count = str(threads)
        command = [
            *(self._start_of_command or []),
            self._program,
            "-nostdin",
            "-loglevel",
            "error",
            "-threads",
            count,
            *_input(picture, kind),
            *["-frames:v", "1", *wanted],
        ]
        command += ["-threads", count, "-f", "image2pipe", "pipe:1"]
        return ["nice", "-n", "12", *command] if low else command

    def probe_command(self, picture: int) -> list[str]:
        """Return the command that describes the tiles of the open HEIF file `picture` as JSON."""
        return [
            *(self._start_of_command or []),
            self._probe,
            "-loglevel",
            "error",
            "-show_stream_groups",
            *["-of", "json", *_input(picture, "heif")],
        ]

    def _start(self, command: list[str], picture: int, output: Any) -> Done:
        """Run `command` within TIMEOUT_S. With `output` PIPE, its output is kept (bounded).

        It runs in a session of its own, and at the time limit the whole session is killed:
        whatever ffmpeg might start ends with it. Confined, its namespace is ended after every
        run, through the handle its first process sent (`ending.end_namespace`). Of what goes
        to a pipe only the bounded part is kept: the end of the error output, the beginning of
        the output. It starts in `/`: the confined starter returns to where it began, which
        must not be a covered place.
        """
        piped = output is subprocess.PIPE
        handle, handed = socket.socketpair()
        with (
            handle,
            handed,
            subprocess.Popen(
                command,
                stdin=handed.fileno() if self._confined else subprocess.DEVNULL,
                stdout=subprocess.PIPE if piped else output,
                stderr=subprocess.DEVNULL if piped else subprocess.PIPE,
                pass_fds=(picture,),
                env=ENVIRONMENT,
                cwd="/",
                start_new_session=True,
            ) as process,
        ):
            collecting = threading.Lock()
            timer = threading.Timer(TIMEOUT_S, _kill_session, (process, collecting, handle))
            timer.start()
            try:
                kept = _bounded(process.stdout if piped else process.stderr, piped)
                returncode = _collect(process, collecting)
            finally:
                timer.cancel()
                with collecting:  # not while the time limit is ending it
                    stood = ending.end_namespace(handle)
        reached = self._reached(returncode, stood)
        return Done(returncode, kept if piped else b"", b"" if piped else kept, reached)

    def _reached(self, returncode: int, stood: bool) -> bool:
        """Tell whether the program itself ran, from how the run ended.

        Confined, a failure without a namespace (`stood`) or with a status of the starter is
        not ffmpeg's. Stopped at the time limit (a negative status) the picture took too long.
        """
        lost = self._confined and (not stood or returncode in STARTER_FAILED)
        return returncode <= 0 or not lost

    def _grid(self, picture: BinaryIO) -> tiles.Grid | None:
        """Return the tile grid of a HEIC picture, None if it has none.

        Raises TilesUnknownError if that cannot be told: taken for a picture without tiles,
        its first tile alone would become the photo.
        """
        done = self._start(self.probe_command(picture.fileno()), picture.fileno(), subprocess.PIPE)
        picture.seek(0)
        if not done.reached:
            raise OSError(f"ffprobe was not started (status {done.returncode})")
        if done.returncode != 0:
            raise TilesUnknownError(f"ffprobe ended with status {done.returncode}")
        try:
            return tiles.grid_of(done.stdout.decode("utf-8", "replace"))
        except UNREADABLE_PROBE as error:
            raise TilesUnknownError(f"{type(error).__name__}: {error}") from error

    def run(self, source: Path, output: Path, wanted: list[str], low: bool, kind: str) -> Shrunk:
        """Convert `source` into `output` as `wanted` says. True if ffmpeg succeeded.

        `kind`: the kind of picture (`INPUTS`). A HEIF picture may be stored in tiles.
        Nothing runs if the converter is not usable here or the kind is unknown. A failure is
        the picture's (NO_PICTURE) only if ffmpeg itself ran and the source is still there:
        a converter that could not be started confined or a card pulled while it read say
        nothing about the picture (NOT_NOW). Raises OSError if a file cannot be opened.
        """
        if not self.usable:
            return Shrunk.NOT_NOW
        if kind not in INPUTS:
            return Shrunk.NO_PICTURE
        with source.open("rb") as picture, output.open("wb") as written:
            try:
                grid = self._grid(picture) if kind == "heif" else None
            except TilesUnknownError as error:
                journal.log(f"converter: the tiles of a HEIF picture cannot be told: {error}")
                return outcome.of_failure(source, picture)
            threads = 1 if grid else 2
            wanted = tiles.on_grid(wanted, grid)
            command = self.command(picture.fileno(), wanted, low, kind, threads)
            done = self._start(command, picture.fileno(), written)
            if done.returncode == 0:
                return Shrunk.DONE
            journal.log(f"converter: {done.stderr.decode('utf-8', 'replace').strip()[-300:]}")
            if not done.reached:
                journal.log(f"converter: not started (status {done.returncode})")
                return Shrunk.NOT_NOW
            return outcome.of_failure(source, picture)


def _input(picture: int, kind: str) -> list[str]:
    """Return the options that read the open file `picture` as a picture of `kind` only."""
    demuxer, decoders = INPUTS[kind]
    return [
        *["-protocol_whitelist", "fd,pipe"],  # no file by name, nothing from the network
        *["-f", demuxer, "-codec_whitelist", decoders],
        *["-fd", str(picture), "-i", "fd:"],
    ]


def _collect(process: subprocess.Popen[bytes], collecting: threading.Lock) -> int:
    """Wait for the end of the converter and collect it. Return its exit status.

    Once a process is collected, its number can go to another one. So the end is awaited
    without collecting, and the collecting itself excludes the kill at the time limit
    (`_kill_session`), which would otherwise hit whoever got the number. macOS cannot wait
    without collecting (development only, the device runs Linux).
    """
    if not hasattr(os, "waitid"):
        return process.wait()
    try:
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
    except ChildProcessError:
        return process.wait()  # collected already: its exit status is known
    with collecting:
        return process.wait()


def _kill_session(
    process: subprocess.Popen[bytes], collecting: threading.Lock, handle: socket.socket
) -> None:
    """End a converter that ran into the time limit, with everything it started.

    Confined, ffmpeg is the first process of a namespace and sent a pidfd of itself through
    `handle`: it is killed first, which ends the namespace, also should it have left the group
    or ended its starter. Under `collecting` the process is either not collected yet, so its
    number is its own, or its exit status is known and nothing is killed.
    """
    with collecting:
        if process.returncode is not None:
            return  # it ended just now
        ending.end_namespace(handle)
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return  # it ended just now
    journal.log(f"converter: stopped after {TIMEOUT_S} s")


def _bounded(stream: IO[bytes] | None, beginning: bool) -> bytes:
    """Read a pipe to its end. Keep its beginning (output) or its end (error output)."""
    kept = b""
    while stream is not None and (chunk := stream.read(READ_CHUNK)):
        if beginning:
            kept += chunk[: max(0, PROBE_LIMIT_BYTES - len(kept))]
        else:
            kept = (kept + chunk)[-ERROR_TAIL_BYTES:]
    return kept

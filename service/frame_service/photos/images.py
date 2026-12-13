"""Recognising image files and shrinking them with the converter of the system.

The converter (ffmpeg, `ffmpeg.py`) only gets to see files whose first bytes are those of an
image, never playlists or scripts posing as one. It reads each with the demuxer and decoders
of that kind of image only (a film with the header of a HEIF picture reaches no video
decoder), and it runs without network, without rights and within limits.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path

from .. import files, journal
from ..write_window import WriteWindow
from .ffmpeg import TIMEOUT_S, Ffmpeg, Surroundings
from .outcome import Shrunk

MIME_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".heic": "image/heic",
    ".heif": "image/heic",
}
HEIF_BRANDS = (
    b"heic",
    b"heix",
    b"heim",
    b"heis",
    b"hevc",
    b"hevx",
    b"hevm",
    b"hevs",
    b"mif1",
    b"msf1",
    b"avif",
    b"avis",
)
BMP_HEADER_SIZES = (b"\x0c", b"(", b"4", b"8", b"l", b"|")
HEAD_BYTES = 32


def _is_heif(head: bytes) -> bool:
    brands = [head[8:12]] + [head[start : start + 4] for start in range(16, 32, 4)]
    return head[4:8] == b"ftyp" and any(brand in HEIF_BRANDS for brand in brands)


def _is_bmp(head: bytes) -> bool:
    known_header = head[14:15] in BMP_HEADER_SIZES and head[15:18] == b"\x00\x00\x00"
    return head[:2] == b"BM" and head[6:10] == b"\x00\x00\x00\x00" and known_header


def kind_of(head: bytes) -> str:
    """Name the image format the first bytes of a file belong to, '' for anything else."""
    signatures = (
        ("jpeg", head[:3] == b"\xff\xd8\xff"),
        ("png", head[:8] == b"\x89PNG\r\n\x1a\n"),
        ("gif", head[:6] in (b"GIF87a", b"GIF89a")),
        ("webp", head[:4] == b"RIFF" and head[8:12] == b"WEBP"),
        ("heif", _is_heif(head)),
        ("bmp", _is_bmp(head)),
        ("tiff", head[:4] in (b"II*\x00", b"MM\x00*")),
    )
    return next((name for name, matches in signatures if matches), "")


def image_kind(path: Path) -> str:
    """Recognise an image by its first bytes, whatever its name says, '' if it is none."""
    try:
        return _kind_read(path)
    except OSError:
        return ""


def _kind_read(path: Path) -> str:
    """Like `image_kind`, but a file that cannot be read raises OSError."""
    with path.open("rb") as file:
        return kind_of(file.read(HEAD_BYTES))


class _Turns:
    """One conversion at a time. A surface that waits goes before the background work.

    ffmpeg may take up to 1.5 GB of address space (`ffmpeg.py`), so two side by side could
    exhaust the device. The preparation of a card converts hundreds of photos with low
    priority. A thumbnail or an upload a phone waits for takes the next turn instead of
    queueing behind all of them. A conversion that is running is not interrupted.
    """

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._busy = False
        self._urgent = 0  # waiting conversions that are not low priority

    @contextlib.contextmanager
    def turn(self, low: bool) -> Iterator[None]:
        """Wait for the turn of one conversion and hold it while the block runs."""
        with self._condition:
            self._urgent += 0 if low else 1
            try:
                while self._busy or (low and self._urgent):
                    self._condition.wait()
            finally:
                self._urgent -= 0 if low else 1
            self._busy = True
        try:
            yield
        finally:
            with self._condition:
                self._busy = False
                self._condition.notify_all()


class Converter:
    """Writes shrunk JPEG copies, one image at a time (spares processor and memory).

    The same program also squeezes a picture into a tiny uncompressed one (`sample`).
    """

    def __init__(self, temporary: Path, window: WriteWindow, where: Surroundings) -> None:
        """Create a converter that works in `temporary` and stores through the write window.

        `where`: on the device ffmpeg runs confined or not at all (`ffmpeg.Surroundings`).
        """
        self._temporary = temporary
        self._window = window
        self._where = where
        self._turns = _Turns()
        self._ffmpeg: Ffmpeg | None = None
        self._searched = False

    def shrink(  # noqa: PLR0913 - one call describes one conversion completely
        self,
        source: Path,
        target: Path,
        edge_px: int,
        quality: int,
        *,
        low_priority: bool = False,
        keep_existing: bool = False,
    ) -> Shrunk:
        """Write a JPEG copy of `source` whose longest edge is at most `edge_px`.

        The image is converted into a temporary file in memory. Only the finished image is
        stored. The result is true if the copy is there. Otherwise it tells whether the
        source is no picture the converter reads or whether it could not be tried properly.
        """
        try:
            if not _kind_read(source):
                return Shrunk.NO_PICTURE
            if self._unusable():
                return Shrunk.NOT_NOW  # said in the journal when the converter was looked for
            with self._turns.turn(low_priority):
                if keep_existing and files.usable(target):
                    return Shrunk.THERE  # another request was faster
                return self._shrink_in_turn(source, target, (edge_px, quality), low_priority)
        except subprocess.SubprocessError as error:  # the time limit: this picture is too much
            journal.note("shrink image", error)
            return Shrunk.NO_PICTURE
        except OSError as error:
            journal.note("shrink image", error)
            return Shrunk.NOT_NOW

    def _unusable(self) -> bool:
        converter = self._converter()
        return converter is not None and not converter.usable

    def _shrink_in_turn(
        self, source: Path, target: Path, size: tuple[int, int], low_priority: bool
    ) -> Shrunk:
        scratch = self._scratch(".jpg")
        try:
            made = self._convert(source, scratch, *size, low_priority)
            if not made:
                return made
            with self._window:
                files.copy_into_place(scratch, target)
        finally:
            files.remove(scratch)
        return Shrunk.DONE

    def sample(self, source: Path, edge_px: int) -> bytes | None:
        """Return the image squeezed to `edge_px` x `edge_px` pixels as an uncompressed BMP file.

        None if the source is no image or cannot be converted. Nothing is stored.
        """
        if not image_kind(source):
            return None
        size = str(edge_px)
        with self._turns.turn(low=False):
            try:
                scratch = self._scratch(".bmp")
            except OSError as error:
                journal.note("sample image", error)
                return None
            try:
                if self._converter() is not None:
                    wanted = ["-vf", f"scale={size}:{size}", "-pix_fmt", "bgr24", "-c:v", "bmp"]
                    made = bool(self._run_ffmpeg(source, scratch, wanted, False))
                else:  # development on macOS
                    command = ["sips", "-s", "format", "bmp", "-z", size, size, str(source)]
                    made = _run([*command, "--out", str(scratch)]).returncode == 0
                return scratch.read_bytes() if made else None
            except (OSError, subprocess.SubprocessError) as error:
                journal.note("sample image", error)
                return None
            finally:
                files.remove(scratch)

    def _scratch(self, suffix: str) -> Path:
        """Create the temporary file of one conversion: a new name nobody else can have made.

        The temporary directory of the device is /tmp, which everyone may write to. The
        service runs as root and must not write through a file or link someone put there.
        The start-up tidying knows the beginning of the name.
        """
        descriptor, name = tempfile.mkstemp(suffix, "converter-", self._temporary)
        os.close(descriptor)
        return Path(name)

    def _converter(self) -> Ffmpeg | None:
        if not self._searched:
            program = shutil.which("ffmpeg")
            found = Ffmpeg(program, self._where) if program else None
            self._ffmpeg, self._searched = found, True
        return self._ffmpeg

    def _convert(
        self, source: Path, scratch: Path, edge_px: int, quality: int, low: bool
    ) -> Shrunk:
        if self._converter() is None:  # development on macOS
            command = ["sips", "-s", "format", "jpeg", "-Z", str(edge_px), str(source)]
            made = _run([*command, "--out", str(scratch)]).returncode == 0
        else:
            scale = f"'min({edge_px},iw)':'min({edge_px},ih)':force_original_aspect_ratio=decrease"
            wanted = ["-vf", f"scale={scale}", "-q:v", str(quality), "-c:v", "mjpeg"]
            ran = self._run_ffmpeg(source, scratch, wanted, low)
            if not ran:
                return ran
            made = True
        return Shrunk.DONE if made and files.usable(scratch) else Shrunk.NO_PICTURE

    def _run_ffmpeg(self, source: Path, scratch: Path, wanted: list[str], low: bool) -> Shrunk:
        """Run ffmpeg on the first picture of `source` into `scratch`, as `wanted` says."""
        converter = self._converter()
        if converter is None:
            return Shrunk.NOT_NOW
        return converter.run(source, scratch, wanted, low, image_kind(source))


def _run(command: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, capture_output=True, timeout=TIMEOUT_S, check=False)

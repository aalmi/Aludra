"""The converter runs without rights, within limits and opens no file by name (photos/ffmpeg.py).

Stand-ins for ffmpeg and prlimit show what is started and how. Where the real programs are
installed (Linux, the device), a picture that claims to be huge shows that the limit holds.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

from service.frame_service.photos import ffmpeg, images
from service.frame_service.photos.ffmpeg import Ffmpeg, Surroundings
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

FFMPEG = "service.frame_service.photos.ffmpeg"

# Copies the picture it was handed as an open file to standard output and notes its arguments.
FAKE_FFMPEG = """#!{python}
import json, os, sys
arguments = sys.argv[1:]
descriptor = int(arguments[arguments.index("-fd") + 1])
with open({record!r}, "w") as record:
    json.dump(arguments, record)
sys.stdout.buffer.write(os.read(descriptor, 1000))
"""
# Notes its own arguments and starts what follows "--", as prlimit does.
FAKE_PRLIMIT = """#!{python}
import json, os, sys
with open({record!r}, "w") as record:
    json.dump(sys.argv[1:], record)
rest = sys.argv[sys.argv.index("--") + 1:]
os.execv(rest[0], rest)
"""


def write_program(path: Path, text: str, record: Path) -> str:
    """Write a stand-in program that notes its arguments in `record`. Return its path."""
    path.write_text(text.format(python=sys.executable, record=str(record)), encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def huge_png(path: Path, side: int) -> None:
    """Write a black PNG of `side` x `side` pixels of one bit: a small file, a huge picture."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    row = b"\x00" * (1 + side // 8)
    compressor = zlib.compressobj(9)
    data = b"".join(compressor.compress(row) for _ in range(side)) + compressor.flush()
    header = struct.pack(">IIBBBBB", side, side, 1, 0, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", data)
    path.write_bytes(png + chunk(b"IEND", b""))


class CommandTest(unittest.TestCase):
    """What is started: prlimit with the limits, then ffmpeg on an open file."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        self.ffmpeg_record, self.prlimit_record = (
            self.root / "ffmpeg.json",
            self.root / "prlimit.json",
        )
        self.program = write_program(self.root / "ffmpeg", FAKE_FFMPEG, self.ffmpeg_record)
        prlimit = write_program(self.root / "prlimit", FAKE_PRLIMIT, self.prlimit_record)
        with (
            mock.patch(f"{FFMPEG}.shutil.which", return_value=prlimit),
            mock.patch(f"{FFMPEG}.os.geteuid", return_value=1000),
        ):
            self.converter = Ffmpeg(self.program, Surroundings(False))

    def test_the_picture_goes_in_as_an_open_file_and_comes_out_on_standard_output(self) -> None:
        picture, output = self.root / "secret name.jpg", self.root / "out.jpg"
        picture.write_bytes(b"\xff\xd8\xff picture")
        self.assertTrue(self.converter.run(picture, output, ["-c:v", "mjpeg"], False, "jpeg"))
        self.assertEqual(output.read_bytes(), b"\xff\xd8\xff picture")
        arguments = json.loads(self.ffmpeg_record.read_text())
        self.assertNotIn(str(picture), arguments, "ffmpeg opens no file by name")
        self.assertNotIn(str(output), arguments)
        self.assertEqual(arguments[arguments.index("-protocol_whitelist") + 1], "fd,pipe")
        self.assertEqual(arguments[arguments.index("-i") + 1], "fd:")
        self.assertEqual(arguments[arguments.index("-f") + 1], "jpeg_pipe", "its demuxer only")
        self.assertEqual(arguments[arguments.index("-codec_whitelist") + 1], "mjpeg")
        self.assertLess(arguments.index("-codec_whitelist"), arguments.index("-i"), "for input")
        self.assertEqual(arguments[-5:], ["-threads", "2", "-f", "image2pipe", "pipe:1"])

    def test_limits_of_memory_time_and_output(self) -> None:
        picture, output = self.root / "a.jpg", self.root / "out.jpg"
        picture.write_bytes(b"\xff\xd8\xff")
        self.converter.run(picture, output, [], False, "jpeg")
        limits = json.loads(self.prlimit_record.read_text())
        wanted = [f"--as={1536 * 1024**2}", f"--stack={2 * 1024**2}", "--cpu=120"]
        self.assertEqual(limits[:4], [*wanted, f"--fsize={64 * 1024**2}"])
        self.assertEqual(limits[5], self.program)

    def test_low_priority(self) -> None:
        command = self.converter.command(7, [], True, "png")
        self.assertEqual(command[:3], ["nice", "-n", "12"])
        self.assertEqual(command[command.index("-fd") + 1], "7")


# Starts a child that would leave a mark after two seconds, then sleeps for long.
STARTS_A_CHILD = """
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2); open({marker!r}, 'w')"])
time.sleep(30)
"""


class RunTest(unittest.TestCase):
    """How a run ends: its error output is bounded, and the time limit ends all it started."""

    def setUp(self) -> None:
        self.root = temp_dir(self)
        with (
            mock.patch(f"{FFMPEG}.shutil.which", return_value=None),
            mock.patch(f"{FFMPEG}.os.geteuid", return_value=1000),
            mock.patch(f"{FFMPEG}.journal.log"),
        ):
            self.converter = Ffmpeg(sys.executable, Surroundings(False))
        self.picture = (self.root / "a.jpg").open("wb+")
        self.addCleanup(self.picture.close)

    def start(self, script: str, output: object) -> ffmpeg.Done:
        command = [sys.executable, "-c", script]
        return self.converter._start(command, self.picture.fileno(), output)

    def test_only_the_end_of_the_error_output_is_kept(self) -> None:
        script = "import sys; sys.stderr.write('x' * 3_000_000 + 'the reason')"
        with (self.root / "out").open("wb") as output:
            done = self.start(script, output)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(len(done.stderr), ffmpeg.ERROR_TAIL_BYTES)
        self.assertTrue(done.stderr.endswith(b"the reason"))

    def test_only_the_beginning_of_a_description_is_kept(self) -> None:
        done = self.start("import sys; sys.stdout.write('{' * 3_000_000)", subprocess.PIPE)
        self.assertEqual(len(done.stdout), ffmpeg.PROBE_LIMIT_BYTES)

    def test_the_time_limit_ends_the_converter_and_what_it_started(self) -> None:
        marker = self.root / "child-lived"
        started = time.monotonic()
        with (
            mock.patch(f"{FFMPEG}.TIMEOUT_S", 0.5),
            mock.patch(f"{FFMPEG}.journal.log") as log,
            (self.root / "out").open("wb") as output,
        ):
            done = self.start(STARTS_A_CHILD.format(marker=str(marker)), output)
        self.assertLess(time.monotonic() - started, 20, "not the 30 s of the converter")
        self.assertNotEqual(done.returncode, 0)
        log.assert_called_once_with("converter: stopped after 0.5 s")
        time.sleep(2.5)
        self.assertFalse(marker.exists(), "the child of the converter was ended with it")


class CollectedTest(unittest.TestCase):
    """The kill at the time limit never hits a number the converter has given back."""

    def test_a_converter_collected_at_the_time_limit_is_not_killed(self) -> None:
        process = mock.Mock(pid=4_000_000, returncode=None)
        collecting = threading.Lock()
        with mock.patch.object(os, "killpg") as kill, mock.patch.object(ffmpeg, "ending"):
            with collecting:  # the converter ended and is being collected
                limit = threading.Thread(
                    target=ffmpeg._kill_session, args=(process, collecting, mock.Mock())
                )
                limit.start()
                time.sleep(0.1)
                process.returncode = 0
            limit.join(5)
            self.assertEqual(kill.call_count, 0, "its number may be another's by now")
            process.returncode = None
            ffmpeg._kill_session(process, collecting, mock.Mock())
            self.assertEqual(kill.call_count, 1, "one still running is ended")

    def test_the_exit_status_is_collected_under_the_lock(self) -> None:
        collecting = threading.Lock()
        with subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"]) as process:
            self.assertEqual(ffmpeg._collect(process, collecting), 3)
        self.assertFalse(collecting.locked())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("prlimit"), "needs ffmpeg and prlimit")
class RealLimitTest(unittest.TestCase):
    """With the real programs: 30 000 x 30 000 pixels fail instead of eating the memory."""

    def test_a_huge_picture_fails_within_the_limit(self) -> None:
        root = temp_dir(self)
        huge_png(root / "huge.png", 30_000)
        self.assertLess((root / "huge.png").stat().st_size, 1_000_000, "a small file")
        converter = Ffmpeg(str(shutil.which("ffmpeg")), Surroundings(False))
        started = time.monotonic()
        wanted = ["-vf", "scale=320:-1"]
        made = converter.run(root / "huge.png", root / "out.jpg", wanted, False, "png")
        self.assertFalse(made)
        self.assertLess(time.monotonic() - started, 120)

    def test_a_picture_is_read_as_its_kind_only(self) -> None:
        root = temp_dir(self)
        huge_png(root / "small.png", 64)
        converter = Ffmpeg(str(shutil.which("ffmpeg")), Surroundings(False))
        wanted = ["-c:v", "mjpeg"]
        self.assertTrue(converter.run(root / "small.png", root / "a.jpg", wanted, False, "png"))
        made = converter.run(root / "small.png", root / "b.jpg", wanted, False, "jpeg")
        self.assertFalse(made, "a PNG read as JPEG reaches neither PNG demuxer nor decoder")


class TurnsTest(unittest.TestCase):
    """One conversion at a time. What a surface waits for goes before the background work."""

    def test_a_surface_goes_before_the_waiting_background_work(self) -> None:
        turns = images._Turns()
        order: list[str] = []
        release = threading.Event()

        def convert(name: str, low: bool) -> None:
            with turns.turn(low):
                order.append(name)
                if name == "running":
                    release.wait(5)

        running = threading.Thread(target=convert, args=("running", True))
        running.start()
        wait_until(lambda: order == ["running"], timeout=5)
        later = [threading.Thread(target=convert, args=(f"card {n}", True)) for n in range(3)]
        for thread in later:
            thread.start()
        time.sleep(0.1)  # the card waits
        thumbnail = threading.Thread(target=convert, args=("thumbnail", False))
        thumbnail.start()
        self.assertTrue(wait_until(lambda: turns._urgent == 1, timeout=10), "the thumbnail waits")
        self.assertEqual(order, ["running"], "a running conversion is not interrupted")
        release.set()
        for thread in [running, *later, thumbnail]:
            thread.join(5)
        self.assertEqual(order[:2], ["running", "thumbnail"])
        self.assertEqual(sorted(order[2:]), ["card 0", "card 1", "card 2"])

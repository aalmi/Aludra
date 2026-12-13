"""On the device the converter runs locked in like a data part, or not at all (photos/ffmpeg.py).

Two kinds of tests. The command that is started, with the account and `prlimit` stood in:
they run everywhere. And the kernel doing it: a stand-in of ffmpeg that reports what it sees
and reaches, the same stand-in unconfined as the counter-proof, and the real ffmpeg converting
a PNG and a HEIC picture that lie in a covered folder. Those need Linux and root. Anywhere else
the module runs itself in the tools container (`kernel_route`, as `test_plugin_confinement.py`).
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from service.frame_service.paths import ONLY_HIDDEN_FROM_CONVERTER
from service.frame_service.photos import ffmpeg, images
from service.frame_service.photos.ffmpeg import INPUTS, Ffmpeg, Surroundings
from service.frame_service.photos.outcome import Shrunk
from service.tests import confinement_support as support
from service.tests import photo_samples
from service.tests.confinement_support import ConfinedCase, kernel_available
from service.tests.test_converter_limits import huge_png
from tests.lib import kernel_route
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

FFMPEG = "service.frame_service.photos.ffmpeg"
ACCOUNT = mock.Mock(pw_uid=4242, pw_gid=4243)
HIDDEN = (Path("/srv/aludra"), Path("/run"))
SLICE = "aludra-convert.slice"
# Stands in for ffmpeg: writes what it sees and reaches to its output, as JSON.
PROBE = """#!{python}
import ctypes, json, os, socket, sys

def attempt(action):
    try:
        return action()
    except OSError as error:
        return type(error).__name__

def read(path):
    with open(path) as file:
        return file.read()

def write(path):
    with open(path, "w") as file:
        file.write("x")
    return "written"

def connect(family, address):
    socket.socket(family, socket.SOCK_STREAM).connect(address)
    return "connected"

asked = json.loads({asked!r})
picture = int(sys.argv[sys.argv.index("-fd") + 1])
seen = {{
    "ids": [os.getuid(), os.getgid(), os.getgroups()],
    "pid": os.getpid(),
    "no_new_privs": ctypes.CDLL(None).prctl(39, 0, 0, 0, 0),
    "picture": os.read(picture, 100).decode(),
    "read": {{name: attempt(lambda: read(path)) for name, path in asked["read"].items()}},
    "listed": {{path: attempt(lambda: os.listdir(path)) for path in asked["list"]}},
    "written": {{path: attempt(lambda: write(path + "/x")) for path in asked["write"]}},
    "unix": attempt(lambda: connect(socket.AF_UNIX, asked["unix"])),
    "network": attempt(lambda: connect(socket.AF_INET, ("127.0.0.1", asked["port"]))),
}}
json.dump(seen, sys.stdout)
"""
# In a session of its own, not the group of the starter, as the first process of a confined run
# is from the start: outlives the time limit and would then leave its mark.
LEAVER = """#!{python}
import os, sys, time
if os.getsid(0) != os.getpid():
    sys.exit("in the session of the starter")
time.sleep({asked})
os.write(1, b"survivor")
"""
# Ends its starter with a signal to their group, lets go of its outputs, leaves the session and
# sleeps past any limit.
STARTER_KILLER = """#!{python}
import os, signal, time
os.kill(0, signal.SIGTERM)
os.close(1)
os.close(2)
try:
    os.setsid()
except OSError:
    pass  # it leads a session already
time.sleep({asked})
"""


def found(missing: str = "") -> mock.Mock:
    """Return a stand-in of shutil.which that finds prlimit, unless it is `missing`."""
    return mock.Mock(side_effect=lambda name: None if name == missing else f"/usr/bin/{name}")


class ConfinementTest(unittest.TestCase):
    """What goes before ffmpeg as root, on the device and in test mode."""

    def converter(
        self, device: bool, which: mock.Mock, account: object = ACCOUNT, slice_unit: str = SLICE
    ) -> Ffmpeg:
        """Return an Ffmpeg made as root with the given programs and account."""
        getpwnam = mock.Mock(return_value=account, side_effect=None if account else KeyError)
        where = Surroundings(device, HIDDEN, slice_unit or None)
        with (
            mock.patch(f"{FFMPEG}.os.geteuid", return_value=0),
            mock.patch(f"{FFMPEG}.shutil.which", which),
            mock.patch(f"{FFMPEG}.pwd.getpwnam", getpwnam),
            mock.patch(f"{FFMPEG}.journal.log") as self.log,
        ):
            return Ffmpeg("/usr/bin/ffmpeg", where)

    def test_a_scope_of_its_own_then_the_starter_that_locks_it_in(self) -> None:
        command = self.converter(True, found()).command(3, [], False, "heif")
        scope = ["/usr/bin/systemd-run", "--scope", "--quiet", "--collect", f"--slice={SLICE}"]
        self.assertEqual(command[: len(scope)], scope)
        rest = command[command.index("--") + 1 :]
        starter = [sys.executable, "-I", "-S", str(ffmpeg.STARTER), "4242", "4243"]
        self.assertEqual(rest[: len(starter)], starter)
        self.assertTrue(ffmpeg.STARTER.is_file(), "the starter is part of the service")
        rest = rest[len(starter) :]
        self.assertEqual(rest[: rest.index("--")], ["/srv/aludra", "/run"], "what is covered")
        rest = rest[rest.index("--") + 1 :]
        self.assertEqual(rest[0], "/usr/bin/prlimit")
        self.assertEqual(rest[rest.index("--") + 1], "/usr/bin/ffmpeg", "limits, then ffmpeg")
        self.assertEqual(rest[rest.index("-f") + 1 : rest.index("-f") + 4], ["mov", *_heif()])

    def test_without_a_slice_the_starter_comes_first(self) -> None:
        command = self.converter(True, found(), slice_unit="").command(3, [], True, "png")
        self.assertEqual(command[:4], ["nice", "-n", "12", sys.executable])

    def test_no_switch_of_user_by_the_service_itself(self) -> None:
        converter = self.converter(True, found())
        picture = temp_dir(self) / "a.jpg"
        picture.write_bytes(b"\xff\xd8\xff")
        with mock.patch(f"{FFMPEG}.subprocess.Popen") as popen:
            process = popen.return_value.__enter__.return_value
            process.stderr.read.return_value = b""
            process.wait.return_value = 0
            self.assertTrue(converter.run(picture, picture.with_name("o.jpg"), [], False, "jpeg"))
        self.assertNotIn("user", popen.call_args.kwargs, "the starter switches, once locked in")
        self.assertEqual(popen.call_args.kwargs["cwd"], "/", "never a covered place")
        self.assertEqual(popen.call_args.args[0][0], "/usr/bin/systemd-run")

    def test_on_the_device_nothing_runs_unconfined(self) -> None:
        cases = {
            "account": self.converter(True, found(), account=None),
            "prlimit": self.converter(True, found("prlimit")),
        }
        picture = temp_dir(self) / "a.jpg"
        picture.write_bytes(b"\xff\xd8\xff")
        for missing, converter in cases.items():
            self.assertFalse(converter.usable, missing)
            with mock.patch(f"{FFMPEG}.subprocess.Popen") as popen:
                made = converter.run(picture, picture.with_name("o.jpg"), [], False, "jpeg")
            self.assertFalse(made, missing)
            popen.assert_not_called()
        missing = "user aludra-convert or prlimit is missing"
        self.log.assert_called_once_with(f"{missing}: the converter does not run")

    def test_in_test_mode_as_root_it_runs_with_what_is_there(self) -> None:
        converter = self.converter(False, found(), account=None)
        self.assertTrue(converter.usable)
        command = converter.command(3, [], False, "png")
        self.assertEqual(command[0], "/usr/bin/prlimit")
        self.assertIn("test mode", self.log.call_args.args[0])

    def test_every_kind_of_image_has_its_demuxer_and_decoders(self) -> None:
        heads = [b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF89a", b"II*\x00"]
        kinds = {images.kind_of(head + bytes(32)) for head in heads} | {"webp", "heif", "bmp"}
        self.assertEqual(kinds, set(INPUTS))
        with mock.patch(f"{FFMPEG}.subprocess.Popen") as popen:
            path = temp_dir(self) / "a"
            path.write_bytes(b"x")
            self.assertFalse(self.converter(False, found()).run(path, path, [], False, "svg"))
        popen.assert_not_called()


class Kernel(ConfinedCase):
    """The converter confined by the kernel, as on the device (without the scope of systemd)."""

    def setUp(self) -> None:
        """Build the device with secrets in the covered folders and a listener in /run."""
        super().setUp()
        self.secrets = {
            "photo": str(self.file("srv/photos/secret.jpg")),
            "settings": str(self.file("etc/settings.json")),
            "runtime": str(self.file("run/frame/display-token")),
            "scratch": str(self.file("tmp/converter-other.jpg")),
        }
        # All the device covers, but for a place this project or the test's folder lies in
        # (a home directory, say): the starter and the stand-in have to stay in sight.
        needed = (REPO, self.root)
        more = [
            place
            for place in ONLY_HIDDEN_FROM_CONVERTER
            if not any(path.is_relative_to(place) for path in needed)
        ]
        self.hidden = (*self.covered, *more)
        self.picture = Path(self.secrets["photo"])
        self.output = self.root / "tmp/out"

    def converter(self, program: str, confined: bool = True, uid: int = 0) -> Ffmpeg:
        """Return an Ffmpeg as on the device (as nobody). Not `confined`: as root in test mode.

        `uid`: an account of its own in place of nobody, for a test that looks at its processes.
        """
        user = mock.Mock(pw_uid=uid, pw_gid=uid) if uid else self.account
        account = mock.Mock(return_value=user, side_effect=None if confined else KeyError)
        with mock.patch(f"{FFMPEG}.pwd.getpwnam", account), mock.patch(f"{FFMPEG}.journal.log"):
            return Ffmpeg(program, Surroundings(confined, self.hidden))

    def stand_in(self, text: str, asked: Any) -> str:
        """Write a stand-in of ffmpeg outside the covered folders. Return its path."""
        path = self.root / "bin/ffmpeg"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text.format(python=sys.executable, asked=asked), encoding="utf-8")
        path.chmod(0o755)
        path.parent.chmod(0o755)
        return str(path)

    def asked(self) -> str:
        """Return what the probe is to try, with listeners it must not reach."""
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        threading.Thread(target=listener.accept, daemon=True).start()
        unix = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(unix.close)
        address = f"/run/aludra-probe-{os.getpid()}.sock"
        unix.bind(address)
        self.addCleanup(Path(address).unlink)
        unix.listen(1)
        Path(address).chmod(0o666)
        asked = {
            "read": self.secrets,
            "list": ["/run", "/proc", "/var", str(self.root / "srv"), str(self.root / "tmp")],
            "write": ["/usr", "/dev/shm", str(self.root / "tmp"), str(self.root / "bin")],  # noqa: S108
            "unix": address,
            "port": listener.getsockname()[1],
        }
        return json.dumps(asked)

    def seen(self, confined: bool) -> dict[str, Any]:
        """Run the probe in place of ffmpeg and return what it reported."""
        converter = self.converter(self.stand_in(PROBE, self.asked()), confined)
        made = converter.run(self.picture, self.output, [], False, "jpeg")
        self.assertTrue(made, "the stand-in ran")
        seen: dict[str, Any] = json.loads(self.output.read_text(encoding="utf-8"))
        return seen

    def test_the_converter_sees_only_the_system_and_reaches_nothing(self) -> None:
        seen = self.seen(confined=True)
        self.assertEqual(seen["ids"], [self.account.pw_uid, self.account.pw_gid, []])
        self.assertEqual((seen["pid"], seen["no_new_privs"]), (1, 1), "first of its namespace")
        self.assertEqual(seen["picture"], "secret", "its picture: an open file, no name")
        self.assertEqual(set(seen["read"].values()), {"FileNotFoundError"}, seen["read"])
        self.assertEqual(set(map(str, seen["listed"].values())), {"[]"}, seen["listed"])
        self.assertEqual(set(seen["written"].values()), {"OSError"}, "everything read-only")
        self.assertEqual(seen["unix"], "FileNotFoundError", "/run is covered")
        self.assertEqual(seen["network"], "OSError", "no network of its own")

    def test_counter_proof_unconfined_the_same_probe_sees_and_reaches_it_all(self) -> None:
        seen = self.seen(confined=False)
        self.assertEqual(set(seen["read"].values()), {"secret"})
        self.assertTrue(all(seen["listed"].values()), seen["listed"])
        self.assertEqual(set(seen["written"].values()), {"written"})
        self.assertEqual((seen["unix"], seen["network"]), ("connected", "connected"))
        for place in ("/usr", "/dev/shm"):  # noqa: S108 - what the probe left as root
            Path(place, "x").unlink()

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_the_real_converter_still_converts_from_and_into_covered_folders(self) -> None:
        converter = self.converter(str(shutil.which("ffmpeg")))
        huge_png(self.picture, 64)
        wanted = ["-vf", "scale=32:-1", "-c:v", "mjpeg"]
        self.assertTrue(converter.run(self.picture, self.output, wanted, False, "png"))
        self.assertEqual(self.output.read_bytes()[:3], b"\xff\xd8\xff")
        if not photo_samples.converter_reads_heic():
            self.skipTest(photo_samples.HEIC_UNREADABLE)
        shutil.copyfile(photo_samples.HEIC_TILES, self.picture)
        self.assertTrue(converter.run(self.picture, self.output, wanted, False, "heif"), "tiles")
        self.assertEqual(self.output.read_bytes()[:3], b"\xff\xd8\xff")

    def test_a_converter_that_left_its_group_ends_at_the_time_limit(self) -> None:
        converter = self.converter(self.stand_in(LEAVER, 3))
        with mock.patch(f"{FFMPEG}.TIMEOUT_S", 1), mock.patch(f"{FFMPEG}.journal.log") as log:
            self.assertFalse(converter.run(self.picture, self.output, [], False, "jpeg"))
        log.assert_any_call("converter: stopped after 1 s")
        time.sleep(3)  # a survivor would wake up now and leave its mark
        self.assertEqual(self.output.read_bytes(), b"", "it was ended with its namespace")

    def starter_killer(self, uid: int, stand_in: str = "") -> mock.Mock:
        """Run the stand-in that signals its group, time limit 1 s. Return the journal's log.

        `stand_in`: what the first process does in place of standing alone (the counter-proofs).
        """
        self.addCleanup(support.end_processes_of, uid)
        program = self.stand_in(STARTER_KILLER, 60)
        starter = self.weakened(ffmpeg.STARTER, stand_in) if stand_in else ffmpeg.STARTER
        with mock.patch(f"{FFMPEG}.STARTER", starter):
            converter = self.converter(program, uid=uid)
        with mock.patch(f"{FFMPEG}.TIMEOUT_S", 1), mock.patch(f"{FFMPEG}.journal.log") as log:
            self.assertFalse(converter.run(self.picture, self.output, [], False, "jpeg"))
        return log

    def test_a_signal_to_the_group_does_not_reach_the_starter_of_the_converter(self) -> None:
        log = self.starter_killer(47_021)
        log.assert_any_call("converter: stopped after 1 s")  # the starter lived to the limit
        self.assertTrue(support.nothing_left_of(47_021), "ended at the time limit")

    def test_a_converter_whose_starter_has_ended_is_ended_with_the_run(self) -> None:
        # As before in the session of its starter, which its signal ends: the handle alone holds.
        log = self.starter_killer(47_022, support.SAME_SESSION)
        self.assertNotIn(mock.call("converter: stopped after 1 s"), log.mock_calls)
        self.assertTrue(support.nothing_left_of(47_022), "ended through its handle")

    def test_counter_proof_without_session_and_handle_the_converter_outlives_its_run(self) -> None:
        self.starter_killer(47_023, support.NO_HANDLE)
        time.sleep(2)  # past the time limit of 1 s
        self.assertTrue(support.processes_of(47_023), "nobody ended the converter")

    def test_a_failed_confinement_keeps_the_converter_from_running(self) -> None:
        program = self.stand_in(PROBE, self.asked())
        with mock.patch(f"{FFMPEG}.STARTER", self.root / "bin/no-starter.py"):
            converter = self.converter(program)
        with mock.patch(f"{FFMPEG}.journal.log"):
            made = converter.run(self.picture, self.output, [], False, "jpeg")
        self.assertIs(made, Shrunk.NOT_NOW, "the picture was not even tried")
        self.assertEqual(self.output.read_bytes(), b"", "nothing ran in its place")


class InContainer(unittest.TestCase):
    """Runs this module as root in the tools container, with the right to make namespaces."""

    def test_kernel_tests_pass_in_the_container(self) -> None:
        names = [name for name in dir(Kernel) if name.startswith("test_")]
        kernel_route.run_in_container(self, __name__, names)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the command tests, and the kernel tests either right here or through the container."""
    del tests, pattern  # the suite is built from the classes, the pattern is not used
    return kernel_route.suite(loader, (ConfinementTest,), Kernel, InContainer, kernel_available())


def _heif() -> list[str]:
    return ["-codec_whitelist", "hevc,libdav1d"]

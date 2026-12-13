"""Safe files, the journal and the write window with a faked mount."""

from __future__ import annotations

import contextlib
import io
import os
import stat
import time
import unittest
from pathlib import Path
from typing import Callable, TypeVar
from unittest import mock

from service.frame_service import card_files, files, journal, write_window
from service.frame_service.write_window import WriteWindow
from tests.lib.temp import temp_dir
from tests.lib.waiting import wait_until

Result = TypeVar("Result")
FSTAB_PROTECTED = """\
# <file system> <mount point> <type> <options> <dump> <pass>
UUID=1234-ABCD  /boot/efi  vfat  umask=0077  0  1
UUID=0a1b2c3d   /          ext4  ro,noatime,errors=remount-ro  0  1
tmpfs           /tmp       tmpfs rw,size=128m  0  0
"""
FSTAB_WRITABLE = """\
UUID=0a1b2c3d   /          ext4  noatime,errors=remount-ro  0  1
# UUID=0a1b2c3d /          ext4  ro  0  1
/dev/sdb1       /media/card  vfat  ro  0  0
incomplete /
"""


def printed(action: Callable[[], Result]) -> tuple[Result, list[str]]:
    """Run `action`. Return its result and the lines it wrote to the journal."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        result = action()
    return result, output.getvalue().splitlines()


def hidden_files(folder: Path) -> list[str]:
    """Return the names of the hidden files in a directory."""
    return [path.name for path in folder.glob(".*")]


class JournalCase(unittest.TestCase):
    """A temporary directory and a journal that has not been written to yet."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        journal._last_note.clear()


class JournalTest(JournalCase):
    """Errors the service carries on after are written to the journal, briefly."""

    def test_remove(self) -> None:
        file = self.folder / "rest.tmp"
        file.write_text("x")
        self.assertEqual(printed(lambda: files.remove(file)), (True, []))
        self.assertEqual(printed(lambda: files.remove(file)), (False, []))
        (self.folder / "folder").mkdir()
        removed, lines = printed(lambda: files.remove(self.folder / "folder"))
        self.assertFalse(removed)
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("remove file: "), lines)
        self.assertTrue((self.folder / "folder").is_dir())

    def test_one_line_per_minute_and_place(self) -> None:
        def three_errors() -> None:
            for place in ("brightness", "brightness", "image cache"):
                journal.note(place, OSError(5, "Input/output error"))

        _, lines = printed(three_errors)
        self.assertEqual([line.split(":")[0] for line in lines], ["brightness", "image cache"])
        self.assertEqual(lines[0], "brightness: OSError: [Errno 5] Input/output error")
        with mock.patch.object(journal, "QUIET_S", 0.0):
            _, lines = printed(three_errors)
        self.assertEqual(len(lines), 3, "after the quiet time the place is reported again")

    def test_a_note_is_one_short_line(self) -> None:
        _, lines = printed(lambda: journal.note("feed", ValueError("x" * 5000)))
        self.assertEqual([len(line) for line in lines], [journal.MAX_LINE])

    def test_missing_file_is_reported_unless_expected(self) -> None:
        error = FileNotFoundError(2, "No such file or directory")
        _, lines = printed(lambda: journal.note("read a", error, missing_ok=True))
        self.assertEqual(lines, [])
        _, lines = printed(lambda: journal.note("read a", error))
        self.assertEqual(len(lines), 1)
        _, lines = printed(lambda: journal.note("read b", PermissionError(13, "x"), True))
        self.assertEqual(len(lines), 1)

    def test_trace_shows_where_it_happened(self) -> None:
        def fail_and_report() -> None:
            try:
                raise RuntimeError("unexpected")
            except RuntimeError:
                journal.trace("worker failed")

        _, lines = printed(fail_and_report)
        self.assertEqual(lines[0], "worker failed")
        self.assertIn("Traceback", lines[1])
        self.assertIn("RuntimeError: unexpected", lines)

    def test_reading_key_value_file(self) -> None:
        result = printed(lambda: card_files.read_key_value_file(self.folder / "missing.txt"))
        self.assertEqual(result, ({}, []))
        unreadable = self.folder / "wifi.txt"
        unreadable.mkdir()
        values, lines = printed(lambda: card_files.read_key_value_file(unreadable))
        self.assertEqual(values, {})
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("read wifi.txt: "), lines)

    def test_reading_key_value_file_with_broken_text(self) -> None:
        file = self.folder / "a.txt"
        file.write_bytes(b"\xff\xfe=x\nname = M\xc3\xbcller \r\n#name=other\n=empty key\nrest")
        values = card_files.read_key_value_file(file)
        self.assertEqual(values["name"], "Müller")
        self.assertEqual(values[""], "empty key")
        self.assertEqual(len(values), 3)


class WriteAtomicTest(JournalCase):
    """A file is replaced completely or not at all."""

    def test_content_and_mode(self) -> None:
        target = self.folder / "a.txt"
        files.write_atomic(target, "Grüße\n")
        self.assertEqual(target.read_bytes(), "Grüße\n".encode())
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)
        files.write_atomic(target, b"\x00\x01", 0o600)
        self.assertEqual(target.read_bytes(), b"\x00\x01")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(hidden_files(self.folder), [])

    def test_mode_does_not_depend_on_the_umask(self) -> None:
        previous = os.umask(0o077)
        self.addCleanup(os.umask, previous)
        files.write_atomic(self.folder / "a.txt", "x", 0o644)
        self.assertEqual(stat.S_IMODE((self.folder / "a.txt").stat().st_mode), 0o644)

    def test_failure_keeps_the_old_file_and_leaves_nothing(self) -> None:
        target = self.folder / "a.txt"
        target.write_text("old")
        with mock.patch.object(os, "fsync", side_effect=OSError(5, "Input/output error")):
            _, lines = printed(lambda: self.assertRaises(OSError, files.write_atomic, target, "n"))
        self.assertEqual(lines, [])
        self.assertEqual(target.read_text(), "old")
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ["a.txt"])

    def test_target_that_cannot_be_replaced(self) -> None:
        target = self.folder / "folder"
        (target / "inside").mkdir(parents=True)
        with self.assertRaises(OSError):
            files.write_atomic(target, "new")
        self.assertEqual(hidden_files(self.folder), [])
        with self.assertRaises(OSError):
            files.write_atomic(self.folder / "missing" / "a.txt", "new")

    def test_temporary_name_is_hidden_and_next_to_the_target(self) -> None:
        name = files.temporary_name(self.folder / "a.txt")
        self.assertEqual(name.parent, self.folder)
        self.assertTrue(name.name.startswith(".a.txt."))
        self.assertTrue(name.name.endswith(".new"))
        self.assertTrue(files.temporary_name(self.folder / "a.txt", ".tmp").name.endswith(".tmp"))

    def test_usable(self) -> None:
        file = self.folder / "a.jpg"
        self.assertFalse(files.usable(file))
        file.touch()
        self.assertFalse(files.usable(file), "an empty file is what a power cut leaves")
        file.write_bytes(b"x")
        self.assertTrue(files.usable(file))


class CopyAndJsonTest(JournalCase):
    """Copying a finished file into place and reading JSON files."""

    def test_copy_into_place(self) -> None:
        source = self.folder / "source.bin"
        source.write_bytes(os.urandom(600_000))  # more than one chunk
        target = self.folder / "deep" / "er" / "target.bin"
        files.copy_into_place(source, target)
        self.assertEqual(target.read_bytes(), source.read_bytes())
        self.assertEqual(hidden_files(target.parent), [])
        source.write_bytes(b"second")
        files.copy_into_place(source, target)
        self.assertEqual(target.read_bytes(), b"second")

    def test_copy_of_a_missing_file(self) -> None:
        target = self.folder / "target.bin"
        target.write_bytes(b"old")
        with self.assertRaises(FileNotFoundError):
            files.copy_into_place(self.folder / "missing.bin", target)
        self.assertEqual(target.read_bytes(), b"old")
        self.assertEqual(hidden_files(self.folder), [])

    def test_read_json_object(self) -> None:
        file = self.folder / "a.json"
        self.assertEqual(printed(lambda: files.read_json_object(file)), ({}, []))
        file.write_text('{"a": [1, 2], "b": "ü"}', encoding="utf-8")
        self.assertEqual(
            printed(lambda: files.read_json_object(file)), ({"a": [1, 2], "b": "ü"}, [])
        )
        for text in ("[1, 2]", '"text"', "5", "null"):
            file.write_text(text)
            self.assertEqual(printed(lambda: files.read_json_object(file)), ({}, []), text)

    def test_read_damaged_json(self) -> None:
        file = self.folder / "a.json"
        nested = b"[" * 200_000  # deeper than Python goes
        for number, content in enumerate((b'{"a": ', b"", b"\xff\xfe{}", nested)):
            journal._last_note.clear()
            file.write_bytes(content)
            value, lines = printed(lambda: files.read_json_object(file))
            self.assertEqual(value, {}, number)
            self.assertEqual(len(lines), 1, lines)
            self.assertTrue(lines[0].startswith("read a.json: "), lines)


class FstabTest(JournalCase):
    """Whether the root file system is write-protected, read from the file system table."""

    def protected(self, text: str) -> bool:
        table = self.folder / "fstab"
        table.write_text(text, encoding="utf-8")
        return write_window.root_is_protected(table)

    def test_sample_tables(self) -> None:
        self.assertTrue(self.protected(FSTAB_PROTECTED))
        self.assertFalse(self.protected(FSTAB_WRITABLE))
        self.assertFalse(self.protected(""))
        self.assertTrue(self.protected("/dev/sda2 / ext4 noatime,ro"))
        self.assertTrue(self.protected("  /dev/sda2\t/\text4\tro\t0\t1\n"))
        self.assertFalse(self.protected("/dev/sda2 / ext4 rw,relatime 0 1\n"))
        self.assertFalse(self.protected("/dev/sda2 / ext4 defaults 0 1\n/dev/sda3 /ro ext4 ro 0 2"))

    def test_last_entry_for_the_root_counts(self) -> None:
        self.assertFalse(self.protected("/dev/a / ext4 ro 0 1\n/dev/a / ext4 rw 0 1\n"))
        self.assertTrue(self.protected("/dev/a / ext4 rw 0 1\n/dev/a / ext4 ro 0 1\n"))

    def test_missing_table(self) -> None:
        missing = self.folder / "none"
        value, lines = printed(lambda: write_window.root_is_protected(missing))
        self.assertFalse(value)
        self.assertEqual(len(lines), 1, lines)


class WindowNeededTest(JournalCase):
    """The root is opened only for a data area that lies on it (not on a partition of its own)."""

    def setUp(self) -> None:
        super().setUp()
        self.table = self.folder / "fstab"
        self.table.write_text(FSTAB_PROTECTED, encoding="utf-8")
        self.data = self.folder / "data"
        self.data.mkdir()

    def test_a_data_area_on_the_protected_root_needs_the_window(self) -> None:
        self.assertTrue(write_window.window_needed(self.table, self.data, root=self.folder))

    def test_a_data_area_of_its_own_needs_none(self) -> None:
        # /dev is a file system of its own on every system the tests run on, like `data`.
        other = Path("/dev")
        self.assertNotEqual(other.stat().st_dev, self.folder.stat().st_dev)
        self.assertFalse(write_window.window_needed(self.table, self.data, root=other))

    def test_a_writable_root_needs_none(self) -> None:
        self.table.write_text(FSTAB_WRITABLE, encoding="utf-8")
        self.assertFalse(write_window.window_needed(self.table, self.data, root=self.folder))

    def test_a_data_area_that_cannot_be_looked_at_counts_as_on_the_root(self) -> None:
        missing = self.folder / "none"
        value, lines = printed(
            lambda: write_window.window_needed(self.table, missing, root=self.folder)
        )
        self.assertTrue(value, "opening once too often does no harm, writing nothing does")
        self.assertEqual(len(lines), 1, lines)


class WriteWindowTest(JournalCase):
    """One scenario. The window object keeps its state between the steps."""

    def setUp(self) -> None:
        super().setUp()
        self.read_only = True
        self.mountable = True
        self.calls: list[str] = []
        # Linger 0.3 s instead of 4 s, retry 0.6 s instead of 20 s.
        self.window = WriteWindow(active=True)
        patches = (
            mock.patch.object(write_window, "LINGER_S", 0.3),
            mock.patch.object(write_window, "RETRY_S", 0.6),
            mock.patch.object(self.window, "_mount", self.mount),
            mock.patch.object(self.window, "_read_only", lambda: self.read_only),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def mount(self, mode: str) -> bool:
        self.calls.append(mode)
        if self.mountable:
            self.read_only = mode == "ro"
        return self.mountable

    def closed_again(self) -> bool:
        """Wait (up to 3 s) until the window has remounted read-only."""
        return bool(wait_until(lambda: self.calls[-1] == "ro" and self.read_only, timeout=3))

    def test_write_window(self) -> None:
        self.opening_and_closing()
        self.closed_from_outside()

    def opening_and_closing(self) -> None:
        window = self.window
        with window:
            self.assertEqual(self.calls, ["rw"])
            self.assertFalse(self.read_only)
            with window:
                pass
            self.assertEqual(self.calls, ["rw"], "nested: no further mount, stays open")
        with window:
            pass
        self.assertEqual(self.calls, ["rw"], "opened again while lingering: no further process")
        self.closed_again()
        self.assertEqual(self.calls, ["rw", "ro"])
        self.assertTrue(self.read_only)

    def closed_from_outside(self) -> None:
        window = self.window
        with window:
            self.read_only = True  # someone else closes the system
            with window:
                self.assertEqual(self.calls, ["rw", "ro", "rw", "rw"])
                self.assertFalse(self.read_only)

    def test_failed_closing_is_tried_again(self) -> None:
        with self.window:
            self.mountable = False
        self.assertTrue(wait_until(lambda: self.calls.count("ro") >= 2, timeout=3), self.calls)
        self.assertFalse(self.read_only)
        self.mountable = True
        self.assertTrue(self.closed_again(), self.calls)

    def test_failed_opening_is_reported_once(self) -> None:
        self.mountable = False

        def enter_three_times() -> None:
            for _ in range(3):
                with self.window:
                    pass

        _, lines = printed(enter_three_times)
        self.assertEqual(self.calls, ["rw", "rw", "rw"])
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("could not be opened", lines[0])

    def test_closing_now_does_not_wait_for_the_linger_time(self) -> None:
        with self.window:
            pass
        self.assertEqual(self.calls, ["rw"])
        self.window.close_now()
        self.assertEqual((self.calls, self.read_only), (["rw", "ro"], True))
        time.sleep(0.5)  # longer than the linger time: its timer was cancelled
        self.assertEqual(self.calls, ["rw", "ro"])

    def test_closing_now_leaves_a_writer_and_an_untouched_system_alone(self) -> None:
        self.window.close_now()
        self.assertEqual(self.calls, [], "never opened: nothing to close")
        with self.window:
            self.window.close_now()
            self.assertEqual(self.calls, ["rw"], "someone is writing")
        self.assertTrue(self.closed_again(), self.calls)

    def test_error_inside_still_closes(self) -> None:
        with self.assertRaises(KeyError), self.window:
            raise KeyError("x")
        self.assertTrue(self.closed_again(), self.calls)

    def test_inactive_window_does_nothing(self) -> None:
        self.window.active = False
        with self.window, self.window:
            pass
        time.sleep(0.5)  # longer than the linger time
        self.assertEqual(self.calls, [])

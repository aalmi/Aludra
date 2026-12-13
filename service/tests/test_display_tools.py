"""Tools of the display that can be checked without Qt and without Docker.

They are tested here because this is where the unit tests of the project are collected.
"""

from __future__ import annotations

import os
import shutil
import signal
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from service.tests.plugin_support import parsed
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir
from tests.static import qml_rules

CONTAINER = REPO / "display/tools/container.sh"
SHIPPED = REPO / "build/shipped-plugins.sh"
# Stands in for Docker: says it runs, builds nothing and prints the arguments of `run`.
FAKE_DOCKER = """#!/bin/sh
case "$1" in
    run) shift; printf '%s\\n' "$@" ;;
esac
"""


class QmlRules(unittest.TestCase):
    """What qmlformat 6.8 would spoil silently and tests Qt would never run are refused."""

    def test_optional_access_with_brackets_or_parentheses_is_found(self) -> None:
        text = "a: table?.[key]\nb: table?.name\nc: call?.(1)\nd: x ? .5 : [1]\n// e: a?.[b]\n"
        self.assertEqual(qml_rules.findings_in(text), [1, 3])
        self.assertEqual(qml_rules.findings_in("f: a?.b?.c ?? (d ? [e] : f)\n"), [])

    def test_test_named_like_rows_of_a_test_is_found(self) -> None:
        text = (
            "function test_model_maps_the_data() {}\n"
            "    function test_views_data(): var {}\n"
            "    function test_views(view) {}\n"
            "function helper_data() {}\n"
            "// function test_comment_data() {}\n"
            "    function test_cut_data ( ) {}\n"
        )
        self.assertEqual(qml_rules.unrun_tests_in(text), [1, 6])
        self.assertEqual(qml_rules.unrun_tests_in("function test_rows(row) {}\n"), [])

    def test_time_of_day_read_directly_is_found(self) -> None:
        text = "a: Date.now()\nb: new Date()\nc: new Date(ms)\nd: Device.now()\n// e: Date.now()\n"
        self.assertEqual(qml_rules.wall_clock_reads_in(text), [1, 2])

    def test_time_of_day_is_read_in_one_place_of_the_frame_only(self) -> None:
        def messages(path: str) -> list[str]:
            with mock.patch.object(Path, "read_text", return_value="x: Date.now()\n"):
                return qml_rules.check_qml([path])

        self.assertEqual(len(messages("display/qml/app/Stage.qml")), 1)
        self.assertEqual(messages("display/qml/Frame/Device.qml"), [])
        self.assertEqual(messages("plugins/clock/Card.qml"), [], "plugins are not the frame")

    def test_no_qml_file_of_the_project_uses_it(self) -> None:
        files = qml_rules.qml_files()
        self.assertIn("display/qml/Frame/Style.qml", files)
        self.assertFalse([name for name in files if "/build/" in name])
        self.assertEqual(qml_rules.check_qml(files), [])

    def test_only_qml_files_are_looked_at(self) -> None:
        self.assertEqual(qml_rules.check_qml(["display/tools/shots/Views.js"]), [])


class ShippedPlugins(unittest.TestCase):
    """Which plugins the builds put onto the device."""

    def shipped(self, directory: Path) -> list[str]:
        done = subprocess.run(
            [str(SHIPPED), str(directory)], capture_output=True, text=True, check=True
        )
        return done.stdout.split()

    def test_template_stays_behind_everything_else_goes(self) -> None:
        folder = temp_dir(self)
        described = {"alpha": "{}", "beta": '{"id": "beta",\n "shipped" : false}', "gamma": None}
        for name, description in described.items():
            (folder / name).mkdir()
            if description is not None:
                (folder / name / "plugin.json").write_text(description, encoding="utf-8")
        self.assertEqual(self.shipped(folder), ["alpha"])
        self.assertEqual(self.shipped(folder / "none"), [])

    def test_description_says_whether_a_plugin_is_shipped(self) -> None:
        self.assertTrue(parsed().shipped)
        self.assertFalse(parsed(shipped=False).shipped)
        with self.assertRaisesRegex(ValueError, "shipped must be true or false"):
            parsed(shipped="no")

    def test_the_program_of_the_device_leaves_out_what_is_not_shipped(self) -> None:
        # build/program.sh is what build.sh and the migration bundle run. It runs here against
        # a small source tree, so the template stays behind and a real plugin goes along.
        source, root = temp_dir(self), temp_dir(self)
        for folder in (
            "service/frame_service",
            "service/devices",
            "remote/page",
            "LICENSES",
            "build",
        ):
            (source / folder).mkdir(parents=True)
        for name in ("LICENSE", "NOTICE", "LICENSES/Unicode-3.0.txt", "LICENSES/BSD-2-Clause.txt"):
            (source / name).write_text("text\n", encoding="utf-8")
        for name in ("program.sh", "shipped-plugins.sh"):
            shutil.copy(REPO / "build" / name, source / "build" / name)
        for name, description in (("alpha", "{}"), ("template", '{"shipped": false}')):
            (source / "plugins" / name).mkdir(parents=True)
            (source / "plugins" / name / "plugin.json").write_text(description, encoding="utf-8")
        subprocess.run(
            ["bash", str(source / "build/program.sh"), str(source), str(root)],
            capture_output=True,
            text=True,
            check=True,
        )
        plugins = root / "usr/local/lib/aludra/plugins"
        self.assertEqual(sorted(path.name for path in plugins.iterdir()), ["alpha"])

    # The display side (display/tools/build.sh) needs Qt 6.8 or Docker to run at all, so it is
    # not run here. That it asks the same script is all that can be checked without that.
    def test_the_build_of_the_display_asks_the_same_list(self) -> None:
        text = (REPO / "display/tools/build.sh").read_text(encoding="utf-8")
        self.assertRegex(text, r'(?m)^for name in \$\("\$repo/build/shipped-plugins\.sh"')


class Container(unittest.TestCase):
    """What `container.sh` hands to the container."""

    def arguments(self, *options: str, **environment: str) -> list[str]:
        folder = temp_dir(self)
        docker = folder / "docker"
        docker.write_text(FAKE_DOCKER, encoding="utf-8")
        docker.chmod(docker.stat().st_mode | stat.S_IXUSR)
        path = f"{folder}{os.pathsep}/usr/bin{os.pathsep}/bin"
        done = subprocess.run(
            [str(CONTAINER), *options, "true"],
            env={"PATH": path, **environment},
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout.splitlines()

    def test_size_of_the_screen_reaches_the_container_when_it_is_set(self) -> None:
        arguments = self.arguments(ALUDRA_SCREEN="800x1280")
        self.assertIn("ALUDRA_SCREEN=800x1280", arguments)
        self.assertEqual(arguments[arguments.index("ALUDRA_SCREEN=800x1280") - 1], "--env")
        self.assertEqual(arguments[-1], "true")

    def test_without_a_size_nothing_is_handed_over(self) -> None:
        arguments = self.arguments()
        self.assertFalse([argument for argument in arguments if "ALUDRA_SCREEN" in argument])
        self.assertIn("TZ=Europe/Berlin", arguments)

    def test_compiled_files_are_kept_in_a_volume(self) -> None:
        arguments = self.arguments()
        self.assertEqual(
            arguments[arguments.index("aludra-display-ccache:/ccache") - 1], "--volume"
        )
        self.assertIn("CCACHE_DIR=/ccache", arguments)

    def test_networks_of_its_own_only_when_asked(self) -> None:
        self.assertNotIn("NET_ADMIN", self.arguments())
        arguments = self.arguments("--networks")
        self.assertIn("NET_ADMIN", arguments)
        self.assertIn("SYS_ADMIN", arguments)
        self.assertEqual(arguments[-1], "true")


# Waits in StopSignals of the real service of the display tests and prints the signal it got.
# The signal comes from another thread to that very thread (pthread_kill), as the kernel may
# hand a SIGTERM for the process to any thread: the main thread has to wake up all the same.
STOP_SCRIPT = """
import signal, sys, threading
from display.tests.real_service import StopSignals
stop = StopSignals()
if sys.argv[1] == "before":
    signal.raise_signal(signal.SIGINT)
else:
    def from_this_thread():
        signal.pthread_kill(threading.get_ident(), signal.SIGTERM)
    threading.Timer(0.3, from_this_thread).start()
print(stop.wait())
"""


class RealServiceStop(unittest.TestCase):
    """The real service of the display tests ends on SIGTERM, whichever thread gets it."""

    def waited(self, when: str) -> str:
        done = subprocess.run(
            [sys.executable, "-B", "-c", STOP_SCRIPT, when],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        return done.stdout.strip()

    def test_signal_to_another_thread_wakes_the_main_thread(self) -> None:
        self.assertEqual(self.waited("elsewhere"), str(int(signal.SIGTERM)))

    def test_signal_before_the_wait_is_not_lost(self) -> None:
        self.assertEqual(self.waited("before"), str(int(signal.SIGINT)))

"""The test files of the display run side by side (display/tools/parallel_tests.py)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from display.tools import parallel_tests
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir


class JobsTest(unittest.TestCase):
    """Every test file is a job, of the kind check.sh ran it as before."""

    def setUp(self) -> None:
        self.jobs = {job.name: job for job in parallel_tests.all_jobs(Path("/build"))}

    def test_every_test_file_is_a_job(self) -> None:
        found = {
            str(path.relative_to(REPO))
            for pattern in ("display/tests/*/tst_*.qml", "plugins/*/tests/tst_*.qml")
            for path in REPO.glob(pattern)
        }
        files = {name.split(" [")[0] for name in self.jobs}
        self.assertEqual(files - {parallel_tests.STOP_CHECK, parallel_tests.CRASH_CHECK}, found)

    def test_kinds(self) -> None:
        logic = self.jobs["display/tests/logic/tst_idle.qml"]
        self.assertEqual((logic.service, logic.screen), ("mock", "offscreen"))
        self.assertEqual(logic.command[-1], str(REPO / "display/tests/logic/tst_idle.qml"))
        gpu = self.jobs["display/tests/gpu/tst_shaders.qml"]
        self.assertEqual((gpu.service, gpu.screen), ("mock", "cage"))
        real = self.jobs["display/tests/real/tst_real_service.qml"]
        self.assertEqual((real.service, real.screen), ("real", "offscreen"))
        stop = self.jobs[parallel_tests.STOP_CHECK]
        self.assertEqual(stop.command[-2:], ["display.tests.stop_signals", "/build/aludra-display"])
        crash = self.jobs[parallel_tests.CRASH_CHECK]
        self.assertEqual(
            crash.command[-2:], ["display.tests.crash_restart", "/build/aludra-display"]
        )

    def test_longest_of_last_time_first_new_ones_before(self) -> None:
        times = temp_dir(self) / "times.json"
        jobs = [parallel_tests.Job(name, "mock", "offscreen", []) for name in ("a", "b", "c")]
        jobs[0].seconds, jobs[1].seconds = 3.0, 9.0
        parallel_tests.remember_times(jobs[:2], times)
        order = [job.name for job in parallel_tests.longest_first(jobs, times)]
        self.assertEqual(order, ["c", "b", "a"])

    def test_without_times_the_order_stays(self) -> None:
        jobs = [parallel_tests.Job(name, "mock", "offscreen", []) for name in ("a", "b")]
        order = parallel_tests.longest_first(jobs, temp_dir(self) / "none.json")
        self.assertEqual([job.name for job in order], ["a", "b"])


class LayoutCutTest(unittest.TestCase):
    """The layout files are cut into jobs that together run every row, each once."""

    def test_every_row_runs_once(self) -> None:
        jobs = parallel_tests.all_jobs(Path("/build"))
        for name in parallel_tests.LAYOUT_FILES:
            cut = [job for job in jobs if job.name.startswith(name + " [")]
            self.assertGreater(len(cut), 1, name)
            rows = [row for job in cut for row in job.command[4:]]
            self.assertEqual(sorted(rows), sorted(parallel_tests.layout_rows()))
            self.assertTrue(all(job.command[3] == str(REPO / name) for job in cut))
        self.assertFalse([job for job in jobs if job.name in parallel_tests.LAYOUT_FILES])

    def test_the_rows_are_all_the_case_has(self) -> None:
        # A new test function of LayoutCase.qml or a new layout file would not be cut: add it.
        case = (REPO / "display/tests/LayoutCase.qml").read_text(encoding="utf-8")
        functions = set(re.findall(r"^    function (test_\w+)\(", case, re.MULTILINE))
        self.assertEqual(
            functions,
            {"test_views", "test_views_data", "test_files_of_the_plugins_are_usable"}
            | {"test_plugin_views", "test_plugin_views_data"},
        )
        found = {str(p.relative_to(REPO)) for p in REPO.glob("display/tests/logic/tst_layout*")}
        self.assertEqual(found, set(parallel_tests.LAYOUT_FILES))

    def test_every_reference_view_is_found(self) -> None:
        # Each entry of VIEWS starts a line with `    view("<name>"`: any other line at that
        # depth would be an entry the cut does not see.
        text = parallel_tests.VIEWS_FILE.read_text(encoding="utf-8")
        block = text[text.index("const OWN_VIEWS = [") :].split("\n];")[0].splitlines()[1:]
        entries = [line for line in block if re.match(r"^    \S", line)]
        # A view spread over several lines goes on with "    }" or "    })".
        others = [line for line in entries if not line.startswith(("    view(", "    //", "    }"))]
        self.assertEqual(others, [])
        names = parallel_tests.reference_views()
        views = [line for line in entries if line.startswith("    view(")]
        again = [name for name in names if name.endswith(("-en", "-es", "-it", "-fr", "-ar"))]
        self.assertEqual(len(names) - len(again), len(views))
        self.assertGreater(len(again), 0)
        self.assertEqual(len(set(names)), len(names))

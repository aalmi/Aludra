"""The test runner of `./check` (tests/lib/runner.py): a skipped test is never silently green."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from tests.lib import runner

MODULE = textwrap.dedent(
    """
    import unittest

    class Probe(unittest.TestCase):
        def test_runs(self):
            self.assertTrue(True)

        @unittest.skip("needs a tool this machine lacks")
        def test_cannot_run_here(self):
            self.fail("never runs")
    """
)


class SkippedTestsTest(unittest.TestCase):
    """Skips are listed with their reason and fail a strict run."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "probe_skips.py").write_text(MODULE)

    def run_probe(self, module: str = "probe_skips") -> runner.Job:
        command = [sys.executable, "-B", "-m", "tests.lib.unit_job", module]
        job = runner.Job("unit", module, command, environment={"PYTHONPATH": str(self.folder)})
        return runner.run_job(job, {**os.environ, "PYTHONPATH": str(self.folder)})

    def test_skip_is_reported_with_its_reason(self) -> None:
        job = self.run_probe()
        self.assertTrue(job.ok, job.output)
        self.assertEqual(job.passed, 1)
        self.assertEqual(len(job.skipped), 1)
        self.assertIn("test_cannot_run_here: needs a tool this machine lacks", job.skipped[0])

    def test_strict_run_fails_on_a_skip(self) -> None:
        job = self.run_probe()
        self.assertEqual(runner.verdict([job], strict=False), 0)
        self.assertEqual(runner.verdict([job], strict=True), 1)
        job.skipped = []
        self.assertEqual(runner.verdict([job], strict=True), 0)

    def test_failed_job_fails_either_way(self) -> None:
        (self.folder / "probe_fails.py").write_text(MODULE.replace("assertTrue(True)", "fail()"))
        job = self.run_probe("probe_fails")
        self.assertFalse(job.ok)
        self.assertEqual(runner.verdict([job], strict=False), 1)


class SelectionTest(unittest.TestCase):
    """--only keeps the jobs whose name contains a text, --except leaves them out."""

    def test_only_and_except(self) -> None:
        jobs = [runner.Job("unit", name, []) for name in ("service/a", "service/b", "plugins/a")]
        for only, leave_out, expected in (
            ("", "", ["service/a", "service/b", "plugins/a"]),
            ("service", "", ["service/a", "service/b"]),
            ("", "/a", ["service/b"]),
            ("service", "b", ["service/a"]),
        ):
            chosen = runner.selected(jobs, only, leave_out)
            self.assertEqual([job.name for job in chosen], expected, (only, leave_out))


class OrderTest(unittest.TestCase):
    """The jobs that took longest last time start first, new ones before them."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "times.json"

    def test_longest_first_and_remembered(self) -> None:
        jobs = [runner.Job("unit", name, []) for name in ("short", "long", "new")]
        jobs[0].seconds, jobs[1].seconds = 2.0, 30.0
        runner.remember_times(jobs[:2], self.path)
        self.assertEqual(runner.read_times(self.path), {"unit/short": 2.0, "unit/long": 30.0})
        ordered = runner.longest_first(jobs, runner.read_times(self.path))
        self.assertEqual([job.name for job in ordered], ["new", "long", "short"])

    def test_unreadable_times_keep_the_order(self) -> None:
        self.path.write_text("not json")
        self.assertEqual(runner.read_times(self.path), {})
        jobs = [runner.Job("unit", name, []) for name in ("a", "b")]
        self.assertEqual([job.name for job in runner.longest_first(jobs, {})], ["a", "b"])


def ids(suite: unittest.TestSuite | unittest.TestCase) -> list[str]:
    """Return the ids of every test in a suite, however deep."""
    if isinstance(suite, unittest.TestCase):
        return [suite.id()]
    return [found for part in suite for found in ids(part)]


class SplitTest(unittest.TestCase):
    """A module that takes minutes runs as one job per test method, all of its tests."""

    def test_tests_inherited_from_a_shared_module_are_jobs_too(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        shared = "import unittest\n\nclass Base(unittest.TestCase):\n"
        shared += "    def test_a(self):\n        pass\n"
        (folder / "probe_shared.py").write_text(shared)
        (folder / "probe_inherits.py").write_text(
            "import probe_shared\n\nclass Mine(probe_shared.Base):\n    pass\n"
        )
        (folder / "probe_empty.py").write_text("X = 1\n")
        sys.path.insert(0, str(folder))
        self.addCleanup(sys.path.remove, str(folder))
        self.assertEqual(runner.test_methods("probe_inherits"), ["Mine.test_a"])
        self.assertEqual(runner.test_methods("probe_empty"), [""], "the whole module, not nothing")
        self.assertEqual(runner.test_methods("probe_missing"), [""], "its job shows the error")

    def test_the_jobs_of_a_split_module_are_all_its_tests(self) -> None:
        jobs = [job for job in runner.system_jobs() if job.name.startswith("test_migration_cut_")]
        modules = {job.command[-1].split(".")[2] for job in jobs}
        self.assertEqual(len(modules), 3)
        for module in modules:
            loaded = unittest.defaultTestLoader.loadTestsFromName(f"tests.system.{module}")
            wanted = set(ids(loaded))
            mine = {job.command[-1] for job in jobs if job.command[-1].split(".")[2] == module}
            self.assertEqual(mine, wanted, module)

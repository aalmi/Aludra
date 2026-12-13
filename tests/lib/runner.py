"""Runs the test jobs in parallel and sums up their check points.

Usage: python -m tests.lib.runner [unit] [system] [build] [remote] [--jobs N] [--only TEXT]
                                 [--except TEXT] [--verbose] [--strict]

A job is one unittest module (the tests folder of a part and plugins/<id>/tests: group "unit",
tests/system, tests/build) or one file and variant of remote/tests. Every job is a process
of its own with its own service, mock sources, browser and temporary data, so jobs do not
depend on each other and can run side by side.

A skipped test proves nothing. Every skip is listed with its reason. With --strict (as on
GitHub) a skip fails the run.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from tests.lib import fixtures
from tests.lib.chrome import find_chrome
from tests.lib.paths import REPO

JOB_TIMEOUT_S = 900
EXIT_MISSING_TOOL = 2
CHECKS = re.compile(r"^CHECKS passed=(\d+) failed=(\d+)(?: skipped=(\d+))?$", re.MULTILINE)
SKIPPED = re.compile(r"^SKIPPED (.+)$", re.MULTILINE)
VARIANTS = re.compile(r"^// variants: (.+)$", re.MULTILINE)
# Modules that take minutes run as one job per test method, so that they share the workers.
SPLIT = ("tests/system/test_migration_cut_*.py",)
TIMES_NAME = "aludra-check-times.json"
"""How long each job took last time, shared by the working copies of this machine."""


@dataclass
class Job:
    """One test process and, once it has run, its result."""

    group: str
    name: str
    command: list[str]
    output: str = ""
    passed: int = 0
    failed: int = 0
    skipped: list[str] = field(default_factory=list)
    seconds: float = 0.0
    ok: bool = False
    environment: dict[str, str] = field(default_factory=dict)
    process: subprocess.Popen[str] | None = field(default=None, repr=False)


def remote_jobs() -> list[Job]:
    """Return one job per file in remote/tests and variant named in its header."""
    jobs = []
    for path in sorted((REPO / "remote/tests").glob("*.test.mjs")):
        declared = VARIANTS.search(path.read_text(encoding="utf-8"))
        for variant in declared.group(1).split() if declared else [""]:
            name = path.name[: -len(".test.mjs")] + (f" ({variant})" if variant else "")
            command = [sys.executable, "-B", "-m", "remote.tests.job", path.name, variant]
            jobs.append(Job("remote", name, command))
    return jobs


def test_methods(module: str) -> list[str]:
    """Return the tests unittest finds in a module, as `Class.method`.

    Found as unittest finds them, so tests a class inherits from a shared module count too.
    A module that cannot be loaded, or that has no test at all, gives [""]: one job for the
    whole module, which then fails or reports nothing, instead of no job that is not seen.
    """
    loader = unittest.TestLoader()
    try:
        suite = loader.loadTestsFromName(module)
    except Exception:  # noqa: BLE001 - the job of the whole module shows the error
        return [""]
    if loader.errors:
        return [""]
    found = [f"{type(test).__name__}.{test._testMethodName}" for test in _cases(suite)]
    return found or [""]


def _cases(suite: unittest.TestSuite | unittest.TestCase) -> list[unittest.TestCase]:
    """Return every test case in a suite, however deep."""
    if isinstance(suite, unittest.TestCase):
        return [suite]
    return [case for part in suite for case in _cases(part)]


def module_jobs(group: str, *patterns: str) -> list[Job]:
    """Return one job per unittest module that matches one of the patterns (from the root).

    A module of SPLIT gives one job per test method instead.
    """
    split = {found for pattern in SPLIT for found in REPO.glob(pattern)}
    jobs = []
    for path in [found for pattern in patterns for found in sorted(REPO.glob(pattern))]:
        relative = path.relative_to(REPO).with_suffix("")
        module = ".".join(relative.parts)
        name = "/".join(part for part in relative.parts if part not in ("tests", group))
        for method in test_methods(module) if path in split else [""]:
            target = f"{module}.{method}" if method else module
            command = [sys.executable, "-B", "-m", "tests.lib.unit_job", target]
            jobs.append(Job(group, f"{name}:{method}" if method else name, command))
    return jobs


def unit_jobs() -> list[Job]:
    """Return one job per test module of the service, the bundled plugins and the notes."""
    return module_jobs("unit", "*/tests/test_*.py", "plugins/*/tests/test_*.py")


def system_jobs() -> list[Job]:
    """Return one job per test module of the scripts and units of the device."""
    return module_jobs("system", "tests/system/test_*.py")


def build_jobs() -> list[Job]:
    """Return one job per test module of the image build and the stick script."""
    return module_jobs("build", "tests/build/test_*.py")


def selected(jobs: list[Job], only: str, leave_out: str) -> list[Job]:
    """Return the jobs whose name contains `only` and, if it is set, not `leave_out`."""
    return [job for job in jobs if only in job.name and not (leave_out and leave_out in job.name)]


def kill_group(job: Job) -> None:
    """Kill whatever is left of a job's process group (the job leads its own session)."""
    if job.process is not None:
        with contextlib.suppress(ProcessLookupError, PermissionError):  # nothing left to kill
            os.killpg(job.process.pid, signal.SIGKILL)


def run_job(job: Job, environment: dict[str, str]) -> Job:
    """Run one job to its end, or kill it after JOB_TIMEOUT_S."""
    started = time.monotonic()
    job.process = subprocess.Popen(
        job.command,
        cwd=REPO,
        env={**environment, **job.environment},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    try:
        job.output = job.process.communicate(timeout=JOB_TIMEOUT_S)[0]
    except subprocess.TimeoutExpired:
        kill_group(job)
        job.output = job.process.communicate()[0] + f"\nKilled after {JOB_TIMEOUT_S} s.\n"
    finally:
        kill_group(job)
    counts = CHECKS.findall(job.output)
    job.passed, job.failed = (int(counts[-1][0]), int(counts[-1][1])) if counts else (0, 0)
    job.skipped = SKIPPED.findall(job.output)
    job.ok = job.process.returncode == 0 and bool(counts) and job.failed == 0
    job.seconds = time.monotonic() - started
    return job


def report(job: Job, verbose: bool) -> None:
    """Print the result line of a job, its skipped tests and, if it failed, its output."""
    status = "ok  " if job.ok else "FAIL"
    skipped = f", {len(job.skipped)} SKIPPED" if job.skipped else ""
    line = f"{status} {job.group}/{job.name}: {job.passed} checks{skipped}, {job.seconds:.0f} s"
    print(line, flush=True)
    for skip in job.skipped:
        print(f"    skipped: {skip}", flush=True)
    if verbose or not job.ok:
        print("    " + job.output.rstrip().replace("\n", "\n    "), flush=True)


def times_path() -> Path:
    """Return the file with the times of the last runs. `ALUDRA_CHECK_TIMES` names another."""
    return Path(os.environ.get("ALUDRA_CHECK_TIMES", Path(tempfile.gettempdir()) / TIMES_NAME))


def read_times(path: Path) -> dict[str, float]:
    """Return the times of the last runs by job, {} if there are none (or they are unreadable)."""
    try:
        times = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return times if isinstance(times, dict) else {}


def longest_first(jobs: list[Job], times: dict[str, float]) -> list[Job]:
    """Order the jobs: the longest of last time first, new ones before them.

    So no long job is left over at the end while the other workers wait.
    """
    return sorted(jobs, key=lambda job: -float(times.get(f"{job.group}/{job.name}", 1e9)))


def remember_times(jobs: list[Job], path: Path) -> None:
    """Keep the time of each job that ran for the order of the next run."""
    times = read_times(path)
    times.update({f"{job.group}/{job.name}": round(job.seconds, 1) for job in jobs if job.seconds})
    with contextlib.suppress(OSError):  # only the order of the next run would suffer
        path.write_text(json.dumps(times, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def run_all(jobs: list[Job], workers: int, verbose: bool) -> bool:
    """Run the jobs with shared fixtures in a temporary directory that is removed afterwards."""
    root = tempfile.mkdtemp(prefix="aludra-check-")
    environment = {**os.environ, "ALUDRA_TEST_TMP": root}
    environment["ALUDRA_TEST_FIXTURE_CACHE"] = str(Path(root) / "photos")
    os.environ.update(environment)
    try:
        fixtures.photo_cache()
        ordered = longest_first(jobs, read_times(times_path()))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for done in as_completed([pool.submit(run_job, job, environment) for job in ordered]):
                report(done.result(), verbose)
        remember_times(jobs, times_path())
    finally:
        for job in jobs:
            kill_group(job)
        shutil.rmtree(root, ignore_errors=True)
    return all(job.ok for job in jobs)


def summary(jobs: list[Job]) -> None:
    """Print the totals per group."""
    for group in sorted({job.group for job in jobs}):
        members = [job for job in jobs if job.group == group]
        passed = sum(job.passed for job in members)
        skipped = sum(len(job.skipped) for job in members)
        failed_jobs = [job.name for job in members if not job.ok]
        line = f"{group}: {passed} check points passed in {len(members)} jobs"
        line += f", {skipped} tests SKIPPED (not tested here)" if skipped else ""
        print(line + (f", FAILED: {', '.join(failed_jobs)}" if failed_jobs else ""))


def verdict(jobs: list[Job], strict: bool) -> int:
    """Return the exit status of a run: 0 if every job passed (and, if strict, none skipped)."""
    if not all(job.ok for job in jobs):
        return 1
    if strict and any(job.skipped for job in jobs):
        print("FAILED: tests were skipped, and --strict allows none")
        return 1
    return 0


def default_jobs() -> int:
    """Return how many jobs run side by side: two thirds of the processors, at most 6.

    Measured on a Mac with 11 cores: 6 jobs take 4 minutes instead of 5.5 with 4, nothing
    wavers. On GitHub (4 processors) it stays 2.
    """
    return min(6, max(1, (os.cpu_count() or 2) * 2 // 3))


def main() -> int:
    """Parse the command line, run the selected jobs and return the exit status."""
    parser = argparse.ArgumentParser(prog="python -m tests.lib.runner", description=__doc__)
    groups = ["unit", "system", "build", "remote"]
    parser.add_argument("groups", nargs="*", choices=[*groups, []], help="default: all")
    parser.add_argument("--jobs", type=int, default=default_jobs())
    parser.add_argument("--only", default="", help="run only jobs whose name contains TEXT")
    parser.add_argument(
        "--except", dest="leave_out", default="", help="leave out jobs whose name contains TEXT"
    )
    parser.add_argument("--verbose", action="store_true", help="show the output of every job")
    parser.add_argument("--strict", action="store_true", help="a skipped test fails the run")
    options = parser.parse_args()
    groups = options.groups or groups
    jobs = unit_jobs() if "unit" in groups else []
    jobs += system_jobs() if "system" in groups else []
    jobs += build_jobs() if "build" in groups else []
    jobs += remote_jobs() if "remote" in groups else []
    jobs = selected(jobs, options.only, options.leave_out)
    if not jobs:
        print("No test job matches.")
        return 1
    try:
        fixtures.image_converter()
        if any(job.group == "remote" for job in jobs):
            find_chrome()
        run_all(jobs, options.jobs, options.verbose)
    except fixtures.MissingToolError as error:
        print(f"error: {error}")
        return EXIT_MISSING_TOOL
    except KeyboardInterrupt:
        print("Interrupted.")
        return 130
    summary(jobs)
    return verdict(jobs, strict=options.strict)


if __name__ == "__main__":
    sys.exit(main())

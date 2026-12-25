"""Runs the test files of the display side by side. Called by display/tools/check.sh.

Every test file is a job: a process of the test program (or a check of the program)
with a service of its own (isolated.sh) in a network namespace of its own, so each job has its
service on the port the tests know (18042) and no job meets the state of another. Where no
namespace can be made (Linux without the right to, see container.sh --networks), the jobs run one
after the other.

The jobs that took longest last time start first (display/build/<machine>/test-times.json), so
that no long job is left over at the end. Prints a line per job as it ends, with the output of
the test program if it printed something, and fails if one job failed.

Usage: python3 -B display/tools/parallel_tests.py <build directory> [--only TEXT] [--jobs N]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))  # run as a script: the modules of the project are found
from display.tests import mock_photos, mock_views  # noqa: E402  (needs the path above)

ISOLATED = REPO / "display/tools/isolated.sh"
STOP_CHECK = "display/tests/stop_signals.py"
CRASH_CHECK = "display/tests/crash_restart.py"
JOB_TIMEOUT_S = 900
TIMES = "test-times.json"
# The layout check goes through every view (display/tools/shots/Views.js) and every view of every
# plugin (mock_views.py) in one file per shape. It is cut into jobs of about this many views.
LAYOUT_FILES = (
    "display/tests/logic/tst_layout_landscape.qml",
    "display/tests/logic/tst_layout_portrait.qml",
)
VIEWS_FILE = REPO / "display/tools/shots/Views.js"
ROWS_PER_JOB = 12
VIEW = re.compile(r'^    view\("([a-z0-9-]+)"', re.MULTILINE)
LIST_OF = re.compile(r"\[[^\]]*\]")


@dataclass
class Job:
    """One test file (or a check of the program), how it runs and, once it ran, its result."""

    name: str
    service: str
    screen: str
    command: list[str]
    output: str = ""
    seconds: float = 0.0
    ok: bool = False


def test_files(directory: Path) -> list[str]:
    """Return the test files of a directory as paths in the project, sorted."""
    return sorted(str(path.relative_to(REPO)) for path in directory.glob("tst_*.qml"))


def test_program(tests: str, name: str) -> list[str]:
    """Return the command that runs one test file."""
    return [tests, "-silent", "-input", str(REPO / name)]


def listed(text: str, name: str) -> str:
    """Return the list `const <name> = [...]` of a script as written there."""
    found = LIST_OF.search(text, text.index(f"const {name}"))
    if found is None:
        raise ValueError(f"no list {name}")
    return found.group()


def reference_views() -> list[str]:
    """Return the names of the views in the list VIEWS of Views.js, one `view(` per line.

    Those of OWN_VIEWS, then those named in LANGUAGE_VIEWS once per language of OTHER_LANGUAGES
    (`<name>-<language>`).
    """
    text = VIEWS_FILE.read_text(encoding="utf-8")
    own = text[text.index("const OWN_VIEWS = [") :]
    names = VIEW.findall(own[: own.index("\n];")])
    languages = json.loads(listed(text, "OTHER_LANGUAGES"))
    again = json.loads(listed(text, "LANGUAGE_VIEWS"))
    return names + [
        f"{name}-{language}" for language in languages for name in names if name in again
    ]


def layout_rows() -> list[str]:
    """Return every test row of a layout file: function, or function and tag."""
    plugin_tags = [view["tag"] for view in mock_views.all_views()["views"]]
    return [
        "Layout::test_files_of_the_plugins_are_usable",
        *[f"Layout::test_views:{name}" for name in reference_views()],
        *[f"Layout::test_plugin_views:{tag}" for tag in plugin_tags],
    ]


def layout_jobs(tests: str, name: str, rows: list[str]) -> list[Job]:
    """Cut one layout file into jobs of about ROWS_PER_JOB rows each."""
    count = math.ceil(len(rows) / ROWS_PER_JOB)
    return [
        Job(
            f"{name} [{i + 1}/{count}]",
            "mock",
            "offscreen",
            test_program(tests, name) + rows[i::count],
        )
        for i in range(count)
    ]


def all_jobs(build: Path) -> list[Job]:
    """Return every job: the test files and kinds display/tools/check.sh ran one by one before."""
    tests = str(build / "aludra-display-tests")
    offscreen = [REPO / "display/tests/logic", *sorted((REPO / "plugins").glob("*/tests"))]
    names = [name for directory in offscreen for name in test_files(directory)]
    rows = layout_rows()
    jobs = [
        job
        for name in names
        for job in (
            layout_jobs(tests, name, rows)
            if name in LAYOUT_FILES
            else [Job(name, "mock", "offscreen", test_program(tests, name))]
        )
    ]
    for check in (STOP_CHECK, CRASH_CHECK):
        module = check.removesuffix(".py").replace("/", ".")
        command = [sys.executable, "-B", "-m", module, str(build / "aludra-display")]
        jobs.append(Job(check, "mock", "offscreen", command))
    gpu = test_files(REPO / "display/tests/gpu")
    jobs += [Job(name, "mock", "cage", test_program(tests, name)) for name in gpu]
    real = test_files(REPO / "display/tests/real")
    jobs += [Job(name, "real", "offscreen", test_program(tests, name)) for name in real]
    return jobs


def own_networks() -> bool:
    """Whether a network namespace of its own can be made here."""
    try:
        done = subprocess.run(["unshare", "--net", "true"], capture_output=True, check=False)
    except FileNotFoundError:
        return False
    return done.returncode == 0


def run_job(job: Job, isolated: bool) -> Job:
    """Run one job to its end, or end it after JOB_TIMEOUT_S."""
    command = ["sh", str(ISOLATED), job.service, job.screen, *job.command]
    environment = dict(os.environ)
    if isolated:
        command = ["unshare", "--net", *command]
        environment["ALUDRA_OWN_NETWORK"] = "1"
    started = time.monotonic()
    process = subprocess.Popen(
        command,
        cwd=REPO,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    try:
        job.output = process.communicate(timeout=JOB_TIMEOUT_S)[0]
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        job.output = process.communicate()[0] + f"\nKilled after {JOB_TIMEOUT_S} s.\n"
    job.ok = process.returncode == 0
    job.seconds = time.monotonic() - started
    return job


def report(job: Job) -> None:
    """Print the result line of a job and what the test program printed."""
    print(f"{'ok  ' if job.ok else 'FAIL'} {job.name} ({job.seconds:.0f} s)", flush=True)
    if job.output.strip():
        print("    " + job.output.rstrip().replace("\n", "\n    "), flush=True)


def longest_first(jobs: list[Job], times_file: Path) -> list[Job]:
    """Sort the jobs by the time they took last time. Unknown ones (new files) first."""
    try:
        times = json.loads(times_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        times = {}
    return sorted(jobs, key=lambda job: -float(times.get(job.name, 1e9)))


def remember_times(jobs: list[Job], times_file: Path) -> None:
    """Keep the time of each job for the order of the next run."""
    try:
        times = json.loads(times_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        times = {}
    times.update({job.name: round(job.seconds, 1) for job in jobs})
    times_file.write_text(json.dumps(times, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def run_all(jobs: list[Job], workers: int, times_file: Path) -> bool:
    """Run the jobs, `workers` at a time where namespaces of their own can be made."""
    isolated = own_networks()
    if not isolated and workers > 1:
        print("note: no network namespace of its own here, the test files run one by one")
        workers = 1
    print(f"{len(jobs)} test files, {workers} at a time", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        running = [pool.submit(run_job, job, isolated) for job in longest_first(jobs, times_file)]
        for done in as_completed(running):
            report(done.result())
    remember_times(jobs, times_file)
    return all(job.ok for job in jobs)


def main() -> int:
    """Parse the command line, run the selected jobs and return the exit status."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("build", type=Path, help="build directory of the programs")
    parser.add_argument("--only", default="", help="run only files whose path contains TEXT")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    options = parser.parse_args()
    jobs = [job for job in all_jobs(options.build) if options.only in job.name]
    if not jobs:
        print(f"error: no test file matches '{options.only}'", file=sys.stderr)
        return 1
    # Every job has a mock of its own. None of them shall spend its first seconds drawing photos.
    mock_photos.draw_all(max(1, options.jobs))
    passed = run_all(jobs, max(1, options.jobs), options.build / TIMES)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

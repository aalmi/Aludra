"""Checks the page for phone and computer in Safari, on the Mac and on a simulated iPhone.

macOS only. Not part of ./check (GitHub runs Linux).

Usage (from the project directory): python3 -m remote.tools.safari_check [--out DIR]
    [--no-mac] [--no-simulator] [--device NAME]

1. Safari on the Mac: every test file of remote/tests whose header says `// browsers: ... safari`
   runs through safaridriver against the service in test mode with mock sources, as in
   ./check remote, in each of its variants (lib/webdriver_page.mjs drives Safari with the
   interface of the Chrome driver). Needs `safaridriver --enable` once.
2. iOS Simulator: remote/tools/simulator_shots.py boots an iPhone. The same files run in Mobile
   Safari there, then simulator_shots.mjs checks the main pages and leaves a picture of each in
   DIR (default: a new temporary directory).

Nothing is fetched from the internet. Safari only opens addresses of this machine.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from remote.tests import job
from remote.tools import simulator_shots
from tests.lib.fixtures import MissingToolError
from tests.lib.paths import REPO
from tests.lib.runner import EXIT_MISSING_TOOL
from tests.lib.safari import SAFARI_REMOTE_NAME, SafariDriver

BROWSERS = re.compile(r"^// browsers: (.+)$", re.MULTILINE)
VARIANTS = re.compile(r"^// variants: (.+)$", re.MULTILINE)
# Safari runs the files for the phone also at the size of a computer: both layouts.
SAFARI_VARIANTS = ("phone", "desktop")
# One file takes well under a minute. A Safari dialog nobody answers would stop it for good.
FILE_TIMEOUT_S = 600
NO_FILES = "no test file declares `// browsers: ... safari`"
ENABLE_HINT = (
    "Safari does not allow automation yet: run `safaridriver --enable` once (asks for a password)."
)


def safari_files() -> list[Path]:
    """Return the test files that declare that they run in Safari."""
    files = []
    for path in sorted(job.TESTS.glob("*.test.mjs")):
        declared = BROWSERS.search(path.read_text(encoding="utf-8"))
        if declared and "safari" in declared.group(1).split():
            files.append(path)
    return files


def variants(path: Path) -> list[str]:
    """Return the variants a file runs in under Safari: its own and those of SAFARI_VARIANTS."""
    declared = VARIANTS.search(path.read_text(encoding="utf-8"))
    own = declared.group(1).split() if declared else []
    return list(dict.fromkeys([*own, *SAFARI_VARIANTS]))


def run_file(path: Path, variant: str, where: dict[str, str] | None = None) -> bool:
    """Run one test file in one variant in Safari, with a service of its own. True if it passed.

    `where`: more ALUDRA_TEST_* variables (the capabilities of the iPhone of the simulator).
    safaridriver is started for each file: stopping it ends a session a failed file left open
    (Safari allows one at a time).
    """
    on = "iPhone of the simulator" if where else "Safari"
    print(f"== {path.name} ({variant}, {on})", flush=True)
    with job.service_for(path) as stack, SafariDriver() as driver:
        browser = {
            "ALUDRA_TEST_WEBDRIVER": driver.address,
            "ALUDRA_TEST_REMOTE_NAME": SAFARI_REMOTE_NAME,
            **(where or {}),
        }
        environment = job.test_environment(stack, variant, browser)
        try:
            result = subprocess.run(
                [job.node_program(), str(path)],
                cwd=REPO,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
                timeout=FILE_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired as expired:
            print(_text(expired.stdout) + _text(expired.stderr), end="")
            print(f"FAIL {path.name} did not end within {FILE_TIMEOUT_S} s (a dialog in Safari?)")
            return False
        failed = job.service_failures(stack)
    print(result.stdout + result.stderr, end="", flush=True)
    if "Allow Remote Automation" in result.stderr:
        print(ENABLE_HINT)
    return result.returncode == 0 and not failed


def _text(output: str | bytes | None) -> str:
    """Return what a program printed before it was stopped, as text."""
    if isinstance(output, bytes):
        return output.decode(errors="replace")
    return output or ""


def check_mac() -> list[str]:
    """Run the Safari files on the Mac. Return the names of those that failed."""
    if not safari_files():
        return [NO_FILES]
    return [
        f"{path.name} ({variant})"
        for path in safari_files()
        for variant in variants(path)
        if not run_file(path, variant)
    ]


def check_simulator(out: Path, device: str) -> list[str]:
    """Run the Safari files and take the pictures on an iPhone. Return what failed."""
    out.mkdir(parents=True, exist_ok=True)
    failed = [] if safari_files() else [NO_FILES]
    with simulator_shots.Simulator(device) as iphone:
        print(f"iPhone of the simulator: {iphone.name}", flush=True)
        where = {"ALUDRA_TEST_WEBDRIVER_CAPABILITIES": json.dumps(iphone.capabilities)}
        failed += [
            f"{path.name} (iPhone)" for path in safari_files() if not run_file(path, "phone", where)
        ]
        where |= {"ALUDRA_TEST_SIMULATOR": iphone.udid, "ALUDRA_SHOTS_OUT": str(out)}
        if not run_file(simulator_shots.SCRIPT, "phone", where):
            failed.append("pictures on the iPhone")
    print(f"pictures of the iPhone: {out}")
    return failed


def parse_arguments() -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, help="directory for the pictures of the simulator")
    parser.add_argument("--no-mac", action="store_true", help="leave out Safari on the Mac")
    parser.add_argument("--no-simulator", action="store_true", help="leave out the iOS Simulator")
    parser.add_argument("--device", default=simulator_shots.DEVICE, help="iPhone of the simulator")
    options = parser.parse_args()
    if options.no_mac and options.no_simulator:
        parser.error("--no-mac and --no-simulator together leave nothing to check")
    return options


def main() -> int:
    """Run the checks asked for and return 0 if every one passed."""
    options = parse_arguments()
    failed = []
    try:
        if not options.no_mac:
            failed += check_mac()
        if not options.no_simulator:
            out = options.out or Path(tempfile.mkdtemp(prefix="aludra-safari-"))
            failed += check_simulator(out, options.device)
    except MissingToolError as error:
        print(f"error: {error}")
        return EXIT_MISSING_TOOL
    print("\nFAILED: " + ", ".join(failed) if failed else "\nSafari: all checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

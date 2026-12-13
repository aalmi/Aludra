"""Runs one unittest module as a job of the runner and reports its check points.

Usage: python -m tests.lib.unit_job tests.service.test_smoke
"""

from __future__ import annotations

import atexit
import os
import sys
import unittest

from tests.lib import network_guard
from tests.lib.checks import Tally
from tests.lib.paths import REPO

# Data parts import their kit by its own name, as the starter of the service offers it. The
# starter's own parts (`frame_runner`) are found the same way.
KIT = REPO / "service/frame_service/kit"
RUNNER_PARTS = REPO / "service/frame_service/runner"


def main() -> None:
    """Run the module named on the command line and exit with 0 only if all passed."""
    sys.path.extend((str(KIT), str(RUNNER_PARTS)))
    # No test reaches the internet, also not through the broker for a data part. Contract tests
    # ask a real source on purpose, and only when ALUDRA_CONTRACT says so.
    if not os.environ.get("ALUDRA_CONTRACT"):
        network_guard.install()
    suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[1])
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    # Tests of the new parts use plain assertions: there every passed test is one check point.
    passed = Tally.passed or result.testsRun - failed - skipped
    # A skipped test proves nothing: the runner reports each one and, with --strict, fails.
    for test, reason in result.skipped:
        print(f"SKIPPED {test.id()}: {reason}", flush=True)
    print(f"CHECKS passed={passed} failed={failed} skipped={skipped}", flush=True)
    # The service module starts threads that never end. Leave without waiting for them,
    # but still run the registered clean-up (generated photos of a job started on its own).
    atexit._run_exitfuncs()
    os._exit(0 if result.wasSuccessful() and result.testsRun > 0 else 1)


if __name__ == "__main__":
    main()

"""Temporary directories that disappear with the test that asked for them."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from tests.lib import fixtures


def temp_dir(case: unittest.TestCase) -> Path:
    """Create a directory that is deleted when the test ends, however it ends."""
    path = Path(tempfile.mkdtemp(prefix="aludra-test-", dir=fixtures.temp_root()))
    case.addCleanup(shutil.rmtree, path, ignore_errors=True)
    return path

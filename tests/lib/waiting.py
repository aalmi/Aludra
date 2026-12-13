"""Waiting for a condition instead of sleeping for a guessed time."""

from __future__ import annotations

import time
from typing import Callable, TypeVar

Result = TypeVar("Result")


def wait_until(
    probe: Callable[[], Result], timeout: float = 20.0, interval: float = 0.05
) -> Result:
    """Call `probe` until it returns something truthy and return that.

    Returns the last (falsy) result when `timeout` seconds pass, so that the calling test
    can report what it saw instead of an anonymous timeout.
    """
    deadline = time.monotonic() + timeout
    while True:
        result = probe()
        if result or time.monotonic() >= deadline:
            return result
        time.sleep(interval)

"""Starts the service under test in this process, behind the network guard.

Usage: python -m tests.lib.service_launcher   (configuration through ALUDRA_* variables)
"""

from __future__ import annotations

import runpy

from tests.lib import network_guard

SERVICE_MODULE = "service.frame_service"

if __name__ == "__main__":
    network_guard.install()
    runpy.run_module(SERVICE_MODULE, run_name="__main__")

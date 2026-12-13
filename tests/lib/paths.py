"""Locations inside the repository that the tests need."""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ROOTFS = REPO / "rootfs"
FONTS = ROOTFS / "usr/local/share/aludra/fonts"
SCRIPTS = ROOTFS / "usr/local/bin"
SHELL_LIBRARY = ROOTFS / "usr/local/lib/aludra/common.sh"

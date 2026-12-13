"""The slices of systemd that data parts and the image converter run in, and their limits.

Each run of a data part gets a scope of its own in `aludra-plugins.slice` (`systemd-run
--scope`, `executor._command`) with at most `PROCESS_LIMIT` tasks. The slice caps memory and
tasks of all of them together. Each run of the image converter gets one in
`aludra-convert.slice` (`photos/ffmpeg.py`), which caps the memory it uses. What systemd and
the kernel make of it is checked on the device.
"""

from __future__ import annotations

import configparser
import os
import unittest
from pathlib import Path
from unittest import mock

from service.frame_service import paths
from service.frame_service.photos import ffmpeg
from service.frame_service.plugins import executor
from tests.lib.paths import ROOTFS

UNIT = ROOTFS / "etc/systemd/system" / paths.PLUGIN_SLICE
MEMORY_MAX_MB = 512


# The most memory a conversion was measured to use (a HEIC of 48 megapixels, `photos/ffmpeg.py`).
CONVERTER_MEASURED_MB = 594
CONVERTER_MEMORY_MAX_MB = 768


def slice_settings(unit: Path = UNIT) -> configparser.SectionProxy:
    """Return the [Slice] section of a unit, read as systemd reads it."""
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str  # type: ignore[assignment,method-assign]  # keys keep their case
    parser.read(unit, encoding="utf-8")
    return parser["Slice"]


class PluginSlice(unittest.TestCase):
    """The unit file and the numbers of the executor fit together."""

    def test_the_slice_caps_memory_and_tasks_of_all_data_parts(self) -> None:
        settings = slice_settings()
        self.assertEqual(settings["MemoryMax"], f"{MEMORY_MAX_MB}M")
        self.assertEqual(int(settings["TasksMax"]), executor.ACCOUNT_PROCESS_LIMIT)
        self.assertLess(executor.PROCESS_LIMIT, executor.ACCOUNT_PROCESS_LIMIT)
        self.assertLess(executor.MEMORY_LIMIT_BYTES, MEMORY_MAX_MB * 2**20)

    def test_the_service_names_it_on_the_device_only(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            device = paths.Paths.from_environment()
        self.assertEqual(device.plugin_slice, "aludra-plugins.slice")
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": "/nowhere"}, clear=True):
            self.assertIsNone(paths.Paths.from_environment().plugin_slice)


class ConverterSlice(unittest.TestCase):
    """The unit file of the converter's slice and the limits of the converter fit together."""

    def test_the_slice_caps_the_memory_a_conversion_uses(self) -> None:
        settings = slice_settings(ROOTFS / "etc/systemd/system" / paths.CONVERTER_SLICE)
        self.assertEqual(settings["MemoryMax"], f"{CONVERTER_MEMORY_MAX_MB}M")
        self.assertGreater(CONVERTER_MEMORY_MAX_MB, CONVERTER_MEASURED_MB, "the largest photo fits")
        self.assertLess(CONVERTER_MEMORY_MAX_MB * 2**20, ffmpeg.MEMORY_LIMIT_BYTES)
        self.assertGreater(int(settings["TasksMax"]), 4 * 192, "a thread per tile, and room")

    def test_the_service_names_it_on_the_device_only(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            device = paths.Paths.from_environment()
        self.assertEqual(device.converter_slice, "aludra-convert.slice")
        self.assertIn(Path("/proc"), device.hidden_from_converter)
        self.assertLess(set(device.hidden_from_plugins), set(device.hidden_from_converter))
        with mock.patch.dict(os.environ, {"ALUDRA_TEST": "/nowhere"}, clear=True):
            self.assertIsNone(paths.Paths.from_environment().converter_slice)

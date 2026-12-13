"""Values of the device that take a moment to find out: Wi-Fi, battery, address, storage.

The surfaces ask for the state every few seconds. These values are therefore determined
at most every ten seconds. Whoever changes one of them (`forget`) gets fresh ones next.
"""

from __future__ import annotations

import contextlib
import os
import socket
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import journal
from ..device import matches
from .clock import Clock
from .commands import output_of
from .screen import Screen
from .wifi import Wifi, WifiStatus

MAX_AGE_S = 10
SIOCGIFADDR = 0x8915
MEBIBYTE = 1024 * 1024
MIN_MOUNT_FIELDS = 2


@dataclass(frozen=True)
class Battery:
    """Charge of the battery."""

    percent: int
    charging: bool


@dataclass(frozen=True)
class DeviceStatus:
    """The slow values at one moment."""

    wifi: WifiStatus
    time_synchronised: bool
    battery: Battery | None
    address: str
    card_source: str  # "sd", "usb", "folder" (test mode) or "" (nothing mounted)
    free_mb: int
    brightness_adjustable: bool


def read_battery(pattern: str) -> Battery | None:
    """Return the charge of the first battery matching the pattern, or None without one."""
    for supply in matches(pattern):
        battery = _battery(supply)
        if battery:
            return battery
    return None


def _battery(supply: Path) -> Battery | None:
    try:
        percent = int((supply / "capacity").read_text())
        status = (supply / "status").read_text().strip()
    except (OSError, ValueError):
        return None  # a power supply without charge (the mains adapter)
    return Battery(percent, status in ("Charging", "Full"))


def own_addresses(wifi_interface: str | None) -> list[str] | None:
    """Return the IPv4 addresses of the network interfaces (without lo), Wi-Fi first.

    Asked from the kernel directly. None if that is not possible here (not Linux).
    """
    try:
        import fcntl  # noqa: PLC0415 - exists on Unix only, without it the caller falls back

        names = sorted(name for name in os.listdir("/sys/class/net") if name != "lo")  # noqa: PTH208 - names only
    except (ImportError, OSError):
        return None
    names.sort(key=lambda name: name != wifi_interface)
    addresses = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            for name in names:
                request = struct.pack("256s", name.encode()[:15])
                # an interface without an address (not connected) or one that just vanished
                with contextlib.suppress(OSError):
                    answer = fcntl.ioctl(probe.fileno(), SIOCGIFADDR, request)
                    addresses.append(socket.inet_ntoa(answer[20:24]))
    except OSError as error:
        journal.note("own addresses", error)
        return None
    return addresses


def card_source(card: Path, test: bool) -> str:
    """Tell what is mounted as the card: "sd", "usb", "folder" in test mode, or ""."""
    if test:
        return "folder"
    source = ""
    try:
        mounts = Path("/proc/self/mounts").read_text().splitlines()
    except OSError:
        return ""  # no mount table to read: nothing known about the card
    for line in mounts:
        fields = line.split()
        if len(fields) >= MIN_MOUNT_FIELDS and fields[1] == str(card):
            source = fields[0]  # the last entry counts (a later mount hides an earlier one)
    if not source:
        return ""
    return "usb" if "/sd" in source else "sd"


class StatusReader:
    """Determines the slow values and keeps them for a few seconds."""

    def __init__(  # noqa: PLR0913 - the reader gathers from every part of the system
        self,
        *,
        wifi: Wifi,
        clock: Clock,
        screen: Screen,
        battery_pattern: str,
        card: Path,
        test: bool,
        free_bytes: Callable[[], int],
    ) -> None:
        """Create the reader. `free_bytes()` gives the free space of the data area."""
        self._wifi = wifi
        self._clock = clock
        self._screen = screen
        self._battery_pattern = battery_pattern
        self._card = card
        self._test = test
        self._free_bytes = free_bytes
        self._lock = threading.Lock()  # guards the kept values, never held while reading
        self._reading = threading.Lock()  # one reader at a time
        self._cached: tuple[float, DeviceStatus] | None = None
        self._generation = 0  # rises with `forget`: a read begun before it is not kept

    def forget(self) -> None:
        """Drop the kept values. The next `get` determines them anew."""
        with self._lock:
            self._cached = None
            self._generation += 1

    def get(self) -> DeviceStatus:
        """Return the values, at most ten seconds old.

        Reading can block (wpa_supplicant answers late, a command hangs until its limit).
        Meanwhile everyone else gets the values kept before, a little older than ten seconds,
        instead of queueing behind it. Only without any kept values do they wait.
        """
        with self._lock:
            cached = self._cached
        if cached and time.monotonic() - cached[0] <= MAX_AGE_S:
            return cached[1]
        if cached is not None and not self._reading.acquire(blocking=False):
            return cached[1]
        if cached is None:
            self._reading.acquire()
        try:
            with self._lock:
                generation, cached = self._generation, self._cached
            if cached and time.monotonic() - cached[0] <= MAX_AGE_S:
                return cached[1]  # read by the one this call waited for
            status = self._read()
            with self._lock:
                if generation == self._generation:
                    self._cached = (time.monotonic(), status)
        finally:
            self._reading.release()
        return status

    def _read(self) -> DeviceStatus:
        wifi = self._wifi.status()
        addresses = own_addresses(self._wifi.interface())
        if addresses is None:
            addresses = output_of("hostname", "-I", timeout_s=5).split()
        return DeviceStatus(
            wifi=wifi,
            time_synchronised=self._clock.synchronised(),
            battery=read_battery(self._battery_pattern),
            address=(addresses or [""])[0],
            card_source=card_source(self._card, self._test),
            free_mb=self._free_bytes() // MEBIBYTE,
            brightness_adjustable=self._screen.backlight() is not None,
        )

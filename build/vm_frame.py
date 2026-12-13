"""A VM with the drives of a tablet for build/vm_migration.py, and how the check talks to it.

Unlike the VM of build/vm_console.py it keeps the variables of the firmware between starts (the
boot entries and BootNext that aludra-backup sets carry over to the next start, as on the
tablet), takes its drives as given (virtio, eMMC or a USB stick) and forwards SSH as well.
"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from build.vm_console import OVMF_CODE, Machine

SSH_PORT = 2222
COOKIE = "frame_device"
TIMED_OUT = 124  # the status of timeout(1)
SSH_FAILED = 255  # ssh itself failed: no connection


class Frame(Machine):
    """QEMU with 32-bit UEFI, the variables file `variables` and these drives."""

    def __init__(
        self, work: Path, name: str, variables: Path, drives: list[str], watchdog: bool = True
    ) -> None:
        """Prepare the VM. It starts on entering the context.

        `watchdog`: the watchdog of the hardware, as the tablet has one. While the emulated SD card
        is written, the emulation can stall the system for longer than its 30 s and reset it.
        """
        super().__init__(Path("/dev/null"), work, name, "")
        self.variables = variables
        self.drives = drives
        self.started: list[str] = []
        self.watchdog = watchdog

    @staticmethod
    def virtio(disk: Path, kind: str) -> list[str]:
        """Return the options of a disk on virtio, which the firmware starts first.

        OVMF would otherwise prefer a USB stick that is plugged in, as the firmware of a tablet
        may do as well.
        """
        return ["-drive", f"if=none,id=disk,format={kind},file={disk}",
                "-device", "virtio-blk-pci,drive=disk,bootindex=0"]  # fmt: skip

    @staticmethod
    def sd_card(disk: Path) -> list[str]:
        """Return the options of the built-in storage: an SD card (QEMU has no eMMC for a PC).

        The firmware does not start from it, as it does not from the eMMC of the tablet.
        """
        return ["-device", "sdhci-pci", "-drive", f"if=none,id=card,format=qcow2,file={disk}",
                "-device", "sd-card,drive=card"]  # fmt: skip

    @staticmethod
    def usb(disk: Path, kind: str = "raw") -> list[str]:
        """Return the options of a USB stick."""
        return ["-device", "qemu-xhci,id=xhci",
                "-drive", f"if=none,id=stick,format={kind},file={disk}",
                "-device",
                "usb-storage,bus=xhci.0,drive=stick,removable=on,bootindex=1"]  # fmt: skip

    def _command(self) -> list[str]:
        forward = f"user,id=net,hostfwd=tcp:127.0.0.1:{self.http_port}-:80"
        forward += f",hostfwd=tcp:127.0.0.1:{SSH_PORT}-:22"
        return [
            "qemu-system-x86_64", "-machine", "q35", "-cpu", "max", "-smp", "2", "-m", "2048",
            "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF_CODE}",
            "-drive", f"if=pflash,format=raw,file={self.variables}",
            *self.drives,
            *(["-device", "i6300esb"] if self.watchdog else []),
            "-vga", "std", "-display", "none",
            "-netdev", forward, "-device", "virtio-net-pci,netdev=net",
            "-serial", f"unix:{self.work / 'serial.sock'},server=on,wait=off",
            "-monitor", f"unix:{self.work / 'monitor.sock'},server=on,wait=off",
        ]  # fmt: skip

    def __enter__(self) -> Frame:
        """Switch the VM on and connect to its console."""
        super().__enter__()
        return self

    def wait_off(self, timeout_s: float) -> None:
        """Wait until the VM switched itself off (QEMU ends). Fails after the time."""
        process = self._process
        if process is None:
            return
        process.wait(timeout=timeout_s)


def collected(probe: Callable[[], Any], timeout_s: float, what: str) -> Any:
    """Ask `probe` every few seconds until it gives something. Return that. Fails after the time."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        found = probe()
        if found:
            return found
        time.sleep(5)
    raise TimeoutError(f"no {what} within {timeout_s} s")


def api(port: int, path: str, token: str = "", body: object = None) -> tuple[int, Any]:
    """Ask the service in the VM. Return the status and the answer as JSON (None if none)."""
    headers = {"Cookie": f"{COOKIE}={token}"} if token else {}
    data = None
    if isinstance(body, bytes):
        data, headers["Content-Type"] = body, "application/octet-stream"
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data, headers)
    try:
        with urllib.request.urlopen(request, timeout=120) as answer:  # noqa: S310 - the VM only
            text = answer.read()
            kind = answer.headers.get("Content-Type", "")
            return answer.status, json.loads(text) if "json" in kind else None
    except urllib.error.HTTPError as error:
        return error.code, None
    except (OSError, urllib.error.URLError):
        return 0, None


def ssh(key: Path, command: str, data: bytes | None = None, timeout_s: float = 600,
        check: bool = True) -> subprocess.CompletedProcess[str]:  # fmt: skip
    """Run a command as root in the VM over SSH, as the owner does from the computer.

    The emulated frame is slow: a connection that failed before the command ran (status 255) is
    tried again, up to five times.
    """
    for _ in range(5):
        result = _ssh_once(key, command, data, timeout_s)
        if result.returncode != SSH_FAILED:
            break
        time.sleep(10)
    if check and result.returncode != 0:
        raise RuntimeError(f"ssh {command!r} failed: {result.stderr[-600:]}")
    return result


def _ssh_once(key: Path, command: str, data: bytes | None,
              timeout_s: float) -> subprocess.CompletedProcess[str]:  # fmt: skip
    options = ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
               "-o", "BatchMode=yes", "-o", "ConnectTimeout=60",
               "-o", "LogLevel=ERROR"]  # fmt: skip
    try:
        done = subprocess.run(
            ["ssh", "-i", str(key), "-p", str(SSH_PORT), *options, "root@127.0.0.1", command],
            input=data, capture_output=True, timeout=timeout_s, check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired as late:
        # A start that is not far enough yet can hold the connection open without an answer
        done = subprocess.CompletedProcess(late.cmd, TIMED_OUT, b"", b"timed out")
    return subprocess.CompletedProcess(
        done.args, done.returncode, done.stdout.decode(errors="replace"),
        done.stderr.decode(errors="replace"),
    )  # fmt: skip


def wait_for_ssh(key: Path, frame: Frame, timeout_s: float) -> float:
    """Wait until root can log in over SSH. Return the seconds since the start."""
    collected(lambda: _ssh_once(key, "true", None, 90).returncode == 0, timeout_s, "SSH")
    return round(time.monotonic() - frame.started_at, 1)

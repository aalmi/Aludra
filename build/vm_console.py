"""The VM of build/vm_check.py: QEMU with 32-bit UEFI, its serial console and its monitor."""

from __future__ import annotations

import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import TracebackType

OVMF_CODE = Path("/usr/share/OVMF/OVMF32_CODE_4M.fd")
OVMF_VARS = Path("/usr/share/OVMF/OVMF32_VARS_4M.fd")
HTTP_PORT = 8080
HTTP_OK = 200
PROMPT = "aludra-vm# "
# What a terminal is told besides the text (colours, bracketed paste)
ESCAPES = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def overlay(work: Path, image: Path, name: str) -> Path:
    """Return a fresh qcow2 overlay over the image (the image itself is never written)."""
    path = work / f"{name}.qcow2"
    path.unlink(missing_ok=True)
    command = ["qemu-img", "create", "-q", "-f", "qcow2", "-b", str(image), "-F", "raw", str(path)]
    subprocess.run(command, check=True)
    return path


def http_answers(port: int) -> bool:
    """Tell whether the service answers on the forwarded port (the page for phone and computer)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as answer:
            return bool(answer.status == HTTP_OK)
    except (OSError, urllib.error.URLError):
        return False


class Console:
    """The serial console of the VM: everything it says lands in a log, with the time."""

    def __init__(self, path: Path, log: Path) -> None:
        """Connect to the socket QEMU offers for the serial port."""
        self._socket = _connected(path)
        self._text = ""
        self._lock = threading.Lock()
        self._log = log.open("a", encoding="utf-8")
        self._marks = 0
        # Every wait of a login or a command takes this many times as long (a slow host)
        self.patience = 1.0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        while True:
            try:
                data = self._socket.recv(4096)
            except OSError:
                return
            if not data:
                return
            text = data.decode("utf-8", "replace")
            with self._lock:
                self._text += text
            self._log.write(text)
            self._log.flush()

    def send(self, text: str) -> None:
        """Type this text on the console."""
        self._socket.sendall(text.encode())

    def wait_any(self, words: tuple[str, ...], timeout_s: float) -> str:
        """Wait until one of the words appears in new output. Return it ('' after the time)."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            with self._lock:
                for word in words:
                    at = self._text.find(word)
                    if at >= 0:
                        self._text = self._text[at + len(word) :]
                        return word
            time.sleep(0.1)
        return ""

    def wait_for(self, word: str, timeout_s: float) -> float:
        """Wait for the word. Return the moment it came. Fails after the time."""
        if not self.wait_any((word,), timeout_s):
            raise TimeoutError(f"the console did not say {word!r} within {timeout_s} s")
        return time.monotonic()

    def log_in(self, password: str) -> None:
        """Log in as root and set a prompt that cannot be mistaken."""
        self.send("root\n")
        # The image speaks German (LANG=de_DE.UTF-8)
        if not self.wait_any(("Password:", "Passwort:"), 60 * self.patience):
            raise TimeoutError("no question for the password")
        self.send(password + "\n")
        self.wait_for("# ", 60 * self.patience)
        self.send(f"PS1='{PROMPT}'; stty -echo cols 200\n")
        self.wait_for(PROMPT, 60 * self.patience)

    def run(self, command: str, timeout_s: float = 60) -> str:
        """Run a command in the shell of the VM. Return what it printed."""
        self._marks += 1
        mark = f"--- done {self._marks} ---"
        with self._lock:
            self._text = ""
        self.send(f"{command}; echo '{mark}'\n")
        deadline = time.monotonic() + timeout_s * self.patience
        while time.monotonic() < deadline:
            with self._lock:
                if mark in self._text:
                    printed, self._text = self._text.split(mark, 1)
                    printed = ESCAPES.sub("", printed.replace(PROMPT, "").replace("\r", ""))
                    return printed.strip()
            time.sleep(0.1)
        raise TimeoutError(f"{command!r} did not end within {timeout_s} s")

    def tail(self, lines: int) -> list[str]:
        """Return the last lines of the log."""
        self._log.flush()
        text = Path(self._log.name).read_text(encoding="utf-8", errors="replace")
        return text.splitlines()[-lines:]


def _connected(path: Path) -> socket.socket:
    """Connect to a Unix socket QEMU is about to open."""
    for _ in range(100):
        if path.exists():
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.connect(str(path))
            return client
        time.sleep(0.1)
    raise TimeoutError(f"no socket at {path}")


class Machine:
    """QEMU with the firmware of the tablet: 32-bit UEFI, a 64-bit processor, 2 GB."""

    def __init__(
        self, disk: Path, work: Path, name: str, password: str, extra: Path | None = None
    ) -> None:
        """Prepare a VM on this disk (and a second, `extra`). It starts on entering the context."""
        self.disk, self.work, self.name, self.password = disk, work, name, password
        self.extra = extra
        self.http_port = HTTP_PORT
        self.started_at = 0.0
        self._process: subprocess.Popen[bytes] | None = None
        self.console: Console

    def _command(self) -> list[str]:
        variables = self.work / f"{self.name}-vars.fd"
        variables.write_bytes(OVMF_VARS.read_bytes())
        return [
            "qemu-system-x86_64", "-machine", "q35", "-cpu", "max", "-smp", "2", "-m", "2048",
            "-drive", f"if=pflash,format=raw,readonly=on,file={OVMF_CODE}",
            "-drive", f"if=pflash,format=raw,file={variables}",
            "-drive", f"if=virtio,format=qcow2,file={self.disk}",
            # The watchdog of the hardware, as the tablet has one (iTCO_wdt): systemd arms it,
            # and a hang resets the VM
            "-device", "i6300esb",
            "-vga", "std", "-display", "none",
            "-netdev", f"user,id=net,hostfwd=tcp:127.0.0.1:{self.http_port}-:80",
            "-device", "virtio-net-pci,netdev=net",
            "-serial", f"unix:{self.work / 'serial.sock'},server=on,wait=off",
            "-monitor", f"unix:{self.work / 'monitor.sock'},server=on,wait=off",
            *self._extra_drive(),
        ]  # fmt: skip

    def _extra_drive(self) -> list[str]:
        if self.extra is None:
            return []
        return ["-drive", f"if=virtio,format=raw,readonly=on,file={self.extra}"]

    def __enter__(self) -> Machine:
        """Switch the VM on and connect to its console."""
        for name in ("serial.sock", "monitor.sock"):
            (self.work / name).unlink(missing_ok=True)
        log = (self.work / f"{self.name}-qemu.log").open("wb")
        self._process = subprocess.Popen(self._command(), stdout=log, stderr=subprocess.STDOUT)
        self.started_at = time.monotonic()
        self.console = Console(self.work / "serial.sock", self.work / f"{self.name}-console.log")
        return self

    def monitor(self, command: str) -> None:
        """Give the QEMU monitor a command."""
        client = _connected(self.work / "monitor.sock")
        client.sendall(command.encode() + b"\n")
        time.sleep(2)
        client.close()

    def power_cut(self) -> None:
        """Cut the power: the VM starts again at once, what the system had not written is lost."""
        self.monitor("system_reset")
        self.started_at = time.monotonic()

    def screenshot(self, name: str) -> str:
        """Save what the screen of the VM shows as a PNG in the work folder. Return its path."""
        path = self.work / name
        self.monitor(f"screendump {path} -f png")
        return str(path)

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Switch the VM off."""
        if self._process is not None and self._process.poll() is None:
            self._process.kill()
            self._process.wait()

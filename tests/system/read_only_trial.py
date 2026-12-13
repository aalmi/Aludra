"""The service on a read-only system with a writable data area.

This is the trial that test_read_only_root_confinement.py runs.

Usage (as root, in a mount namespace of its own):
    python3 -B -m tests.system.read_only_trial <folder> <log folder>

The folder becomes the device (`ALUDRA_TEST`): a file system that is read-only once it is set
up, with the data area (`data/`) and the runtime files (`run/`, memory on the device) as file
systems of their own that stay writable. The service starts, is used (settings, Wi-Fi, a paired
phone, an upload, the first photo of the display) and stopped. Prints one JSON object: what
landed where, and the lines of its output that tell of a failed write.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

from tests.lib import fixtures
from tests.lib.client import Client
from tests.lib.paths import FONTS, REPO
from tests.lib.stack import free_port
from tests.lib.waiting import wait_until

WRITABLE = ("data", "run")
REFUSED = ("Read-only file system", "Errno 30", "could not be opened for writing")
STOP_TIMEOUT_S = 60  # a loaded CI machine may take more than the five seconds of stop_process


def mount(*arguments: str) -> None:
    """Mount as root. Fail loudly."""
    subprocess.run(["mount", *arguments], check=True)


def set_up(device: Path) -> None:
    """Make the device: its files, then everything read-only but the data area and /run."""
    mount("-t", "tmpfs", "device", str(device))
    for name in WRITABLE:
        (device / name).mkdir()
        mount("-t", "tmpfs", name, str(device / name))
    fixtures.write_data_dir(device)
    (device / "etc").mkdir(exist_ok=True)  # the old place of the settings: empty, as after a move
    mount("-o", "remount,ro", str(device))


def started(device: Path, logs: Path) -> tuple[subprocess.Popen[bytes], Client]:
    """Start the service on the device. Return it and a client of its display."""
    port = free_port()
    environment = {
        **os.environ,
        "ALUDRA_TEST": str(device),
        "ALUDRA_PORT": str(port),
        "ALUDRA_FONTS": str(FONTS),
        "ALUDRA_TEST_BLOCKED_LOG": str(logs / "blocked.log"),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    with (logs / "service.log").open("wb") as log:
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", "tests.lib.service_launcher"],
            cwd=REPO,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    client = Client(port, device / "run/aludra/display-token")

    def answers() -> bool:
        try:
            return bool(client.state())
        except OSError:
            return process.poll() is not None

    wait_until(answers, timeout=60)
    return process, client


def used(client: Client, device: Path) -> dict[str, Any]:
    """Use the service as people do. Return the answers."""
    settings = client.post("/api/v2/settings", {"interval_s": 17})[0]
    phone = client.paired()
    photo = (sorted((device / "card").glob("*.jpg"))[0]).read_bytes()
    headers = {"Origin": f"http://{client.authority}", "Content-Type": "application/octet-stream"}
    upload = phone.request("POST", "/api/v2/photos", photo, headers)[0]
    first = client.get("/api/v2/photos")[1]["photos"][0]["id"]
    shown = client.post("/api/v2/display", {"photo": first})[0]
    return {"settings": settings, "upload": upload, "shown": shown}


def stopped(process: subprocess.Popen[bytes]) -> None:
    """Stop the service as systemd does: one SIGTERM, then wait until it has ended.

    A second SIGTERM would break off its end in order, before `end.json` is written.
    """
    process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=STOP_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def written(device: Path) -> dict[str, Any]:
    """Return what the service left on the data area."""
    data = device / "data"
    settings = json.loads((data / "configuration/settings.json").read_text(encoding="utf-8"))
    return {
        "interval_s": settings["core"]["interval_s"],
        "photos": len(list((data / "photos").glob("*.jpg"))),
        "files": sorted(path.name for path in data.iterdir()),
        "old place": sorted(path.name for path in (device / "etc").iterdir()),
    }


def main(device: Path, logs: Path) -> int:
    """Run the trial. Print what was found as one JSON object."""
    set_up(device)
    try:
        (device / "probe").write_text("x")
    except OSError as error:
        system = error.strerror
    else:
        system = "writable"
    process, client = started(device, logs)
    try:
        answers = used(client, device)
    finally:
        stopped(process)
    log = (logs / "service.log").read_text(encoding="utf-8", errors="replace")
    refused = [line for line in log.splitlines() if any(word in line for word in REFUSED)]
    result = {"system": system, **answers, **written(device), "refused": refused}
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))

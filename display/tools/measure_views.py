#!/usr/bin/env python3
"""Measures the native display on the device, one large view after the other, and prints a table.

Run on the tablet as root (copy it over, `/run` is mounted without the right to execute):

    scp display/tools/measure_views.py root@aludra.local:/root/
    ssh root@aludra.local python3 /root/measure_views.py [--seconds 20] [--views sky,weather]

What it does: turns on the measuring line of the display (`ALUDRA_STATS=1`, a drop-in below
/run/systemd that is gone after a restart anyway) and restarts the display, then for every view
sets it as the content of the large area (`POST /api/v2/settings {"main": ...}`), waits until the
view has opened and measures for a while. Afterwards the large area gets its old content back,
the drop-in is removed and the display restarts as it was, also after Ctrl-C.

Per view (columns): frames per second (fps). Gap between two frames shown, mean (gap), worst
95th percentile of the five-second lines (p95) and longest (max). Gaps over 33 ms (>33) and
stutters (stut: gaps over twice the usual gap of their five seconds, so that a movement stepping
at 20 or 10 per second does not count). Work of the render thread per frame in processor time,
mean, worst 95th percentile, longest, and frames over 16 ms of it (work, wp95, wmax, w>16). The
mean wait per frame for the graphics and the screen's next round (wait). Load of display and
service in percent of one core. Memory of the display (RSS and PSS). Clock of the processor
(mean, lowest, highest over all cores) and of the graphics, and the highest temperature of the
processor (its own sensors where there are any. Nonsense above 110 degrees is left out).
Only the standard library. Nothing is installed and nothing stays behind.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DISPLAY_UNIT = "aludra-display.service"
SERVICE_UNIT = "aludra.service"
JOURNAL_NAME = "aludra-displa"  # the program name as the journal keeps it (15 characters)
DROPIN = Path("/run/systemd/system") / f"{DISPLAY_UNIT}.d" / "zz-measure-views.conf"
CPU_FREQ = "/sys/devices/system/cpu/cpu{}/cpufreq/scaling_cur_freq"
TOKEN = Path("/run/aludra/display-token")  # with it the service takes a request for the display's
GPU = Path("/sys/class/drm/card0")
GPU_FREQ = (GPU / "gt_act_freq_mhz", GPU / "gt_cur_freq_mhz")
THERMAL = Path("/sys/class/thermal")
PLAUSIBLE_C = 110
TICKS = os.sysconf("SC_CLK_TCK")
STARTUP_S = 20
TIMEOUT_S = 10
SHOWN = ("ok", "stale")
# A five-second line of the measuring aid: `name=number` pairs after `fps=`.
FIGURE = re.compile(r"(\w+)=([\d.]+)")
COLUMNS = (
    ("view", 12),
    ("fps", 5),
    ("gap", 5),
    ("p95", 5),
    ("max", 6),
    (">33", 4),
    ("stut", 4),
    ("work", 5),
    ("wp95", 5),
    ("wmax", 5),
    ("w>16", 4),
    ("wait", 5),
    ("disp%", 5),
    ("serv%", 5),
    ("RSS", 4),
    ("PSS", 4),
    ("CPU MHz", 15),
    ("GPU", 4),
    ("°C", 3),
)


@dataclass
class Window:
    """What was measured for one view."""

    view: str
    lines: list[dict[str, float]] = field(default_factory=list)
    display_load: float = 0.0
    service_load: float = 0.0
    rss_mb: float = 0.0
    pss_mb: float = 0.0
    cpu_mhz: list[float] = field(default_factory=list)
    gpu_mhz: list[float] = field(default_factory=list)
    temperature: float = 0.0


def request(service: str, method: str, path: str, body: Any = None) -> Any:
    """Ask the service on this device and return the answer as JSON."""
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if TOKEN.is_file():
        headers["Authorization"] = f"Bearer {TOKEN.read_text(encoding='ascii').strip()}"
    call = urllib.request.Request(  # noqa: S310 (the address is the service on this device)
        service + path, data=data, method=method, headers=headers
    )
    with urllib.request.urlopen(call, timeout=TIMEOUT_S) as answer:  # noqa: S310 (as above)
        return json.load(answer)


def systemctl(*arguments: str) -> str:
    """Run systemctl and return its output."""
    done = subprocess.run(["systemctl", *arguments], check=True, capture_output=True, text=True)
    return done.stdout


def main_pid(unit: str) -> int:
    """The main process of a unit, 0 if it does not run."""
    return int(systemctl("show", "--property=MainPID", "--value", unit).strip() or 0)


def restart_display(measuring: bool) -> None:
    """Restart the display with or without its measuring line and wait until it draws."""
    if measuring:
        DROPIN.parent.mkdir(parents=True, exist_ok=True)
        DROPIN.write_text("[Service]\nEnvironment=ALUDRA_STATS=1\n")
    else:
        DROPIN.unlink(missing_ok=True)
    systemctl("daemon-reload")
    since = time.time()
    systemctl("restart", DISPLAY_UNIT)
    deadline = since + STARTUP_S
    while time.time() < deadline and not any("first frame" in line for line in journal(since)):
        time.sleep(1)


def journal(since: float, until: float | None = None) -> list[str]:
    """The lines the display wrote to the journal in a span of time (Unix seconds)."""
    command = ["journalctl", "--quiet", "--output=cat", f"_COMM={JOURNAL_NAME}"]
    command.append(f"--since=@{since:.0f}")
    if until is not None:
        command.append(f"--until=@{until:.0f}")
    return subprocess.run(command, check=False, capture_output=True, text=True).stdout.splitlines()


def cpu_seconds(pid: int) -> float:
    """Processor time a process has used so far, threads included."""
    if pid <= 0:
        return 0.0
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / TICKS


def memory_mb(pid: int) -> tuple[float, float]:
    """Resident and proportional memory of a process in MB. 0 and a note if it cannot be read."""
    values = {"Rss": 0.0, "Pss": 0.0}
    try:
        lines = Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
    except OSError as error:
        # The display was restarted in between (it has a new process): no figure for this view.
        print(f"memory of process {pid} not readable: {error}", file=sys.stderr)
        return 0.0, 0.0
    for line in lines:
        name = line.split(":")[0]
        if name in values:
            values[name] = int(line.split()[1]) / 1024
    return values["Rss"], values["Pss"]


def read_number(path: Path) -> float | None:
    """A number from a file of /sys, None if there is none."""
    try:
        return float(path.read_text().strip())
    except (OSError, ValueError):
        return None


def read_text(path: Path) -> str:
    """The text of a file of /sys, "?" if there is none."""
    try:
        return path.read_text().strip()
    except OSError:
        return "?"


def sample_clocks(window: Window) -> None:
    """Note the clock of every core, of the graphics and the highest temperature now."""
    for core in range(os.cpu_count() or 1):
        khz = read_number(Path(CPU_FREQ.format(core)))
        if khz is not None:
            window.cpu_mhz.append(khz / 1000)
    gpu = next((value for value in map(read_number, GPU_FREQ) if value is not None), None)
    if gpu is not None:
        window.gpu_mhz.append(gpu)
    window.temperature = max(window.temperature, temperature())


def temperature() -> float:
    """The highest plausible temperature of the processor now, 0 if none is known.

    The sensors of the processor itself (types TCPU, soc_dts*) count if there are any. A value
    above PLAUSIBLE_C is a sensor that reports nonsense (one showed 125 degrees on the tablet).
    """
    readings: dict[str, list[float]] = {"processor": [], "other": []}
    for zone in THERMAL.glob("thermal_zone*"):
        millidegrees = read_number(zone / "temp")
        if millidegrees is None or not 0 < millidegrees / 1000 <= PLAUSIBLE_C:
            continue
        kind = read_text(zone / "type")
        group = "processor" if kind == "TCPU" or kind.startswith("soc_dts") else "other"
        readings[group].append(millidegrees / 1000)
    return max(readings["processor"] or readings["other"] or [0.0])


def parse(lines: list[str]) -> list[dict[str, float]]:
    """The five-second lines of the measuring aid, as numbers."""
    return [
        {key: float(number) for key, number in FIGURE.findall(line)}
        for line in lines
        if "fps=" in line
    ]


def measure(service: str, view: str, seconds: int, settle: int) -> Window:
    """Show one view large, let it open, measure it."""
    request(service, "POST", "/api/v2/settings", {"main": view})
    time.sleep(settle)
    window = Window(view)
    display, served = main_pid(DISPLAY_UNIT), main_pid(SERVICE_UNIT)
    start = time.time()
    used = (cpu_seconds(display), cpu_seconds(served))
    while time.time() - start < seconds:
        sample_clocks(window)
        time.sleep(1)
    elapsed = time.time() - start
    window.display_load = (cpu_seconds(display) - used[0]) / elapsed * 100
    window.service_load = (cpu_seconds(served) - used[1]) / elapsed * 100
    window.rss_mb, window.pss_mb = memory_mb(display)
    # A line counts once its five seconds lie in the window.
    window.lines = parse(journal(start + 5, time.time() + 1))
    return window


def worst(lines: list[dict[str, float]], key: str) -> float:
    """The highest value of the five-second lines."""
    return max((line.get(key, 0.0) for line in lines), default=0.0)


def total(lines: list[dict[str, float]], key: str) -> float:
    """The sum over the five-second lines."""
    return sum(line.get(key, 0.0) for line in lines)


def weighted(lines: list[dict[str, float]], key: str) -> float:
    """The mean of a figure of the five-second lines, weighted by their frames."""
    timed = [line for line in lines if key in line and line.get("frames", 0) > 0]
    weights = total(timed, "frames")
    return sum(line[key] * line["frames"] for line in timed) / weights if weights else 0.0


def row(window: Window) -> list[str]:
    """One line of the table."""
    lines = window.lines
    cpu = window.cpu_mhz or [0.0]
    gpu = window.gpu_mhz or [0.0]
    return [
        window.view, f"{total(lines, 'frames') / max(1.0, total(lines, 'seconds')):.1f}",
        f"{weighted(lines, 'avg_ms'):.1f}", f"{worst(lines, 'p95_ms'):.1f}",
        f"{worst(lines, 'max_ms'):.1f}", f"{total(lines, 'over_33ms'):.0f}",
        f"{total(lines, 'stutter'):.0f}", f"{weighted(lines, 'work_avg_ms'):.1f}",
        f"{worst(lines, 'work_p95_ms'):.1f}", f"{worst(lines, 'work_max_ms'):.1f}",
        f"{total(lines, 'work_over_16ms'):.0f}", f"{weighted(lines, 'wait_avg_ms'):.1f}",
        f"{window.display_load:.0f}", f"{window.service_load:.0f}", f"{window.rss_mb:.0f}",
        f"{window.pss_mb:.0f}", f"{sum(cpu) / len(cpu):.0f} {min(cpu):.0f}-{max(cpu):.0f}",
        f"{sum(gpu) / len(gpu):.0f}", f"{window.temperature:.0f}",
    ]  # fmt: skip


def table(windows: list[Window]) -> str:
    """The table of all views."""
    lines = ["  ".join(name.rjust(width) for name, width in COLUMNS)]
    for window in windows:
        cells = row(window)
        lines.append("  ".join(cell.rjust(width) for cell, (_, width) in zip(cells, COLUMNS)))
    return "\n".join(lines)


def views_of(state: dict[str, Any]) -> list[str]:
    """The photos and every switched-on plugin with a large view, in the order of the user."""
    plugins = state.get("plugins", [])
    usable = [
        plugin["id"]
        for plugin in plugins
        if plugin.get("enabled") and plugin.get("has_detail") and plugin.get("status") in SHOWN
    ]
    return ["photos", *usable]


def arguments() -> argparse.Namespace:
    """What the command line asks for."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seconds", type=int, default=20, help="measured per view (default 20)")
    parser.add_argument("--settle", type=int, default=6, help="wait after opening (default 6)")
    parser.add_argument("--views", default="", help="comma-separated, default: photos, all plugins")
    parser.add_argument("--service", default="http://127.0.0.1", help="address of the service")
    return parser.parse_args()


def main() -> int:
    """Measure every view and put everything back as it was."""
    options = arguments()
    if os.geteuid() != 0:
        print("error: run as root on the device (it restarts the display)", file=sys.stderr)
        return 1
    state = request(options.service, "GET", "/api/v2/state")
    before = state.get("layout", {}).get("main") or "photos"
    views = [view for view in options.views.split(",") if view] or views_of(state)
    governor = read_text(Path(CPU_FREQ.format(0)).with_name("scaling_governor"))
    print(
        f"governor {governor}, {len(views)} views of {options.settle + options.seconds} s",
        flush=True,
    )
    windows: list[Window] = []
    try:
        restart_display(measuring=True)
        for view in views:
            windows.append(measure(options.service, view, options.seconds, options.settle))
            print(table(windows).splitlines()[-1], flush=True)
    except KeyboardInterrupt:
        print("interrupted, putting everything back", file=sys.stderr)
    finally:
        request(options.service, "POST", "/api/v2/settings", {"main": before})
        restart_display(measuring=False)
    print()
    print(table(windows))
    return 0


if __name__ == "__main__":
    sys.exit(main())

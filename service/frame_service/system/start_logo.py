"""The logo and its bar on the screen from the first moment of systemd.

Until the display has drawn its first frame nothing else is on the screen: the console is empty
(`quiet`), so it stays black for seconds. This writes logo and bar straight into the framebuffer
(`/dev/fb0`) instead, turned as the picture of the display is turned and in the pixels of the
display's own start view (start_picture.py): when the display takes the screen over, no pixel
changes.

    python3 -S -m frame_service.system.start_logo show [--now] [--logo-only] [--start-file <file>]
    python3 -S -m frame_service.system.start_logo console

`show` switches the console to graphics, so that it does not draw over the picture, writes it at
once into the framebuffer there is (at boot the firmware's, efifb) and again the moment the
graphics driver replaces it with its own (`follow`). The bar fills with the time since the
kernel started against how long the last starts took until the first photo showed
(`start-duration.json` in the data, written by the service, start_duration.py), never past
BAR_CAP: the display takes it over from there and fills it once its first photo is ready.
`--now` writes once, `--logo-only` without the bar (at shutdown). `--start-file` also writes
`ALUDRA_TURN` and `ALUDRA_START_EXPECTED_MS` there for the display, so that its first frame
is the same picture. Without a framebuffer (container, tests) it does nothing and ends with
success. `console` gives the console back (text), for the rescue shell.

Stdlib only, nothing else of the package, and `-S`: Python starts in a fraction of a second at
boot. Hence the turn is read here and not through the settings module (script_support, far
slower to import): the same rule, checked against it by service/tests/test_system_start_logo.py.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import statistics
import sys
import time
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .start_picture import (
    BITS,
    Framebuffer,
    Glyph,
    Placed,
    UnsupportedError,
    bar,
    encoded,
    frame,
    layout,
    placed,
    read_png,
)

FRAMEBUFFER = "dev/fb0"  # these three below the root of the system ("/" on the device)
SYSFS = "sys/class/graphics/fb0"
# The console in front (tty1 at boot). Not tty1 itself: systemd hands that to the user of the
# display while it runs (TTYPath), and root without CAP_DAC_OVERRIDE may not open it then.
CONSOLE = "dev/tty0"
DATA = Path("/srv/aludra")  # as frame_service.paths
CONFIGURATION = DATA / "configuration"
DURATIONS = "start-duration.json"  # as start_duration.FILE
PACKAGE = Path(__file__).resolve().parents[1]
DEVICES = PACKAGE.parent / "devices"
# Installed beside the service as in the repository: /usr/local/lib/aludra/{service,display}.
LOGO = PACKAGE.parents[1] / "display/qml/app/start-logo.png"
STRIPS = LOGO.with_name("start-bar.png")
DEFAULT_DEVICE = "odys-winpad-x9"  # as frame_service.device
ROTATIONS = (0, 90, 180, 270)
# The bar: how long a start takes when none was measured yet, the limits of a measured one, and
# how far it fills by time alone (Style.startBarCap).
EXPECTED_S, EXPECTED_RANGE_S = 20.0, (5.0, 120.0)
BAR_CAP = 0.9
# How long `show` keeps the bar going and looks out for the driver. How often it looks while
# the firmware's framebuffer stands (a short gap when the driver takes over). How long and how
# often it paints again once the driver's is there (it sets the screen up meanwhile). How often
# the bar moves on.
FOLLOW_S = 60.0
POLL_S = 0.02
SETTLE_S, REPAINT_S = 4.0, 0.5
BAR_STEP_S = 0.25
# Framebuffers the firmware leaves behind. The graphics driver replaces them.
FIRMWARE = ("simpledrmdrmfb", "EFI VGA", "VESA VGA", "VGA16 VGA", "simple")
KDSETMODE, KD_TEXT, KD_GRAPHICS = 0x4B3A, 0, 1
MODE = re.compile(r"(\d+)x(\d+)")


def _json(path: Path) -> dict[str, Any]:
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


def _rotation(section: Any, key: str) -> int | None:
    value = section.get(key) if isinstance(section, dict) else None
    return value if type(value) is int and value in ROTATIONS else None


def turn(configuration: Path) -> int:
    """Return the turn of the picture: as stored, else as the device description says, else 0."""
    stored = _rotation(_json(configuration / "settings.json").get("core"), "rotation")
    if stored is not None:
        return stored
    wanted = os.environ.get("ALUDRA_DEVICE", DEFAULT_DEVICE)
    path = Path(wanted) if wanted.endswith(".json") else DEVICES / f"{wanted}.json"
    return _rotation(_json(path).get("display"), "default_rotation") or 0


def expected_s(data: Path) -> float:
    """Return how long a start is expected to take: the median of the last ones measured."""
    measured = _json(data / DURATIONS).get("ready_s")
    usable = [
        float(value)
        for value in (measured if isinstance(measured, list) else [])
        if type(value) in (int, float) and EXPECTED_RANGE_S[0] <= value <= EXPECTED_RANGE_S[1]
    ]
    return statistics.median(usable) if usable else EXPECTED_S


def progress(boot_s: float, expected: float) -> float:
    """Return how full the bar is `boot_s` after the start of the kernel (StartView.timed)."""
    return min(BAR_CAP, max(0.0, boot_s / expected))


def _pair(text: str) -> tuple[int, int]:
    first, second = text.split(",")
    return int(first), int(second)


def framebuffer(sysfs: Path) -> Framebuffer:
    """Read size, depth, line length and pan of a framebuffer from its sysfs folder."""
    modes = sysfs / "modes"
    found = MODE.search(modes.read_text()) if modes.exists() else None
    virtual = _pair((sysfs / "virtual_size").read_text())
    width, height = (int(found[1]), int(found[2])) if found else virtual
    bits = int((sysfs / "bits_per_pixel").read_text())
    stride = int((sysfs / "stride").read_text())
    pan_x, pan_y = _pair((sysfs / "pan").read_text())
    if bits not in BITS or min(width, height) <= 0 or stride < width * bits // 8:
        raise UnsupportedError(f"{width}x{height}, {bits} bits per pixel, {stride} bytes per line")
    return Framebuffer(width, height, bits, stride, pan_y * stride + pan_x * bits // 8)


class Painter:
    """Writes logo and bar into whatever framebuffer is there."""

    def __init__(self, root: Path, turned: int, with_bar: bool = True) -> None:
        """Paint into the framebuffer below `root`, turned by `turned`."""
        self.sysfs, self.device, self.turned = root / SYSFS, root / FRAMEBUFFER, turned
        self.with_bar = with_bar
        self._files: tuple[Glyph, Glyph] | None = None

    def name(self) -> str | None:
        """Return the name of the framebuffer there is now. None while there is none."""
        try:
            return (self.sysfs / "name").read_text().strip()
        except OSError:
            return None

    def _parts(self, filled: float) -> tuple[Framebuffer, Placed, Placed | None]:
        """Return the framebuffer, the logo on it and the bar on it (None without the bar)."""
        screen = framebuffer(self.sysfs)
        self._files = self._files or (read_png(LOGO), read_png(STRIPS))
        logo, strips = self._files
        on_screen, bar_at = layout(screen, logo, strips, self.turned)
        if not self.with_bar:
            return screen, on_screen, None
        shown = placed(bar(strips, filled), screen.width, screen.height, self.turned, bar_at)
        return screen, on_screen, shown

    def paint(self, filled: float) -> str:
        """Write the whole picture once. Return what was written, for the journal."""
        screen, logo, shown = self._parts(filled)
        picture = frame(screen, [logo] if shown is None else [logo, shown])
        descriptor = os.open(self.device, os.O_WRONLY)
        try:
            os.pwrite(descriptor, picture, screen.pan)
        finally:
            os.close(descriptor)
        return f"{screen.width}x{screen.height}, {screen.bits} bits, turned {self.turned}"

    def paint_bar(self, filled: float) -> None:
        """Write only the pixels of the bar, line by line."""
        screen, _, shown = self._parts(filled)
        if shown is None:
            return
        descriptor = os.open(self.device, os.O_WRONLY)
        try:
            for index, row in enumerate(shown.rows):
                line = screen.pan + (shown.top + index) * screen.stride
                os.pwrite(
                    descriptor, encoded(row, screen.bits), line + shown.left * screen.bits // 8
                )
        finally:
            os.close(descriptor)


class Follower:
    """One look at the framebuffer after another. See `follow`."""

    def __init__(self, painter: Painter, filled: Callable[[], float]) -> None:
        """Follow the framebuffer `painter` paints into, with the bar as `filled` says."""
        self.painter, self.filled = painter, filled
        self.painted: str | None = None  # the framebuffer painted on
        self.settled: float | None = None  # until when the driver's is painted again
        self.shown = -1.0  # how full the bar on the screen is

    def look(self, now: float) -> str | None:
        """Paint what is due now. Return the name of the framebuffer there is."""
        name, wanted = self.painter.name(), self.filled()
        if name is None:
            return None
        if name != self.painted or (self.settled is not None and now < self.settled):
            try:
                done = self.painter.paint(wanted)
            except OSError:  # between two drivers, the next look tries again
                return name
            if name != self.painted:
                print(f"start logo: shown on {name} ({done})", flush=True)
            self.painted, self.shown = name, wanted
            if name not in FIRMWARE and self.settled is None:
                self.settled = now + SETTLE_S
        elif self.painter.with_bar and wanted > self.shown:
            try:
                self.painter.paint_bar(wanted)
            except OSError:  # between two drivers, the next look tries again
                return name
            self.shown = wanted
        return name

    def done(self, now: float) -> bool:
        """Tell whether there is nothing more to do: the driver's painted, the bar at its end."""
        full = self.shown >= BAR_CAP or not self.painter.with_bar
        return self.settled is not None and now >= self.settled and full


def follow(
    painter: Painter,
    filled: Callable[[], float],
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Paint on the framebuffer there is, again when another takes its place. Move the bar.

    The firmware's framebuffer (efifb) is there from the first second of the kernel. The
    graphics driver replaces it seconds later, and its own starts black. So the picture goes
    onto the first at once and onto the driver's as soon as that appears (looked for every
    POLL_S), and is painted again for SETTLE_S while the driver sets the screen up. The bar
    moves on every BAR_STEP_S until it stands at BAR_CAP. Ends then, or after FOLLOW_S.
    Returns whether anything was painted.
    """
    follower, deadline = Follower(painter, filled), clock() + FOLLOW_S
    while True:
        now = clock()
        name = follower.look(now)
        if follower.done(now) or now >= deadline:
            return follower.painted is not None
        waiting = name is None or name in FIRMWARE or name != follower.painted
        sleep(POLL_S if waiting else min(REPAINT_S, BAR_STEP_S))


def console(path: Path, mode: int) -> None:
    """Switch the console to graphics (it draws nothing then) or back to text."""
    descriptor = os.open(path, os.O_RDWR | os.O_NOCTTY)
    try:
        fcntl.ioctl(descriptor, KDSETMODE, mode)
    finally:
        os.close(descriptor)


def write_start(path: Path, turned: int, expected: float) -> None:
    """Write turn and expected duration of the start for the display, whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    text = f"ALUDRA_TURN={turned}\nALUDRA_START_EXPECTED_MS={round(expected * 1000)}\n"
    fresh.write_text(text, encoding="utf-8")
    fresh.replace(path)


def places() -> tuple[Path, Path, Path]:
    """Return the root of the system, the configuration and the data. Below ALUDRA_TEST."""
    base = os.environ.get("ALUDRA_TEST")
    if base:
        data = Path(base) / "data"
        return Path(base), data / CONFIGURATION.relative_to(DATA), data
    return Path("/"), CONFIGURATION, DATA


def show(wait: bool, with_bar: bool, start_file: Path | None) -> str:
    """Show the picture. Return what was done, for the journal."""
    root, configuration, data = places()
    turned, expected = turn(configuration), expected_s(data)
    if start_file is not None:
        write_start(start_file, turned, expected)
    painter = Painter(root, turned, with_bar)
    if painter.name() is None and not wait:
        return "no framebuffer, nothing shown"
    try:
        console(root / CONSOLE, KD_GRAPHICS)
    except OSError as error:
        print(f"start logo: the console stays as it is ({error})", file=sys.stderr)

    def filled() -> float:
        return progress(time.monotonic(), expected)

    if not wait:
        return f"shown ({painter.paint(filled())})"
    return "done" if follow(painter, filled) else "no framebuffer, nothing shown"


def _show_options(options: list[str]) -> tuple[bool, bool, Path | None] | None:
    """Return (wait, with bar, start file) of the options of `show`. None if not understood."""
    flags = {"--now", "--logo-only"}
    rest = [option for option in options if option not in flags]
    understood = (not rest) or (
        len(rest) == len(("--start-file", "f")) and rest[0] == "--start-file"
    )
    if not understood:
        return None
    return "--now" not in options, "--logo-only" not in options, Path(rest[1]) if rest else None


def main(arguments: list[str]) -> int:
    """Run one command. 0 also without a framebuffer, 1 on a failure, 2 on a misuse."""
    understood = _show_options(arguments[1:]) if arguments[:1] == ["show"] else None
    if understood is None and arguments != ["console"]:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        if understood is None:
            console(places()[0] / CONSOLE, KD_TEXT)
        else:
            print(f"start logo: {show(*understood)}")
    except UnsupportedError as error:
        print(f"start logo: not shown, {error}")
    except (OSError, ValueError, zlib.error) as error:
        print(f"start logo: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

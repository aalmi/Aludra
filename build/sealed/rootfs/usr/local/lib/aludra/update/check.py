#!/usr/bin/python3
"""The daily look into the update channel (docs/updates.md), aludra-update-check.

The channel is a pointer only, `<source>/stable.json` or `beta.json`:
    {"version": "1.3", "url": "aludra-1.3.raucb", "security": false,
     "notes": ["update.notes.1-3"], "min_version": "1.2", "expires": "2027-01-15T00:00:00Z"}
`url` may be relative to the channel. Whether the bundle is genuine and which version it carries
the device sees on the signed bundle itself: `rauc info` reads its manifest and signature by
streaming, and RAUC and update/pre-install check them again when it is written. The pointer is
taken only before `expires` (a channel that stopped changing is not "up to date") and only
after the clock was set from the network: RAUC checks certificates against the clock.

A newer version is written into the free slot right away (Automatic) or only noted (Notify),
then aludra-update-switch makes it the next to start, in the night (system/update_switch.py of
the service). What came of the look is in update/check.json for the settings page.
The page writes update/settings.json: {"channel": "stable" | "beta", "automatic": "install" |
"notify" | "off"}. Without it the device takes the stable channel and installs.

What to do is the first argument (aludra-update@<what>.service, the service starts them):
    daily      the look of the timer, as the owner chose (the default)
    look       "Jetzt suchen": as daily, but with automatic updates off it looks and tells
    install    write the version the channel offers, also when only told of it ("Nur melden")
    card-look  read the bundle on the photo card (update/card.py)
    card       write the bundle on the photo card
One runs at a time (a lock in /run). While one runs, /run/aludra/update-busy.json tells the
service what it does: {"what": "looking" | "installing", "version", "source", "since"}.

The address of the channels comes with the system (update-source, set by a release build). The
developer option: an address in update/own-source on the data area takes its place.
"""

from __future__ import annotations

import configparser
import contextlib
import datetime
import fcntl
import json
import os
import subprocess
import sys
import time
import types
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import card  # beside this file
import versions

UPDATE = Path("/srv/aludra/update")
SOURCE = Path("/usr/local/share/aludra/update-source")
SYNCHRONIZED = Path("/run/systemd/timesync/synchronized")
SYSTEM_CONF = Path("/etc/rauc/system.conf")
# Where the address of a bundle being streamed is noted for update/trust.py
STREAMED = Path("/run/aludra/rauc/streamed")
BUSY = Path("/run/aludra/update-busy.json")
LOCK = Path("/run/aludra/update.lock")
CARD = Path("/media/card")  # where the photo card or the stick is mounted
CARD_NOTE = Path("/run/aludra/update-card.json")  # what update/card.py found there
WHAT = ("daily", "look", "install", "card-look", "card")
CHANNELS = ("stable", "beta")
MODES = ("install", "notify", "off")
CHANNEL_BYTES = 64 * 1024
TIMEOUT_S = 30
# How long writing a whole slot may take on the tablet, streamed and at low priority
INSTALL_S = 4 * 3600
# How long "later" holds off a version (system/update_files.py of the service)
LATER_S = 7 * 24 * 3600

Run = Callable[..., "subprocess.CompletedProcess[str]"]


class LookError(Exception):
    """The look ends here, with a result for check.json."""

    def __init__(self, result: str, detail: str = "") -> None:
        """Keep the result and what led to it."""
        super().__init__(result)
        self.result, self.detail = result, detail


def run(command: list[str], timeout: float = 600) -> subprocess.CompletedProcess[str]:
    """Run a program and keep what it printed."""
    return subprocess.run(command, capture_output=True, text=True, check=False, timeout=timeout)


def read_json(path: Path) -> dict[str, Any]:
    """Return the object a file holds, {} without one."""
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return content if isinstance(content, dict) else {}


def settings(update: Path) -> tuple[str, str]:
    """Return channel and mode the owner chose, the stable channel and installing without."""
    chosen = read_json(update / "settings.json")
    channel, mode = chosen.get("channel"), chosen.get("automatic")
    return (
        channel if channel in CHANNELS else "stable",
        mode if mode in MODES else "install",
    )


def source(update: Path) -> str:
    """Return the address of the channels: the own one on the data area, else the system's."""
    for path in (update / "own-source", SOURCE):
        try:
            address = path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            continue
        if address.startswith(("https://", "http://")):
            return address.rstrip("/")
    return ""


def fetch(url: str) -> dict[str, Any]:
    """Return the channel at this address, as an object."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_S) as answer:  # noqa: S310 # http(s) only
            body = answer.read(CHANNEL_BYTES + 1)
    except (OSError, urllib.error.URLError, ValueError) as error:
        raise LookError("unreachable", str(error)) from error
    try:
        if len(body) > CHANNEL_BYTES:
            raise ValueError("the channel is too long")
        content = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise LookError("invalid_channel", str(error)) from error
    if not isinstance(content, dict):
        raise LookError("invalid_channel", "not an object")
    return content


def moment(text: object) -> float:
    """Return the seconds of a date of ISO 8601 (UTC unless it says otherwise)."""
    if not isinstance(text, str):
        raise ValueError("no date")
    parsed = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.timestamp()


def pointer(content: dict[str, Any], address: str, now: float) -> dict[str, Any]:
    """Return the checked pointer of a channel, its bundle address made whole."""
    version, url = content.get("version"), content.get("url")
    notes, lowest = content.get("notes", []), content.get("min_version", "")
    if not isinstance(version, str) or not versions.valid(version):
        raise LookError("invalid_channel", "no usable version")
    if not isinstance(url, str) or not url:
        raise LookError("invalid_channel", "no address of the bundle")
    if not isinstance(notes, list) or not all(isinstance(note, str) for note in notes):
        raise LookError("invalid_channel", "notes are a list of text keys")
    if lowest and (not isinstance(lowest, str) or not versions.valid(lowest)):
        raise LookError("invalid_channel", "no usable min_version")
    try:
        expires = moment(content.get("expires"))
    except ValueError as error:
        raise LookError("invalid_channel", f"no usable expires: {error}") from error
    if now > expires:
        raise LookError("channel_expired", str(content.get("expires")))
    bundle = urllib.parse.urljoin(address, url)
    if not bundle.startswith(("https://", "http://")):
        raise LookError("invalid_channel", "the bundle lies on the web or nowhere")
    security = content.get("security") is True
    return {"version": version, "url": bundle, "security": security, "notes": notes, "min": lowest}


def known(version: str, update: Path) -> str:
    """Return what the device knows of this version already: a result, '' when it is new."""
    newest = versions.installed(update)
    if newest and versions.compare(version, newest) <= 0:
        return "up_to_date"
    lowest = versions.floor(update)
    if lowest and versions.compare(version, lowest) < 0:
        return "too_old"
    if versions.failed(version, update):
        return "failed_before"
    for name in ("pending.json", "trial.json"):
        if read_json(update / name).get("version") == version:
            return "waiting"
    return ""


def bundle_info(url: str, command: Run) -> dict[str, Any]:
    """Return compatible and version of the bundle as RAUC reads them, signature checked."""
    command(["systemctl", "start", "rauc.service"])  # the keyring (update/prepare) and NBD
    asked = command(["rauc", "info", "--output-format=json", url])
    if asked.returncode != 0:
        raise LookError("refused", asked.stderr.strip()[-500:])
    try:
        info = json.loads(asked.stdout)
    except ValueError as error:
        raise LookError("refused", "rauc info gave no JSON") from error
    return info if isinstance(info, dict) else {}


def compatible() -> str:
    """Return the kind of device RAUC is set up for (/etc/rauc/system.conf)."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(SYSTEM_CONF, encoding="utf-8")
    except (configparser.Error, UnicodeDecodeError):
        return ""
    return parser.get("system", "compatible", fallback="")


def busy(what: str, version: str = "", source: str = "network") -> None:
    """Tell the service what runs: "looking" or "installing" (update-busy.json in /run)."""
    content = {
        "what": what,
        "version": version or None,
        "source": source,
        "since": int(time.time()),
    }
    try:
        BUSY.parent.mkdir(parents=True, exist_ok=True)
        fresh = BUSY.with_name(BUSY.name + ".new")
        fresh.write_text(json.dumps(content) + "\n", encoding="utf-8")
        fresh.replace(BUSY)
    except OSError as error:
        print(f"aludra-update-check: cannot note what runs: {error}", flush=True)


@contextlib.contextmanager
def alone() -> Iterator[bool]:
    """Hold the lock of the updates while it is free. Yield whether it was."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(LOCK, os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            BUSY.unlink(missing_ok=True)
    finally:
        os.close(descriptor)


def write(url: str, version: str, command: Run, source: str = "network") -> tuple[str, str]:
    """Let RAUC write a bundle into the free slot. Return the result and what RAUC said."""
    busy("installing", version, source)
    written = command(["rauc", "install", url], timeout=INSTALL_S)
    if written.returncode != 0:
        return "install_failed", written.stderr.strip()[-500:]
    return "installed", ""


def chosen(update: Path, version: str, now: float) -> bool:
    """Tell whether the owner chose to install this version, told of only ("Nur melden").

    The service keeps the choice in update/choice.json: tonight or now, or later that is older
    than seven days. Then the daily look writes it.
    """
    choice = read_json(update / "choice.json")
    if choice.get("version") != version or choice.get("when") not in ("tonight", "now", "later"):
        return False
    at = choice.get("at")
    return choice["when"] != "later" or (isinstance(at, int) and now - at >= LATER_S)


def mode_for(update: Path, what: str) -> tuple[str, str]:
    """Return channel and mode of this look: as the owner chose, or as a surface asked."""
    channel, mode = settings(update)
    if what == "install":
        return channel, "install"
    if what == "look" and mode == "off":
        return channel, "notify"
    return channel, mode


def look(update: Path, command: Run, now: float, what: str = "daily") -> dict[str, Any]:
    """Look into the channel and act on it. Return what came of it."""
    channel, mode = mode_for(update, what)
    if mode == "off":
        raise LookError("off")
    address = source(update)
    if not address:
        raise LookError("no_source", "this system names no address of updates")
    if not SYNCHRONIZED.exists():
        raise LookError("waiting_for_time", "the clock has not been set from the network yet")
    offer = pointer(fetch(f"{address}/{channel}.json"), f"{address}/{channel}.json", now)
    if offer["min"]:
        versions.raise_noted(versions.MINIMUM, offer["min"], update)
    found = {"channel": channel} | {k: offer[k] for k in ("version", "security", "notes")}
    already = known(offer["version"], update)
    if already:
        return found | {"result": already}
    info = bundle_info(offer["url"], command)
    if info.get("version") != offer["version"] or info.get("compatible") != compatible():
        detail = f"the bundle is {info.get('compatible')!r} {info.get('version')!r}"
        raise LookError("refused", detail + ", not what the channel says or this device is")
    if mode == "notify" and not chosen(update, offer["version"], now):
        return found | {"result": "available"}
    STREAMED.parent.mkdir(parents=True, exist_ok=True)
    STREAMED.write_text(offer["url"] + "\n", encoding="utf-8")  # who signed it (update/trust.py)
    try:
        result, detail = write(offer["url"], offer["version"], command)
    finally:
        STREAMED.unlink(missing_ok=True)
    return found | {"result": result} | ({"detail": detail} if detail else {})


def note(update: Path, found: dict[str, Any], now: float) -> None:
    """Write what came of the look (update/check.json) whole or not at all."""
    update.mkdir(parents=True, exist_ok=True)
    fresh = update / "check.json.new"
    fresh.write_text(json.dumps(found | {"at": int(now)}) + "\n", encoding="utf-8")
    fresh.replace(update / "check.json")


def act(update: Path, command: Run, now: float, what: str) -> dict[str, Any] | None:
    """Do what was asked. Return what to note in check.json, None for nothing."""
    this = types.SimpleNamespace(**globals())  # what is here, as it is now
    if what == "card-look":
        card.look(update, command, this, CARD)
        return None
    if what == "card":
        return card.install(update, command, this, CARD)
    busy("looking")
    return look(update, command, now, what)


def main(
    update: Path = UPDATE,
    command: Run = run,
    now: Callable[[], float] = time.time,
    what: str = "daily",
) -> int:
    """Look once, note the result. Exit 1 only when an update could not be written."""
    if what not in WHAT:
        print(f"aludra-update-check: what is {what!r}? One of {', '.join(WHAT)}", flush=True)
        return 2
    with alone() as free:
        if not free:
            print("aludra-update-check: another look or installation runs", flush=True)
            return 0
        try:
            found = act(update, command, now(), what)
        except LookError as ended:
            found = {"result": ended.result} | ({"detail": ended.detail} if ended.detail else {})
        if found is not None:
            note(update, found, now())
    print(f"aludra-update-check: {what} {json.dumps(found)}", flush=True)
    return 1 if found is not None and found["result"] == "install_failed" else 0


if __name__ == "__main__":
    sys.exit(main(what=sys.argv[1] if len(sys.argv) > 1 else "daily"))

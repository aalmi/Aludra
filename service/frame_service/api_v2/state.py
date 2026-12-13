"""The state of API version 2 and its revision.

`revision` rises whenever anything in the state except `time` and the time left on the
pairing code (`pairing.remaining_ms`) changes. The service does not track every source of
change. It compares a digest of the state when someone asks. A surface that listens to the
event stream is told at once of what the parts announce (`touch`), and within
`WATCH_INTERVAL_S` of the rest (battery, signal, the clock of the night rest). A question
with `?since=` is answered without building the state while the last look is younger than
`FRESH_S` and nothing was announced since. Otherwise the state is built and compared.
"""

from __future__ import annotations

import hashlib
import json
import socket
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .. import API_VERSION, context, journal
from ..known_networks import Network
from ..paths import MEBIBYTE
from ..photos.library import PhotoLibrary
from ..plugins.manager import PluginView
from ..plugins.results import MAX_SUGGESTIONS
from ..system import time_zone as zones
from ..system.boot_record import Start
from ..system.screen import ON
from ..system.status import Battery, DeviceStatus
from ..system.wifi import WifiStatus
from . import country
from . import settings as view
from .plugin_entry import plugin_entry

if TYPE_CHECKING:
    from ..app import App

WATCH_INTERVAL_S = 5
# Half the pace at which the display asks (`Style.intervalStateSync`, 4 s): what nobody
# announces may show up to this much later.
FRESH_S = 2.0
STAMP_MAX = 40
WEAKEST_DBM = -100


def _lasting(content: dict[str, Any]) -> dict[str, Any]:
    """Return the state without what changes by the passing of time alone (`remaining_ms`).

    The revision follows what is shown, not the clock: a countdown that is running would
    otherwise raise it at every question.
    """
    pairing = {key: value for key, value in content["pairing"].items() if key != "remaining_ms"}
    return {**content, "pairing": pairing}


def _upload_room_mb(app: App, free_mb: int | None) -> int | None:
    """Return the MiB an upload may have right now, None while the free space is unknown.

    That is the free space less the reserve and less the uploads still arriving.
    """
    if free_mb is None:
        return None
    return app.photos.upload_room.available_bytes(free_mb * MEBIBYTE) // MEBIBYTE


def signal_percent(dbm: int | None) -> int | None:
    """Turn a signal strength in dBm into 0 to 100 (-100 dBm and below is 0, -50 and above 100)."""
    return None if dbm is None else max(0, min(100, 2 * (dbm - WEAKEST_DBM)))


def wifi_fields(wifi: WifiStatus, address: str, known: list[Network]) -> dict[str, Any]:
    """Return `device.wifi`: the connection and the known networks, never a password."""
    return {
        "present": wifi.present,
        "connected": wifi.connected,
        "ssid": wifi.ssid or None,
        "signal": signal_percent(wifi.signal_dbm),
        "address": address or None,
        "known": [
            {
                "ssid": network.ssid,
                "secured": bool(network.password),
                "hidden": network.hidden,
                "last_connected": network.last_connected or None,
                "current": wifi.connected and wifi.ssid == network.ssid,
            }
            for network in known
        ],
    }


def time_zone() -> str:
    """Return the name of the device's time zone (`Europe/Berlin`), as far as it is known."""
    return zones.current() or time.tzname[0]  # no link to read: the short name must do


def screen_fields(mode: str) -> dict[str, Any]:
    """Return what the state says of the screen: whether it rests (`night`) and why (`screen`)."""
    return {"night": mode != ON, "screen": mode}


def software_stamp(path: Path) -> str:
    """Return the build date of the system as the image build left it, '' if unknown."""
    try:
        with path.open(encoding="utf-8", errors="replace") as file:
            return " ".join(file.read(200).split())[:STAMP_MAX]
    except OSError:
        return ""  # development: no image, no stamp


def battery_fields(battery: Battery | None, warning: str | None) -> dict[str, Any] | None:
    """Return what the state says of the battery, None without one."""
    if battery is None:
        return None
    return {"percent": battery.percent, "charging": battery.charging, "warning": warning}


def suggestions(plugins: list[PluginView], library: PhotoLibrary) -> list[dict[str, str]]:
    """Return the photos plugins suggest to the slideshow, in the order of the plugins.

    Heard are enabled plugins that may suggest (`slideshow` under `uses`, allowed by the
    user) and have data. A suggestion counts if its photo is in the library, and names it
    by the id it has now.
    """
    found = []
    for plugin in plugins:
        heard = plugin.enabled and plugin.allow.get("slideshow") is True
        for entry in plugin.state.suggest if heard else ():
            photo = library.find(entry["photo"])
            try:
                current = library.photo_id(photo) if photo else None
            except OSError as error:
                journal.note("suggested photo", error, missing_ok=True)  # just removed
                continue
            if current:
                found.append({"photo": current, "line": entry["line"], "plugin": plugin.entry.id})
    return found[:MAX_SUGGESTIONS]


def _without_local_data(entry: dict[str, Any]) -> dict[str, Any]:
    """Return a plugin of the state as a surface on another device may see it."""
    return {**entry, "data": None, "links": None} if entry["local_only"] else entry


def last_start_fields(start: Start | None) -> dict[str, Any] | None:
    """Return `device.last_start`: this start and how the run before it ended."""
    if start is None:
        return None
    return {
        "at": start.at,
        "previous_end": start.previous_end,
        "previous_end_at": start.previous_end_at,
    }


class StateBuilder:
    """Puts the state together and counts its revisions."""

    def __init__(self, app: App) -> None:
        """Create the builder. Revisions start at the current time, so they never repeat."""
        self._app = app
        self._lock = threading.Lock()
        self._revision = int(time.time())
        self._digest = ""
        self._photo_revision = (self._revision, "")
        self._stamp: str | None = None
        self._pending = threading.Event()
        self._looked_at: float | None = None  # time.monotonic() of the last digest
        self._touched_at = 0.0  # time.monotonic() of the last `touch`
        self._clock_sets = 0  # how often the clock was set by hand

    def _device(self, core: dict[str, Any], status: DeviceStatus) -> dict[str, Any]:
        app = self._app
        if self._stamp is None:
            self._stamp = software_stamp(app.paths.build_stamp)
        return {
            "name": socket.gethostname(),
            "software": self._stamp,
            "brightness": core["brightness"],
            "brightness_adjustable": status.brightness_adjustable,
            **screen_fields(app.screen.mode(core)),
            "night_rest": context.night_of(core),
            "rotation": core["rotation"],
            "time_zone": core["time_zone"],
            "clock_synchronised": status.time_synchronised,
            "battery": battery_fields(status.battery, app.battery.warning()),
            "wifi": wifi_fields(status.wifi, status.address, app.wifi.known()),
            "storage": {
                "free_mb": status.free_mb,
                "card": status.card_source or None,
                "upload_max_mb": app.paths.limits.upload_max_bytes // MEBIBYTE,
                "upload_room_mb": _upload_room_mb(app, status.free_mb),
            },
            "diagnosis": app.diagnosis.status,
            "last_start": last_start_fields(app.boot_record.last_start),
            "damaged_files": self._damaged_files(),
            "update": app.updates.fields(),
        }

    def _damaged_files(self) -> list[str]:
        """Return the names of the damaged files of what the user chose (`DocumentStore`)."""
        app = self._app
        stores = (app.settings, app.secrets, app.pairing.devices)
        return [name for name in (store.damaged() for store in stores) if name]

    def _slideshow(self, core: dict[str, Any], plugins: list[PluginView]) -> dict[str, Any]:
        library = self._app.photos.library
        photos = library.state()
        if self._photo_revision[1] != photos.version:
            self._photo_revision = (self._photo_revision[0] + 1, photos.version)
        pinned = None
        number = library.pinned_number(photos.photos, core["pinned_photo"])
        if number >= 0:
            try:
                pinned = library.photo_id(photos.photos[number])
            except OSError as error:
                journal.note("pinned photo", error, missing_ok=True)  # just removed
        counts = {
            "count": len(photos.photos),
            "internal": photos.internal_count,
            "revision": self._photo_revision[0],
        }
        shown = {
            "photos": counts,
            "pinned": pinned,
            "place_names": {**context.place_names_of(core), "ask": self._ask_place_names(core)},
            "suggestions": suggestions(plugins, library),
        }
        return {**view.slideshow_view(core), **shown}

    def _ask_place_names(self, core: dict[str, Any]) -> bool:
        """Tell whether the user is to be asked whether positions may go to the place names."""
        return not core["place_names_decided"] and self._app.places.wanted

    def _content(self) -> dict[str, Any]:
        """Return the state without `revision` and `time`."""
        app = self._app
        core = app.settings.core()
        surroundings = {
            **context.context_of(core),
            **country.context_fields(app.plugins.catalog, core),
        }
        plugins = app.plugins.views()
        ids = {plugin.entry.id for plugin in plugins}
        return {
            "device": self._device(core, app.status.get()),
            "context": surroundings,
            "language": context.language_of(core),
            "slideshow": self._slideshow(core, plugins),
            "layout": {
                "bar_side": core["bar_side"],
                "clock": "plain",
                "main": view.main_view(core, ids),
            },
            "plugins": [plugin_entry(plugin, surroundings) for plugin in plugins],
            "pairing": self._pairing(),
        }

    def _pairing(self) -> dict[str, Any]:
        """Return `pairing` as the display gets it: its code, its link and the paired devices."""
        pairing = self._app.pairing
        shown = pairing.codes.shown()
        return {
            "code": shown.code if shown else None,
            "expires": shown.expires if shown else None,
            "remaining_ms": shown.remaining_ms if shown else None,
            "link": pairing.links.is_open(),
            "devices": pairing.devices.listed(),
        }

    def current(self, display: bool = False) -> dict[str, Any]:
        """Return the whole state. The revision has risen if anything changed since last time.

        `display`: the state is for the display on the device. Everyone else gets no data of
        plugins that make a secret visible (`local_only`) and no `pairing`. The revision is
        the same for all.
        """
        with self._lock:
            looked_at = time.monotonic()  # before: a touch while building counts as later
            content = self._content()
            lasting = [_lasting(content), self._clock_sets]
            digest = hashlib.sha256(
                json.dumps(lasting, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            if digest != self._digest:
                self._digest = digest
                self._revision += 1
            revision = self._revision
            self._looked_at = looked_at
        if not display:
            content["plugins"] = [_without_local_data(entry) for entry in content["plugins"]]
            content["pairing"] = None
        now = time.time()
        clock = {"now": int(now), "zone": time_zone(), "offset_s": time.localtime(now).tm_gmtoff}
        return {"api": API_VERSION, "revision": revision, "time": clock, **content}

    def unchanged(self, since: str) -> bool:
        """Tell, without building the state, that `since` is the revision still.

        False also where it cannot be told so cheaply: the last look is older than `FRESH_S`,
        or something was announced since. Then `current` decides.
        """
        with self._lock:
            looked_at = self._looked_at
            if looked_at is None or self._touched_at >= looked_at:
                return False
            return time.monotonic() - looked_at < FRESH_S and since == str(self._revision)

    def clock_was_set(self) -> None:
        """The clock was set by hand: the revision rises although nothing else changed.

        `time` is no part of the revision (it would rise with every second). A surface that
        asks with `?since=` after setting the clock would get 304 and go on showing the old
        time. This way it gets the state with the new one.
        """
        with self._lock:
            self._clock_sets += 1
        self.touch()

    def touch(self) -> None:
        """From any thread: something may have changed. Listeners are told soon."""
        self._touched_at = time.monotonic()
        self._pending.set()

    def watch(self) -> None:
        """Tell the event stream about new revisions, forever (background work).

        Looks at once after `touch`, otherwise every few seconds, and only while someone
        listens: without listeners nothing is computed.
        """
        hub = self._app.events
        told = self._revision
        while True:
            self._pending.wait(WATCH_INTERVAL_S)
            self._pending.clear()
            if not hub.listeners:
                continue
            revision = self.current()["revision"]
            if revision != told:
                told = revision
                hub.publish(f'event: state\ndata: {{"revision": {revision}}}\n\n')

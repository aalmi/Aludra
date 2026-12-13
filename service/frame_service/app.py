"""The service as a whole: builds the parts, connects them and runs them.

Each part knows only what it is handed here. The API layer reaches everything through the
`App` object of its request.
"""

from __future__ import annotations

import signal
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import context, data_area, journal, legacy_import
from .api_v2 import routes as routes_v2
from .api_v2.state import StateBuilder
from .device import load_device
from .pairing.callers import Pairing
from .paths import Paths
from .photos.places import Pace, PlaceNames
from .photos.store import PhotoStore
from .plugins.manager import PluginManager
from .plugins.photo_access import PhotoAccess
from .presence import Presence
from .secret_store import SecretStore
from .server import remote_page
from .server.events import EventHub
from .server.http import Server
from .settings import SettingsStore, defaults
from .supervisor import Supervisor
from .system import boot_record
from .system.battery import SHUTDOWN, BatteryWatch, Reading, read_supplies
from .system.boot_record import BootRecord
from .system.clock import Clock
from .system.clock_stamp import ClockStamp
from .system.clocks import Clocks
from .system.commands import SystemManager
from .system.diagnosis import DiagnosisReport
from .system.display_unit import DisplayUnit
from .system.effects import SettingsEffects
from .system.network import Network
from .system.power import Power
from .system.screen import Screen
from .system.start_duration import StartDuration
from .system.status import StatusReader, read_battery
from .system.time_zone import TimeZone
from .system.update_actions import UpdateActions
from .system.update_status import UpdateStatus
from .system.update_switch import UpdateSwitch
from .system.watchdog import Watchdog
from .system.wifi import Wifi, reconnect_soon
from .write_window import WriteWindow, window_needed

NETWORK_BACK_SPACING_S = 600
FSTAB = Path("/etc/fstab")


class App:
    """All parts of the running service."""

    def __init__(self, paths: Paths) -> None:
        """Build and connect the parts. Nothing runs until `start`.

        Before anything is read, settings left in their old place are moved onto the data
        area, and what a device of the first version holds is imported.
        """
        self.paths = paths
        self.device = load_device(paths.devices)
        self.window = WriteWindow(not paths.test and window_needed(FSTAB, paths.data))
        try:
            self._build()
        except BaseException:
            # Stopped (SIGTERM raises SystemExit) or failed half built: nobody else has the
            # window yet, and the system must not stay writable.
            self.window.close_now()
            raise

    def _build(self) -> None:
        paths = self.paths
        moved = data_area.run_at_start(paths, self.window)
        self._imported = bool(legacy_import.run_at_start(paths, self.window) or moved)
        self.settings = SettingsStore(
            paths.settings_file, self.window, defaults(self.device.display.default_rotation)
        )
        self.secrets = SecretStore(paths.secrets_file, self.window)
        self.manager = SystemManager(paths.test)
        self.supervisor = Supervisor()
        self._build_system()
        self.places = self._build_places()
        self.photos = PhotoStore(paths, self.device.photos, self.window, self.places)
        self.remote = remote_page.RemotePage(paths.remote, paths.fonts)
        self.status = StatusReader(
            wifi=self.wifi,
            clock=self.clock,
            screen=self.screen,
            battery_pattern=self.device.battery,
            card=paths.card,
            test=paths.test,
            free_bytes=self.photos.free_bytes,
        )
        self.plugins = PluginManager(paths, self.settings, self.secrets, self.context, self.window)
        self.events = EventHub(b": ready\n\n")
        self.pairing = Pairing(
            paths.display_token_file, paths.display_group, paths.paired_devices_file, self.window
        )
        self.state = StateBuilder(self)
        self._network_back_at = 0.0
        self._following = threading.Lock()  # one reaction to changed settings at a time
        self._connect()

    def _build_system(self) -> None:
        paths, device = self.paths, self.device
        clocks = None if paths.test else Clocks(device.performance)
        self.screen = Screen(device.display, self.settings, clocks)
        self.display = DisplayUnit(self.manager)
        self.time_zone = TimeZone(paths.test, self.window)
        self.effects = SettingsEffects(self.screen, self.time_zone)
        self.power = Power(self.manager, device.power_button)
        self.battery = BatteryWatch(device.battery, self._battery_empty)
        self.diagnosis = DiagnosisReport(self.power.write_diagnosis)
        self.clock = Clock(paths.test, device.hardware_clock)
        self.clock_stamp = ClockStamp(paths.clock_stamp, self.window, self.clock.synchronised)
        self.wifi = Wifi(paths.wpa_sockets, paths.run, paths.card, self.secrets, paths.test)
        self.network = Network(paths.test)
        self.presence = Presence(self.screen.dark)
        self.boot_record = BootRecord(
            paths.data, self.window, lambda: read_battery(self.device.battery)
        )
        self.start_duration = StartDuration(paths.data, self.window)
        self.update_switch = UpdateSwitch(
            paths.data,
            self.settings.core,
            lambda: read_supplies(device.battery),
            self.screen.woken,
            self._restart_for_update,
            paths.update_switch,
        )
        self.updates = UpdateStatus(
            paths.data, paths.own_run, paths.system_version, paths.update_switch
        )
        self.update_actions = UpdateActions(
            self.updates,
            self.manager,
            lambda: read_supplies(device.battery),
            self.update_switch.switch,
        )

    def _build_places(self) -> PlaceNames:
        paths, limits = self.paths, self.paths.limits
        pace = Pace(limits.place_spacing_s, limits.places_per_day, limits.retry_base_s)
        source = paths.sources.reverse_geocoding
        stores = (paths.place_names_file, paths.place_requests_file)
        return PlaceNames(*stores, self.window, source, pace, self._locale)

    def _connect(self) -> None:
        """Tell every part whom to inform when something changes."""
        self.network.on_online = self._network_back
        self.places.online = self.plugins.online = self.network.online
        self.places.wanted_changed = self.state.touch
        self.plugins.changed = self.state.touch
        self.pairing.codes.changed = self.state.touch
        self.pairing.links.changed = self.state.touch
        self.photo_access = self.plugins.access = PhotoAccess(self.photos, self.presence)
        self.photos.changed = self.plugins.reconsider
        self.photos.library.subscribe(self._card_read)
        self.presence.changed = self.plugins.reconsider
        self.plugins.live_left = self.presence.live_seconds_left
        self.diagnosis.changed = self.state.touch
        self.battery.changed = self._battery_changed
        self.settings.subscribe(self._settings_changed)
        self.secrets.subscribe(lambda _old, _new: self.state.touch())
        self._apply_place_names(self.settings.core())

    def _settings_changed(self, old: dict[str, Any], new: dict[str, Any]) -> None:
        """Act on changed settings (called after each change, outside the lock of the store).

        The listeners of two changes at the same moment may run in either order, so `new`
        may be older than what is stored by now: what is applied is read afresh, under a lock
        of its own, and the last reaction applies the last change.
        """
        if new["core"] == old["core"]:
            self.state.touch()
            return
        with self._following:
            current = self.settings.core()
            self.effects.apply(self.settings.core_of(old), current)
            self._apply_place_names(current)
        self.plugins.reconsider()  # the context of the plugins may have changed
        self.state.touch()

    def _card_read(self) -> None:
        try:
            legacy_import.finish_card(self.paths, self.photos.library, self.window)
        except OSError as error:
            # Tried again when the card is read next. Until then its photos are shrunk anew.
            journal.note("import of the first version: copies of the card", error)

    def _apply_place_names(self, core: dict[str, Any]) -> None:
        """Tell the place names what the user chose: looked up or not, and at which service."""
        chosen = context.place_names_of(core)
        self.places.enabled, self.places.service = chosen["enabled"], chosen["service"]

    def context(self) -> dict[str, Any]:
        """Return place, country, language and night rest of the frame."""
        return context.context_of(self.settings.core())

    def _locale(self) -> tuple[str, str]:
        core = self.settings.core()
        return core["language"], core["country"].lower()

    def _network_back(self) -> None:
        """The network is there (again): fetch now what waited for it or failed without it.

        At most every ten minutes: a shaky Wi-Fi must not cause a flood of requests.
        """
        now = time.monotonic()
        if self._network_back_at and now - self._network_back_at < NETWORK_BACK_SPACING_S:
            return
        self._network_back_at = now
        self.places.resume()
        self.plugins.network_restored()

    def _short_press(self) -> None:
        """A short press on the power button switches the screen off, or on again."""
        self.screen.toggle()
        self.state.touch()

    def _long_press(self) -> None:
        """Holding the power button lets the surface ask whether to switch off."""
        if not self.display.responsive():
            self.boot_record.note_end(boot_record.SHUTDOWN_POWER_BUTTON)
            self.power.shutdown_now()  # no surface answers: switch off directly
            return
        self.boot_record.note_power_question()
        self.screen.switch_on()  # also from the night rest or switched off: the question shows
        self.state.touch()
        self.events.publish("event: shutdown\ndata: {}\n\n")

    def restart(self) -> None:
        """Restart the device as a surface asks. How this run ends is recorded first."""
        self.boot_record.note_end(boot_record.RESTART_SETTINGS)
        self.power.restart()

    def _restart_for_update(self) -> None:
        """Restart into the system an update wrote (update_switch.py). Recorded as such."""
        self.boot_record.note_end(boot_record.RESTART_UPDATE)
        self.power.restart()

    def shutdown(self) -> None:
        """Switch the device off as a surface asks. How this run ends is recorded first."""
        self.boot_record.note_shutdown()
        self.power.shutdown()

    def reconnect_after_import(self) -> None:
        """Let the Wi-Fi start again if this start moved or imported the credentials.

        The Wi-Fi unit starts beside the service. It has looked for the credentials before
        the move or the import put them where it reads them, found none and runs without a
        network.
        """
        if self._imported and self.secrets.wifi_networks():
            reconnect_soon(self.manager)

    def _battery_changed(self) -> None:
        """Another battery warning: the surfaces are told. An announced shutdown is noted."""
        if self.battery.warning() == SHUTDOWN:
            self.boot_record.note_battery_low()  # should the battery give out first
        self.state.touch()

    def _battery_empty(self, reading: Reading) -> None:
        """The battery is almost empty and nothing charges it: switch off cleanly."""
        journal.log(f"battery almost empty, switching off: {reading}")
        self.boot_record.note_battery_shutdown()
        self.power.shutdown_now()

    def start(self) -> None:
        """Prepare the device and start the background work."""
        self.boot_record.record_start()
        # A device of an older version (migrated) may still have settings.json readable for all.
        self.settings.close_mode()
        self.time_zone.apply(self.settings.core()["time_zone"])  # writes only if it differs
        self.reconnect_after_import()
        self.wifi.restore_networks()
        self.screen.set_brightness(self.settings.core()["brightness"])
        try:
            self.photos.tidy_up()
        except OSError as error:
            journal.note("tidy up at start", error)
        work = {
            "night watch": self.screen.watch_night,
            "card preparation": self.photos.prepare_card,
            "display watchdog": self.display.watch,
            "place names": self.places.run,
            "battery watch": self.battery.watch,
            "power button": lambda: self.power.watch_button(self._short_press, self._long_press),
            "state watch": self.state.watch,
            "network watch": self.network.watch,
            "clock stamp": self.clock_stamp.watch,
            "update switch": self.update_switch.watch,
            "update card": lambda: self.update_actions.watch_card(
                self.paths.card, self.state.touch
            ),
            "service watchdog": Watchdog(self.paths.port, self.state.current).watch,
        }
        for name, loop in work.items():
            self.supervisor.start(name, loop)
        self.plugins.start(self.supervisor)

    def serve(self) -> None:
        """Answer requests until the process is stopped."""
        routes = [*remote_page.ROUTES, *routes_v2.ROUTES]
        Server(("", self.paths.port), self, routes).serve_forever()


def _stop_once() -> Callable[[int, object], None]:
    """Return the handler of the stop: only the first signal ends the service.

    A repeated one (systemd, a second `kill`) must not interrupt the tidying up that the first
    one started: it would skip what is still to be closed, the write window among it.
    """
    received = False

    def stop(_number: int, _frame: object) -> None:
        nonlocal received
        if received:
            return
        received = True
        raise SystemExit(0)

    return stop


def main() -> None:
    """Start the service with the configuration of the environment. Tidy up when stopped."""
    # systemd stops the service with SIGTERM, also when the device switches off or restarts.
    # Set before anything is built or started: a stop in the first seconds (a restart right
    # after the start, a quick switch-off) has to end through `finally` like any other, or the
    # run would count as ended unexpectedly and the write window would stay open. While the
    # parts are still being built no run has begun, and `App` closes the window itself.
    signal.signal(signal.SIGTERM, _stop_once())
    app = App(Paths.from_environment())
    try:
        app.start()
        app.serve()
    except SystemExit:
        app.boot_record.note_stopped()  # raised by the stop handler alone: stopped from outside
        raise
    finally:
        app.plugins.stop()
        app.places.close()
        app.window.close_now()

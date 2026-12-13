"""Where the service finds its files, and the limits that tests may change.

On the device the paths are fixed. With `ALUDRA_TEST=<directory>` (development and tests)
everything lives below that directory and system commands are not run. The other `ALUDRA_*`
variables shorten limits or name other places for single things.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .photos.places import MAX_PER_DAY, REQUEST_SPACING_S

PACKAGE = Path(__file__).resolve().parent
INSTALLATION = PACKAGE.parents[1]
MEBIBYTE = 1024 * 1024
SHARED = Path("/usr/local/share/aludra")
# Where the device keeps things. Each place is named here and nowhere else in the package.
# Everything that changes at runtime and has to outlive a restart lies on the data area: a
# later system image can then be read-only and be replaced as a whole (docs/updates.md).
DATA = Path("/srv/aludra")
CONFIGURATION = DATA / "configuration"  # settings.json and secrets.json, root only
# Where /etc/localtime and /etc/timezone of a sealed system point (system/time_zone.py)
ZONE_FOLDER = DATA / "time-zone"
# Where settings and secrets lay until the data area held them. Moved once (data_area.py).
OLD_CONFIGURATION = Path("/etc/aludra")
# The program that switches to a written update: only the sealed system has it (two slots)
UPDATE_SWITCH = Path("/usr/local/sbin/aludra-update-switch")
CARD = Path("/media/card")  # where the photo card (or the stick) is mounted
OWN_RUN = "aludra"  # the folder of the device in /run, shared with its scripts
# Where any program of the device may leave sockets or shared memory (systemd, D-Bus, the
# resolver): covered for data parts like the files of the device (`hidden_from_plugins`).
# Places of every Linux that a data part must neither read nor fill: sockets, shared memory,
# message queues, and the temporary files of the system (/var is a tmpfs on the device).
SHARED_RUNTIME = (Path("/run"), Path("/dev/shm"), Path("/dev/mqueue"), Path("/var/tmp"))  # noqa: S108
PLUGIN_SLICE = "aludra-plugins.slice"  # rootfs/etc/systemd/system
CONVERTER_SLICE = "aludra-convert.slice"  # rootfs/etc/systemd/system
# What the image converter is kept from besides what a data part is: it needs the programs and
# libraries of the system and nothing else, not even `/proc` (the processes of the device).
ONLY_HIDDEN_FROM_CONVERTER = tuple(
    Path(name) for name in ("/proc", "/var", "/home", "/root", "/boot", "/mnt", "/media", "/srv")
)
DISPLAY_GROUP = "aludra"  # the group of the user the display runs as (aludra-display.service)


@dataclass(frozen=True)
class Limits:
    """Sizes and durations that tests shorten through ALUDRA_* variables."""

    cache_max_bytes: int
    free_min_bytes: int
    retry_base_s: float
    place_spacing_s: float
    places_per_day: int
    upload_max_bytes: int = 80 * MEBIBYTE
    json_max_bytes: int = 200_000


def _limits(environment: Mapping[str, str]) -> Limits:
    return Limits(
        cache_max_bytes=int(environment.get("ALUDRA_CACHE_MAX", str(3 * 1024**3))),
        free_min_bytes=int(environment.get("ALUDRA_FREE_MIN", str(500 * MEBIBYTE))),
        retry_base_s=float(environment.get("ALUDRA_RETRY_BASE", "20")),
        place_spacing_s=float(environment.get("ALUDRA_PLACE_SPACING", str(REQUEST_SPACING_S))),
        places_per_day=int(environment.get("ALUDRA_PLACES_PER_DAY", str(MAX_PER_DAY))),
        upload_max_bytes=int(environment.get("ALUDRA_UPLOAD_MAX", str(80 * MEBIBYTE))),
    )


@dataclass(frozen=True)
class Sources:
    """Addresses of the network sources the core itself asks (plugins have their own)."""

    reverse_geocoding: str
    place_search: str


@dataclass(frozen=True)
class Paths:
    """Every location the service reads or writes."""

    test: bool
    configuration: Path
    old_configuration: Path
    card: Path
    run: Path
    data: Path
    temporary: Path
    shared: Path
    remote: Path
    fonts: Path
    port: int
    wpa_sockets: Path
    builtin_plugins: Path
    devices: Path
    about: Path
    update_switch: Path
    limits: Limits
    sources: Sources

    @classmethod
    def from_environment(cls) -> Paths:
        """Read ALUDRA_TEST and the other ALUDRA_* variables once, at start."""
        environment = os.environ
        root = environment.get("ALUDRA_TEST")
        base = Path(root) if root else None
        limits = _limits(environment)
        sources = Sources(
            reverse_geocoding=environment.get(
                "ALUDRA_NOMINATIM", "https://nominatim.openstreetmap.org/reverse"
            ),
            place_search=environment.get(
                "ALUDRA_GEOCODING", "https://geocoding-api.open-meteo.com/v1/search"
            ),
        )
        shared = base / "share" if base else SHARED
        data = base / "data" if base else DATA
        return cls(
            test=base is not None,
            configuration=data / CONFIGURATION.relative_to(DATA),
            old_configuration=base / "etc" if base else OLD_CONFIGURATION,
            card=base / "card" if base else CARD,
            run=base / "run" if base else Path("/run"),
            data=data,
            temporary=base / "run" if base else Path("/tmp"),  # noqa: S108 - the device's RAM disk
            shared=shared,
            remote=Path(environment.get("ALUDRA_REMOTE", str(INSTALLATION / "remote" / "page"))),
            fonts=Path(environment.get("ALUDRA_FONTS", str(shared / "fonts"))),
            port=int(environment.get("ALUDRA_PORT", "80")),
            wpa_sockets=Path(environment.get("ALUDRA_WPA", "/run/wpa_supplicant")),
            builtin_plugins=Path(environment.get("ALUDRA_PLUGINS", str(INSTALLATION / "plugins"))),
            devices=PACKAGE.parent / "devices",
            about=PACKAGE / "about",
            update_switch=base / "sbin" / UPDATE_SWITCH.name if base else UPDATE_SWITCH,
            limits=limits,
            sources=sources,
        )

    @property
    def settings_file(self) -> Path:
        """What the user chose: core settings, plugins, their order (`settings.py`)."""
        return self.configuration / "settings.json"

    @property
    def secrets_file(self) -> Path:
        """Wi-Fi credentials and the secret settings of plugins. Root only (`secret_store.py`)."""
        return self.configuration / "secrets.json"

    @property
    def card_version_file(self) -> Path:
        """Changes whenever the card is mounted or removed (written by the mount script)."""
        return self.run / OWN_RUN / "card.version"

    @property
    def build_stamp(self) -> Path:
        """Build date of the system, written by the image build."""
        return self.shared / "version"

    @property
    def system_version(self) -> Path:
        """Version of the system as a release build names it (`SYSTEM_VERSION`), sealed only."""
        return self.shared / "system-version"

    @property
    def own_run(self) -> Path:
        """The folder of the device in /run, shared with its scripts."""
        return self.run / OWN_RUN

    @property
    def internal_photos(self) -> Path:
        """Uploaded photos, already shrunk."""
        return self.data / "photos"

    @property
    def thumbnails(self) -> Path:
        """Thumbnails of the uploaded photos."""
        return self.data / "thumbs"

    @property
    def image_cache(self) -> Path:
        """Shrunk copies of the photos on the card."""
        return self.data / "cache"

    @property
    def incoming(self) -> Path:
        """Uploads in progress (not in memory: the RAM disk holds 128 MB only)."""
        return self.data / "incoming"

    @property
    def metadata(self) -> Path:
        """Capture data of uploaded photos (shrinking would lose them)."""
        return self.data / "meta"

    @property
    def place_names_file(self) -> Path:
        """Place names per region, so that every region is asked only once."""
        return self.data / "place-names.json"

    @property
    def place_requests_file(self) -> Path:
        """How many requests for place names went out today."""
        return self.data / "place-requests.json"

    @property
    def user_plugins(self) -> Path:
        """Plugins the user added. They survive updates."""
        return self.data / "plugins"

    @property
    def plugin_files(self) -> Path:
        """Files stored by data parts. In memory, gone after a restart like the data itself."""
        return self.run / OWN_RUN / "plugin-files"

    @property
    def display_token_file(self) -> Path:
        """The token of the display (`pairing/display_token.py`). In memory, for it alone."""
        return self.run / OWN_RUN / "display-token"

    @property
    def display_group(self) -> str | None:
        """The group that may read the token of the display, None in test mode."""
        return None if self.test else DISPLAY_GROUP

    @property
    def paired_devices_file(self) -> Path:
        """The paired phones and computers, their tokens hashed (`pairing/devices.py`)."""
        return self.data / "paired-devices.json"

    @property
    def hidden_from_plugins(self) -> tuple[Path, ...]:
        """What a confined data part does not see: settings, photos, card, runtime files, /tmp.

        The files of all plugins lie below two of them. The plugin's own are bound back. All of
        `/run`, `/dev/shm`, `/dev/mqueue` and `/var/tmp` are covered too: the sockets of systemd
        and D-Bus lie there, open to every user, and the resolver would carry names past the
        broker. The old place of the settings as well, should anything be left there.
        """
        own = (self.configuration, self.data, self.card, self.run / OWN_RUN, self.temporary)
        return (*own, self.old_configuration, *SHARED_RUNTIME)

    @property
    def hidden_from_converter(self) -> tuple[Path, ...]:
        """What the confined image converter does not see: all a data part does not, and more.

        It gets its picture and its output as open files and needs no directory of its own.
        """
        return (*self.hidden_from_plugins, *ONLY_HIDDEN_FROM_CONVERTER)

    @property
    def converter_slice(self) -> str | None:
        """The slice of systemd that runs of the image converter go to, None in test mode."""
        return None if self.test else CONVERTER_SLICE

    @property
    def plugin_slice(self) -> str | None:
        """The slice of systemd that runs of data parts go to, None in test mode."""
        return None if self.test else PLUGIN_SLICE

    @property
    def clock_stamp(self) -> Path:
        """A time the clock has reached. It starts no earlier (`system/clock_stamp.py`)."""
        return self.data / "clock"

    @property
    def plugin_kept(self) -> Path:
        """What data parts keep across restarts: one small file per plugin, written seldom."""
        return self.data / "plugin-kept"

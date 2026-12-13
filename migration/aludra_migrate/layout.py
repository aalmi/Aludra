"""The names of the old and of the new state, and where the migration keeps its own things.

The old state is a device that runs the software from before the first rename:
units `fotorahmen-*`, data in `/etc/fotorahmen` and `/srv/fotorahmen`, host name
`fotorahmen`. The new state is what an Aludra image of today holds. Every path
is a path on the device.
"""

from __future__ import annotations

OLD_HOST, NEW_HOST = "fotorahmen", "aludra"
SYSTEM_UNITS = "/etc/systemd/system"

# An old unit and the unit that does its work in the new state. The browser kiosk of the
# first version is followed by the native display.
UNIT_SUCCESSORS = {
    "fotorahmen-web.service": "aludra.service",
    "fotorahmen-display.service": "aludra-display.service",
    "fotorahmen-kiosk.service": "aludra-display.service",
    "fotorahmen-fotos.service": "aludra-card.service",
    "fotorahmen-wlan.service": "aludra-wifi.service",
    "fotorahmen.service": "aludra-install.service",
    "fotorahmen-diagnose.service": "aludra-diagnosis.service",
    "fotorahmen-usbnetz.service": "aludra-usb-network.service",
    "ssh-hostkeys.service": "aludra-ssh-host-keys.service",
}
# Units of the new state whose work no old unit did. They are enabled in any case. The two
# mounts keep programs out of the data, a rollback disables them with the rest.
# The two logo units put the logo on the screen before and after the display.
# aludra-data.service moves the settings the migration puts into /etc/aludra onto the data
# area of the new state before the new service reads them (frame_service/data_area.py).
NEW_ONLY_UNITS = (
    "etc-aludra.mount",
    "aludra-boot-logo.service",
    "aludra-clocks.service",
    "aludra-data.service",
    "aludra-shutdown-logo.service",
    "srv-aludra.mount",
)
NEW_UNITS = tuple(sorted({*UNIT_SUCCESSORS.values(), *NEW_ONLY_UNITS}))
# A migrated device is installed already, like a copy made by aludra-install: the installer
# is not enabled (a card with the trigger would wipe the device), and a drop-in resets the
# display's conditions, so that such a card does not keep the display from starting either. The
# drop-in comes with the switch and goes with a rollback (switch.keep_installed).
NOT_ENABLED = ("aludra-install.service",)
INSTALLED_DROP_IN = SYSTEM_UNITS + "/aludra-display.service.d/installed.conf"
INSTALLED_DROP_IN_TEXT = (
    "# Written by aludra-migrate: the migrated system has no installer to wait for.\n"
    "[Unit]\nConditionPathExists=\n"
)
OLD_SERVICE, NEW_SERVICE = "fotorahmen-web.service", "aludra.service"
# What runs the photo frame. Stopped while the migration works, so that nothing writes the data
# and the service does not close the write-protected system in the middle of the work.
OLD_RUNNING = ("fotorahmen-display.service", "fotorahmen-kiosk.service", OLD_SERVICE)
NEW_RUNNING = ("aludra-display.service", NEW_SERVICE)

OLD_CONFIGURATION, NEW_CONFIGURATION = "/etc/fotorahmen", "/etc/aludra"
OLD_DATA, NEW_DATA = "/srv/fotorahmen", "/srv/aludra"
OLD_CARD, NEW_CARD = "/fotos", "/media/card"
OLD_PROGRAM, NEW_PROGRAM = "/usr/local/lib/fotorahmen", "/usr/local/lib/aludra"
NEW_SERVICE_PACKAGE = NEW_PROGRAM + "/service"
NEW_PLUGINS = NEW_PROGRAM + "/plugins"
# The two data trees: (old, new).
DATA_TREES = ((OLD_CONFIGURATION, NEW_CONFIGURATION), (OLD_DATA, NEW_DATA))
# Directories of the bundle that are installed whole: nothing of the old state uses them.
PROGRAM_TREES = (NEW_PROGRAM, "/usr/local/share/aludra")
# Below /etc the bundle's unit files are installed before the switch (they do nothing until
# enabled). Every other file there is read by a program of the old state as well (drop-ins of
# systemd, sshd, apt, udev rules, networks) and therefore changes with the switch.
EARLY_IN_ETC = SYSTEM_UNITS + "/"

# Old users and the users that take their place. The old ones go at the cleanup.
USER_SUCCESSORS = {
    "rahmen": "aludra",
    "fotorahmen-plugin": "aludra-plugin",
    "fotorahmen-convert": "aludra-convert",
}
SYSTEM_USER = ("--system", "--user-group", "--no-create-home", "--shell", "/usr/sbin/nologin")
# The options of build/build.sh for each new user (the display needs the graphics and touch).
NEW_USERS = {
    "aludra": ("--home-dir", "/nonexistent", "--groups", "video,input,render"),
    "aludra-plugin": (),
    "aludra-convert": (),
}
OLD_HOME = "/home/rahmen"

# Configuration files of the old state that the new one does without. They leave with the
# switch and come back with a rollback. Patterns as for glob, below the root.
OLD_SWITCHED = (
    "/etc/systemd/*.conf.d/fotorahmen.conf",
    "/etc/ssh/sshd_config.d/fotorahmen.conf",
    "/etc/apt/apt.conf.d/99fotorahmen",
    "/etc/initramfs-tools/conf.d/fotorahmen",
    "/etc/systemd/network/20-wlan.network",
    "/etc/systemd/network/30-kabel.network",
    "/etc/udev/rules.d/90-fotorahmen.rules",
)
# What the cleanup removes besides the data, the users and the switched files.
OLD_LEFTOVERS = (
    "/etc/systemd/system/fotorahmen*.service",
    "/etc/systemd/system/fotorahmen*.service.d",
    "/etc/systemd/system/ssh-hostkeys.service",
    "/usr/local/bin/fotorahmen-*",
    OLD_PROGRAM,
    "/usr/local/share/fotorahmen",
    "/etc/pam.d/cage",  # the login of the browser kiosk of the first version
)
BACKUPS = "/root/sicherung-*"  # copies the owner made by hand, removed only when asked

# The migration's own things.
STATE = "/etc/aludra-migration"
STARTED = STATE + "/started"  # prepare has begun: new directories may exist
RECORD = STATE + "/prepared.json"  # prepare is complete, what the old state was
INTENT = STATE + "/intent"  # "new" or "old": a switch towards that state has begun
CLEANING = STATE + "/cleanup-started"  # from here on there is no way back
SWITCHED = STATE + "/switched"  # old/<path> and new/<path> of the switched files
PLACED = STATE + "/placed"  # the single files prepare put in place, one path per line
INSTALLED_TOOL = "/usr/local/sbin/aludra-migrate"
RESUME_UNIT = "aludra-migration-resume.service"
RESUME_WANTED_BY = "sysinit.target"
LOCK = "/run/aludra-migration.lock"
STAGING, ASIDE = ".migration-new", ".migration-old"  # suffixes of directories being swapped

# Runs before anything that sysinit.target holds up, that is before every service of the old
# and of the new state. Not before the data mounts of the new state (local-fs.target, which
# this unit waits for) and the start logo (sysinit.target as well, in no order to this unit):
# in this one start they may still be those of the state being left. Without an intent it is
# skipped. With one it finishes the switch and restarts the device, which then boots completely
# old or completely new.
#
# The time limit: a oneshot unit has none by itself, and everything waits behind this one, so
# a hanging mount or disk would leave a device without display, Wi-Fi and SSH. The switch
# takes a few seconds (links and a handful of small files). Five minutes cannot cut a healthy
# one. Cut anywhere, it is safe to repeat: every step is atomic, the intent stays until the
# last one, and the next start finishes it (tests/system/test_migration_cut_switch.py).
RESUME_TIMEOUT_S = 300
RESUME_UNIT_TEXT = f"""\
# Written by the migration of an existing device (docs/updates.md), removed by its cleanup.
[Unit]
Description=Aludra: finish an interrupted switch between the old and the new state
DefaultDependencies=no
After=local-fs.target
Before=sysinit.target shutdown.target
Conflicts=shutdown.target
ConditionPathExists={INTENT}

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -B {INSTALLED_TOOL} resume
TimeoutStartSec={RESUME_TIMEOUT_S}
StandardOutput=journal+console
StandardError=journal+console

[Install]
WantedBy={RESUME_WANTED_BY}
"""

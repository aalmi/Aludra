"""Imitated devices for the migration: the old states A and V1 and a new one, below a test root.

The shapes are those of the versions (the units of A, main before the rename, as of 28 November
2026, and of V1 as of 26 November 2026, both in the private history only, the data layouts of
the import's samples). Every value is invented. Programs are stand-ins: what matters to
the migration is that the files are where the units say.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
from pathlib import Path

from migration.aludra_migrate import needs
from service.frame_service import legacy_import
from service.frame_service.write_window import WriteWindow
from service.tests import legacy_samples
from tests.lib.paths import ROOTFS

UNITS = "etc/systemd/system"
WANTS = UNITS + "/multi-user.target.wants"
OLD_BIN = "/usr/local/bin/fotorahmen-"
OLD_LIB = "/usr/local/lib/fotorahmen"


def _not_ours(wanted: int) -> int:
    """Return `wanted`, or the next id above it, that is no id of the user running the tests.

    The files of a test belong to that user. Where the user has the id of an old user (1000 in
    a container whose first user the tests run as), every file would count as one of the old
    user, and its copy would need a new owner, which only root may give.
    """
    ours = {os.getuid(), os.getgid(), *os.getgroups()}
    return next(candidate for candidate in range(wanted, wanted + 100) if candidate not in ours)


RAHMEN, PLUGIN, CONVERT = _not_ours(1000), _not_ours(998), _not_ours(997)
PASSWD = (
    "root:x:0:0:root:/root:/bin/bash",
    f"rahmen:x:{RAHMEN}:{RAHMEN}::/home/rahmen:/bin/sh",
    f"fotorahmen-plugin:x:{PLUGIN}:{PLUGIN}::/home/fotorahmen-plugin:/usr/sbin/nologin",
    f"fotorahmen-convert:x:{CONVERT}:{CONVERT}::/home/fotorahmen-convert:/usr/sbin/nologin",
)
GROUPS = ("root:x:0:", "video:x:44:rahmen", "input:x:105:rahmen", "render:x:106:rahmen")
OLD_GROUPS = (
    f"rahmen:x:{RAHMEN}:",
    f"fotorahmen-plugin:x:{PLUGIN}:",
    f"fotorahmen-convert:x:{CONVERT}:",
)
OLD_SWITCHED = {
    "etc/systemd/logind.conf.d/fotorahmen.conf": "[Login]\nHandlePowerKey=ignore\n",
    "etc/systemd/journald.conf.d/fotorahmen.conf": "[Journal]\nStorage=volatile\n",
    "etc/systemd/resolved.conf.d/fotorahmen.conf": "[Resolve]\nMulticastDNS=yes\n",
    "etc/ssh/sshd_config.d/fotorahmen.conf": "PasswordAuthentication no\n",
    "etc/systemd/network/10-usb.network": "[Match]\nName=usb*\n",
    "etc/systemd/network/20-wlan.network": "[Match]\nType=wlan\n",
    "etc/systemd/network/30-kabel.network": "[Match]\nType=ether\n",
    "etc/udev/rules.d/90-fotorahmen.rules": "# try-restart fotorahmen-fotos.service\n",
}
FSTAB = (
    "LABEL=FRINTERN  /             ext4   ro,noatime,errors=remount-ro  0 1\n"
    "tmpfs  /tmp          tmpfs  nosuid,nodev,size=128m  0 0\n"
    "tmpfs  /var          tmpfs  mode=0755,nosuid,nodev,size=96m  0 0\n"
    f"tmpfs  /home/rahmen  tmpfs  uid={RAHMEN},gid={RAHMEN},mode=0700,nosuid,nodev,size=96m  0 0\n"
)
HOSTS = "127.0.0.1 localhost\n127.0.1.1 {}\n"
FOREIGN_LINK = (WANTS + "/ssh.service", "/lib/systemd/system/ssh.service")


def write(root: Path, name: str, content: str = "x\n", mode: int = 0o644) -> Path:
    """Write a file below the root."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(mode)
    return path


def unit(service: str, extra: str = "") -> str:
    """Return the text of a unit with a [Service] section and the usual [Install]."""
    head = "[Unit]\nDescription=stand-in\n\n[Service]\n"
    return f"{head}{service}{extra}\n[Install]\nWantedBy=multi-user.target\n"


def old_units(kind: str) -> dict[str, str]:
    """Return the old unit files of a state: name -> text."""
    web = (
        "ExecStart=/usr/bin/python3 -m frame_service\nWorkingDirectory=" + OLD_LIB + "/service\n"
        if kind == "A"
        else "ExecStart=" + OLD_BIN + "web\n"
    )
    display = (
        f"User=rahmen\nExecStartPre=+{OLD_BIN}prepare-display\n"
        f"ExecStart={OLD_LIB}/display/fotorahmen-display\n"
    )
    return {
        "fotorahmen-web.service": unit(web),
        "fotorahmen-display.service": unit(display),
        "fotorahmen-kiosk.service": unit(f"User=rahmen\nExecStart={OLD_BIN}kiosk\n"),
        "fotorahmen-fotos.service": unit(f"ExecStart={OLD_BIN}fotos-mount\n"),
        "fotorahmen-wlan.service": unit(
            "ExecStart=/usr/bin/python3 -m frame_service.system.wifi_start\n"
            f"WorkingDirectory={OLD_LIB}/service\n"
            if kind == "A"
            else f"ExecStart={OLD_BIN}wlan\n"
        ),
        "fotorahmen.service": unit(f"ExecStart={OLD_BIN}installieren\n"),
        "fotorahmen-diagnose.service": unit(f"ExecStart={OLD_BIN}diagnose\n"),
        "fotorahmen-usbnetz.service": unit("ExecStart=-/sbin/modprobe g_ether\n"),
        "ssh-hostkeys.service": unit("ExecStart=/usr/bin/ssh-keygen -A\n"),
    }


def _system(root: Path, kind: str) -> None:
    """The units, scripts, program and settings of the system of an old state."""
    enabled = set(old_units(kind)) - {"fotorahmen-kiosk.service"}
    for name, text in old_units(kind).items():
        write(root, f"{UNITS}/{name}", text)
        if name in enabled:
            (root / WANTS).mkdir(parents=True, exist_ok=True)
            (root / WANTS / name).symlink_to(f"/{UNITS}/{name}")
    drop_in = "[Service]\nExecStart=\nExecStart=/usr/bin/python3 -m frame_service\n"
    write(root, f"{UNITS}/fotorahmen-web.service.d/new-service.conf", drop_in)
    (root / FOREIGN_LINK[0]).symlink_to(FOREIGN_LINK[1])
    for script in ("web", "kiosk", "wlan", "fotos-mount", "installieren", "diagnose"):
        write(root, f"{OLD_BIN.lstrip('/')}{script}", "#!/bin/sh\n", 0o755)
    write(root, f"{OLD_BIN.lstrip('/')}prepare-display", "#!/bin/sh\n", 0o755)
    write(root, f"{OLD_LIB.lstrip('/')}/service/frame_service/__init__.py")
    write(root, f"{OLD_LIB.lstrip('/')}/display/fotorahmen-display", "program\n", 0o755)
    write(root, "usr/local/share/fotorahmen/version", "2026-11-01\n")
    for name in needs.COMMANDS:  # the packages the new state needs are installed
        write(root, f"usr/bin/{name}", "#!/bin/sh\n", 0o755)
    for module in needs.QML_MODULES:
        write(root, f"{needs.QML_IMPORTS.lstrip('/')}/{module}/qmldir", "module\n")
    for name, content in OLD_SWITCHED.items():
        write(root, name, content)
    write(root, "etc/passwd", "\n".join(PASSWD if kind == "A" else PASSWD[:3]) + "\n")
    write(root, "etc/group", "\n".join((*GROUPS, *OLD_GROUPS)) + "\n")
    write(root, "etc/hostname", "fotorahmen\n")
    write(root, "etc/hosts", HOSTS.format("fotorahmen"))
    write(root, "etc/fstab", FSTAB)
    (root / "home/rahmen").mkdir(parents=True)
    write(root, "root/sicherung-2026-11-20/einstellungen.txt", "dauer=15\n")
    (root / "run/systemd/system").mkdir(parents=True)


def _data(root: Path, kind: str, scratch: Path) -> None:
    """The data of an old state: version 1 as the import's samples, A once imported."""
    legacy_samples.build(scratch, frame=True)
    if kind == "A":
        with contextlib.redirect_stdout(io.StringIO()):
            legacy_import.run(legacy_samples.paths_of(scratch), WriteWindow(False))
        (scratch / "data/starts.jsonl").write_text('{"previous_end": "first"}\n')
    for made, place in (("etc", "etc/fotorahmen"), ("data", "srv/fotorahmen"), ("card", "fotos")):
        shutil.move(str(scratch / made), str(root / place))


def old_device(root: Path, kind: str, scratch: Path) -> None:
    """Make `root` a device in the old state `kind` ("A" or "V1")."""
    _system(root, kind)
    _data(root, kind, scratch)


def new_device(root: Path) -> None:
    """Make `root` a device that an image of today set up: nothing to migrate."""
    for path in sorted((ROOTFS / UNITS).glob("*.service")):
        write(root, f"{UNITS}/{path.name}", path.read_text(encoding="utf-8"))
        if path.name != "aludra-ssh-host-keys.service":
            (root / WANTS).mkdir(parents=True, exist_ok=True)
            (root / WANTS / path.name).symlink_to(f"/{UNITS}/{path.name}")
    users = (
        "root:x:0:0:root:/root:/bin/bash",
        "aludra:x:999:999::/nonexistent:/usr/sbin/nologin",
    )
    write(root, "etc/passwd", "\n".join(users) + "\n")
    write(root, "etc/group", "\n".join((*GROUPS, "aludra:x:999:")) + "\n")
    write(root, "etc/hostname", "aludra\n")
    write(root, "etc/hosts", HOSTS.format("aludra"))
    write(root, "etc/aludra/settings.json", json.dumps({"core": {}, "plugins": {}, "order": []}))
    (root / "srv/aludra/photos").mkdir(parents=True)
    (root / "run/systemd/system").mkdir(parents=True)


def clone(source: Path, target: Path) -> None:
    """Make `target` a copy of the root `source` whose files are hard links to those of `source`.

    Cheap, and a test in itself: the migration and the stand-ins never change a file in
    place, so `source` stays as it was whatever happens to the copy.
    """
    target.mkdir()
    for path in sorted(source.rglob("*")):
        placed = target / path.relative_to(source)
        if path.is_symlink():
            placed.symlink_to(path.readlink())
        elif path.is_dir():
            placed.mkdir()
            placed.chmod(path.lstat().st_mode & 0o7777)
        else:
            os.link(path, placed)


def snapshot(root: Path) -> dict[str, tuple[str, bytes, int]]:
    """Return every entry below the root but /run: kind, content or link target, mode."""
    found = {}
    for path in sorted(root.rglob("*")):
        name = str(path.relative_to(root))
        if name.startswith("run/"):
            continue
        if path.is_symlink():
            found[name] = ("link", str(path.readlink()).encode(), 0)
        elif path.is_file():
            found[name] = ("file", path.read_bytes(), path.stat().st_mode)
        else:
            found[name] = ("folder", b"", path.stat().st_mode)
    return found

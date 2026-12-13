"""Running the migration against an imitated device, and starting that device in thought.

The tool runs in this process with the root of a temporary directory. The programs it starts
(systemctl, mount, useradd, ...) are stand-ins first on the PATH that note their call. The
stand-in python3 runs the real import and skips compiling. `Stop` interrupts the tool before
its n-th change, as a power cut or a kill would. `booted` looks at the root the way systemd
does when the device starts and says which state starts, or fails if it would be half of
each.
"""

from __future__ import annotations

import atexit
import configparser
import contextlib
import io
import os
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path
from unittest import mock

from build import migration_bundle
from migration.aludra_migrate import cli, layout
from migration.aludra_migrate.host import Host
from tests.lib import fixtures
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir
from tests.system import migration_device

# The stand-ins: each notes its call in $FAKE_LOG, then does what the line says.
FAKES = {
    "systemctl": """case "$1" in
is-active) [ "$2" = --quiet ] && shift; grep -qx "$2" "$FAKE_ACTIVE" ;;
stop) shift; for u; do grep -vx "$u" "$FAKE_ACTIVE" > "$FAKE_ACTIVE.n"
    mv "$FAKE_ACTIVE.n" "$FAKE_ACTIVE"
    if [ -n "${FAKE_STOP_FAILS:-}" ]; then exit 1; fi; done ;;  # the first stops, then it fails
start) shift; for u; do grep -qx "$u" "$FAKE_ACTIVE" || echo "$u" >> "$FAKE_ACTIVE"; done ;;
esac""",
    "useradd": """for name; do :; done
uid=$((900 + $(wc -l < "$FAKE_ROOT/etc/passwd")))
for table in passwd group; do
    cat "$FAKE_ROOT/etc/$table" > "$FAKE_ROOT/etc/$table.n"
done
echo "$name:x:$uid:$uid::/nonexistent:/usr/sbin/nologin" >> "$FAKE_ROOT/etc/passwd.n"
echo "$name:x:$uid:" >> "$FAKE_ROOT/etc/group.n"
for table in passwd group; do mv "$FAKE_ROOT/etc/$table.n" "$FAKE_ROOT/etc/$table"; done""",
    "userdel": """for table in passwd group; do
    grep -v "^$1:" "$FAKE_ROOT/etc/$table" > "$FAKE_ROOT/etc/$table.n"
    mv "$FAKE_ROOT/etc/$table.n" "$FAKE_ROOT/etc/$table"
done""",
    "groupdel": """grep -v "^$1:" "$FAKE_ROOT/etc/group" > "$FAKE_ROOT/etc/group.n"
mv "$FAKE_ROOT/etc/group.n" "$FAKE_ROOT/etc/group\"""",
    "python3": """case " $* " in *" compileall "*) exit 0 ;; esac
exec "$REAL_PYTHON" "$@\"""",
    # Prints what the test wrote as the answer of the loader (nothing: no library is missing).
    "ldd": 'if [ -f "$FAKE_LDD" ]; then cat "$FAKE_LDD"; fi',
    "mount": "",
    "umount": "",
    "hostnamectl": "",
}
_BUNDLE: list[Path] = []
EPOCH = 1_764_000_000


class Stop(BaseException):
    """The migration is cut off here (not an Exception: nothing in the tool may catch it)."""


def stand_in_project(project: Path) -> None:
    """Copy what the bundle is made of from this checkout. The display is a stand-in."""
    ignored = shutil.ignore_patterns("__pycache__", "copied_probe", "node_modules")
    for part in (
        "rootfs",
        "build",
        "migration",
        "plugins",
        "remote/page",
        "service/frame_service",
        "service/devices",
    ):
        shutil.copytree(REPO / part, project / part, ignore=ignored, symlinks=True)
    (project / "LICENSES").mkdir()
    for name in ("LICENSE", "NOTICE", "LICENSES/Unicode-3.0.txt", "LICENSES/BSD-2-Clause.txt"):
        shutil.copy(REPO / name, project / name)
    display = project / "display/dist/usr/local/lib/aludra/display"
    (display / "qml/app").mkdir(parents=True)
    (display / "aludra-display").write_text("stand-in for the display\n")
    (display / "aludra-display").chmod(0o755)
    (display / "qml/app/Main.qml").write_text("Window {}\n")


def bundle_folder() -> Path:
    """Return an unpacked bundle of this checkout (with a stand-in display), made once."""
    if _BUNDLE:
        return _BUNDLE[0]
    work = Path(tempfile.mkdtemp(prefix="aludra-bundle-", dir=fixtures.temp_root()))
    atexit.register(shutil.rmtree, work, ignore_errors=True)
    stand_in_project(work / "project")
    archive = migration_bundle.build(work / "project", work / "out", EPOCH)
    # The filter for data where Python has it (3.12, but not the 3.9 of macOS): no surprises.
    safely = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
    with tarfile.open(archive) as packed:
        packed.extractall(work / "unpacked", **safely)  # type: ignore[arg-type]  # noqa: S202
    _BUNDLE.append(work / "unpacked" / migration_bundle.NAME)
    return _BUNDLE[0]


class MigrationCase(CheckCase):
    """A device below a temporary root, the stand-ins and the tool."""

    def setUp(self) -> None:
        """Create the root, the stand-ins and the environment they read."""
        work = temp_dir(self)
        self.root = work / "root"
        self.root.mkdir()
        self.log = work / "calls"
        self.active = work / "active"
        self.ldd = work / "ldd"
        self.log.touch()
        self.active.write_text("fotorahmen-web.service\nfotorahmen-display.service\n")
        for name, body in FAKES.items():
            fake = work / "bin" / name
            fake.parent.mkdir(exist_ok=True)
            fake.write_text(f'#!/bin/sh\necho "{name} $*" >> "$FAKE_LOG"\n{body}\n')
            fake.chmod(0o755)
        variables = {
            "PATH": f"{work / 'bin'}:{os.environ['PATH']}",
            "FAKE_ROOT": str(self.root),
            "FAKE_LOG": str(self.log),
            "FAKE_ACTIVE": str(self.active),
            "FAKE_LDD": str(work / "ldd"),
            "REAL_PYTHON": sys.executable,
        }
        patch = mock.patch.dict(os.environ, variables)
        patch.start()
        self.addCleanup(patch.stop)
        self.scratch = work / "scratch"
        self.output = ""

    def old_device(self, kind: str = "A") -> None:
        """Make the root a device in an old state."""
        migration_device.old_device(self.root, kind, self.scratch)

    def migrate(
        self,
        step: str,
        *options: str,
        stop_at: int = 0,
        fail_at: int = 0,
        bundle: Path | None = None,
    ) -> int:
        """Run one step of the tool. Stop (or fail) before its n-th change. Return its status.

        `bundle`: an unpacked bundle other than the one of this checkout.
        """
        host = Host(self.root)
        changes: list[str] = []

        def before(description: str) -> None:
            changes.append(description)
            if len(changes) == stop_at:
                raise Stop(description)
            if len(changes) == fail_at:
                raise OSError(f"invented failure before: {description}")

        host.before_change = before
        folder = bundle or bundle_folder()
        argv = [step, "--root", str(self.root), "--bundle", str(folder), *options]
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                return cli.main(argv, host)
        finally:
            self.output = said.getvalue()
            self.changes = changes

    def calls(self) -> list[str]:
        """Return the calls the stand-ins noted, and forget them.

        Left out: the question to the loader (`ldd`), which only reads (needs.py).
        """
        noted = self.log.read_text().splitlines()
        self.log.write_text("")
        return [call for call in noted if not call.startswith("ldd ")]


def _effective(root: Path, name: str) -> dict[str, str]:
    """Return the [Service] keys of a unit with its drop-ins, the last value winning."""
    parser = configparser.RawConfigParser(strict=False, interpolation=None)
    parser.optionxform = str  # type: ignore[assignment,method-assign]
    folder = root / migration_device.UNITS
    drop_ins = sorted((folder / f"{name}.d").glob("*.conf"))
    parser.read([folder / name, *drop_ins], encoding="utf-8")
    return dict(parser["Service"]) if parser.has_section("Service") else {}


def unit_problems(root: Path, name: str, users: set[str]) -> list[str]:
    """Return what an enabled unit refers to and is not on the device."""
    service = _effective(root, name)
    named = [service.get(key, "") for key in ("ExecStart", "ExecStartPre", "WorkingDirectory")]
    programs = [value.split()[0].lstrip("+-") for value in named if value]
    system = {"/usr/bin/python3", "/sbin/modprobe", "/usr/bin/ssh-keygen", "/usr/bin/umount"}
    problems = [
        f"{name}: {path} is missing"
        for path in programs
        if path not in system and not (root / path.lstrip("/")).exists()
    ]
    user = service.get("User")
    if user and user not in users:
        problems.append(f"{name}: the user {user} is missing")
    return problems


def enabled_units(root: Path) -> list[str]:
    """Return the units enabled in some target, as systemd finds them at boot."""
    folder = root / migration_device.UNITS
    return sorted(link.name for wants in folder.glob("*.wants") for link in wants.iterdir())


def _brand(name: str) -> str:
    if name == layout.RESUME_UNIT:
        return ""
    if name.startswith("aludra"):
        return "new"
    return "old" if name.startswith(("fotorahmen", "ssh-hostkeys")) else ""


def booted(case: MigrationCase) -> str:
    """Start the imitated device in thought. Return "old" or "new", fail if it is half of each.

    First what systemd starts before anything else: the resume unit, if it is enabled and
    finds an intent (its condition). It finishes the switch and asks for a restart.
    """
    root = case.root
    resume = root / migration_device.UNITS / "sysinit.target.wants" / layout.RESUME_UNIT
    if resume.is_symlink() and (root / layout.INTENT.lstrip("/")).exists():
        case.check(
            "the resume unit is in place",
            (root / migration_device.UNITS / layout.RESUME_UNIT).is_file(),
        )
        case.check(
            "the interrupted switch is finished at boot", case.migrate("resume") == 0, case.output
        )
        case.check("... and the device restarts", "systemctl --no-block reboot" in case.calls())
    return _state_of(case)


def _state_of(case: MigrationCase) -> str:
    root = case.root
    units = [name for name in enabled_units(root) if _brand(name)]
    brands = {_brand(name) for name in units}
    case.check("one state is enabled, not parts of both", len(brands) == 1, units)
    state = brands.pop() if len(brands) == 1 else "half"
    users = {line.split(":")[0] for line in (root / "etc/passwd").read_text().splitlines()}
    problems = [problem for name in units for problem in unit_problems(root, name, users)]
    case.check("every enabled unit finds what it starts", problems == [], problems)
    host = "aludra" if state == "new" else "fotorahmen"
    named = ((root / "etc/hostname").read_text().strip(), (root / "etc/hosts").read_text())
    case.check(
        "the host name is the one of the state",
        named[0] == host and f"127.0.1.1 {host}" in named[1],
        named,
    )
    data = "etc/aludra/settings.json" if state == "new" else "etc/fotorahmen"
    case.check("the data of the state are there", (root / data).exists(), data)
    switched = {
        "new": "etc/systemd/network/20-wifi.network",
        "old": "etc/systemd/network/20-wlan.network",
    }
    present = {side: (root / path).exists() for side, path in switched.items()}
    case.check(
        "the files both states read are those of the state",
        present == {"new": state == "new", "old": state == "old"},
        present,
    )
    return state

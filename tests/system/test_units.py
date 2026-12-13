"""The systemd units of the device fit the scripts, the image build and the service."""

from __future__ import annotations

import configparser
import re
from pathlib import Path

from service.frame_service import paths
from service.frame_service.system import display_unit, start_logo
from tests.build.script_case import ScriptCase
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO, ROOTFS, SCRIPTS

UNITS = ROOTFS / "etc/systemd/system"
DISPLAY = "aludra-display.service"
SERVICE = "aludra.service"
PROGRAM = "/usr/local/lib/aludra/display/aludra-display"
# Programs of the system a unit starts directly. Everything else has to be in rootfs.
SYSTEM_PROGRAMS = (
    "/usr/bin/python3",
    "/usr/bin/umount",
    "/sbin/modprobe",
    "/usr/bin/ssh-keygen",
    "/usr/bin/systemctl",
)
REFERENCE = re.compile(r"aludra[a-z-]*\.service")
# What the two units of the logo may do: root, for the framebuffer and the console. Nothing else.
LOGO_HARDENING = {
    "ProtectSystem": "strict",
    "ProtectHome": "yes",
    "PrivateNetwork": "yes",
    "NoNewPrivileges": "yes",
    "RestrictAddressFamilies": "AF_UNIX",
    # The console is switched with KDSETMODE. Framebuffer and console belong to root.
    "CapabilityBoundingSet": "CAP_SYS_TTY_CONFIG",
    "MemoryDenyWriteExecute": "yes",
    "DevicePolicy": "closed",
}
# Of the devices: the framebuffers and the console in front (not tty1, which systemd hands to the
# user of the display while it runs).
LOGO_DEVICES = ["char-fb rw", "/dev/tty0 rw"]
# What limits the service and the display beyond their user. Each setting is checked on the
# device too, since only the device shows that nothing they need is taken.
SERVICE_HARDENING = {
    "NoNewPrivileges": "yes",
    "RestrictAddressFamilies": "AF_UNIX AF_INET AF_INET6 AF_NETLINK",
    "RestrictRealtime": "yes",
    "RestrictSUIDSGID": "yes",
    "LockPersonality": "yes",
    "SystemCallArchitectures": "native",
}
DISPLAY_HARDENING = {
    **SERVICE_HARDENING,
    "CapabilityBoundingSet": "",
    "ProtectSystem": "full",
    "ProtectHome": "yes",
    "PrivateTmp": "yes",
    "ProtectKernelTunables": "yes",
    "ProtectKernelModules": "yes",
    "ProtectKernelLogs": "yes",
    "ProtectControlGroups": "yes",
    "RestrictNamespaces": "yes",
}
# Settings that give a service a mount namespace of its own: in one, the service's remount of
# the root would no longer open and close the root of the whole system.
NAMESPACING = (
    "ProtectSystem",
    "ProtectHome",
    "PrivateTmp",
    "PrivateDevices",
    "PrivateMounts",
    "ProtectKernelTunables",
    "ProtectKernelModules",
    "ProtectKernelLogs",
    "ProtectControlGroups",
    "ProtectClock",
    "ProtectHostname",
    "ProtectProc",
    "ReadOnlyPaths",
    "ReadWritePaths",
    "InaccessiblePaths",
    "TemporaryFileSystem",
    "BindPaths",
    "BindReadOnlyPaths",
)


def unit(name: str) -> configparser.RawConfigParser:
    """Read a unit file. Keys keep their case, a repeated key keeps its last value."""
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str  # type: ignore[assignment,method-assign]
    parser.read(UNITS / name, encoding="utf-8")
    return parser


def started(command: str) -> str:
    """Return the program of an ExecStart line, without the prefixes of systemd."""
    return command.split(maxsplit=1)[0].lstrip("+-")


class DisplayUnitTest(ScriptCase):
    """aludra-display.service: the one display, after the service, not as root."""

    def installed_display(self) -> Path:
        """Run build/display.sh with a stand-in display. Return where its program lands."""
        built = self.project / "display/dist" / PROGRAM.lstrip("/")
        (built.parent / "qml/app").mkdir(parents=True)
        built.write_text("program\n")
        (built.parent / "qml/app/Main.qml").write_text("Window {}\n")
        status = self.run_bash(REPO / "build/display.sh", str(self.project), str(self.image))
        self.check("build/display.sh runs", status == 0, self.output)
        return self.image / PROGRAM.lstrip("/")

    def test_unit(self) -> None:
        described = unit(DISPLAY)
        service = described["Service"]
        self.check("the service watches this unit", display_unit.UNIT == DISPLAY, display_unit.UNIT)
        self.check("runs as the user of the display, not as root", service["User"] == "aludra")
        self.check("starts the program where the build puts it", service["ExecStart"] == PROGRAM)
        self.check("... as build/display.sh does", self.installed_display().is_file())
        before = service["ExecStartPre"]
        self.check(
            "the script before the start runs as root and exists",
            before.startswith("+/usr/local/bin/") and (SCRIPTS / Path(before).name).is_file(),
            before,
        )
        self.check("comes back after a crash", service["Restart"] == "always")
        self.check("waits for the service", SERVICE in described["Unit"]["After"].split())
        self.check("... and brings it along", SERVICE in described["Unit"]["Wants"].split())
        self.check(
            "owns the first console alone", described["Unit"]["Conflicts"] == "getty@tty1.service"
        )
        self.check("can be enabled", described["Install"]["WantedBy"] == "multi-user.target")

    def test_what_the_display_writes_lies_in_memory(self) -> None:
        text = (UNITS / DISPLAY).read_text(encoding="utf-8")
        runtime = "/run/" + unit(DISPLAY)["Service"]["RuntimeDirectory"]
        variables = dict(
            setting.split("=", 1)
            for line in text.splitlines()
            if line.startswith("Environment=")
            for setting in line.removeprefix("Environment=").split()
        )
        placed = {name: variables.get(name) for name in ("HOME", "XDG_RUNTIME_DIR")}
        self.check(
            "home and runtime directory are the RuntimeDirectory of the unit",
            placed == {"HOME": runtime, "XDG_RUNTIME_DIR": runtime},
            placed,
        )
        self.check(
            "two malloc arenas: about 70 MB less memory (measured in the container)",
            variables.get("MALLOC_ARENA_MAX") == "2",
        )
        # ... so the user of the display needs no home directory: build.sh makes it without
        # one (tests/build/test_build_script.py, test_users_without_home).


class ServiceUnitTest(ScriptCase):
    """aludra.service starts the package directly."""

    def test_unit(self) -> None:
        service = unit(SERVICE)["Service"]
        self.check(
            "starts the package", service["ExecStart"] == "/usr/bin/python3 -m frame_service"
        )
        folder = service["WorkingDirectory"]
        self.check(
            "from the folder the build copies it to", folder == "/usr/local/lib/aludra/service"
        )
        status = self.run_bash(REPO / "build/program.sh", str(REPO), str(self.image))
        placed = self.image / folder.lstrip("/")
        self.check(
            "... as build/program.sh does: the package and the device descriptions",
            status == 0
            and (placed / "frame_service/__main__.py").is_file()
            and any((placed / "devices").glob("*.json")),
            self.output,
        )
        self.check("no compiled files", "PYTHONDONTWRITEBYTECODE=1" in service["Environment"])
        restart = [service[name] for name in ("Restart", "RestartSteps", "RestartMaxDelaySec")]
        self.check("comes back after a crash, growing pauses", restart == ["always", "4", "60"])
        self.check(
            "... and when it hangs: systemd watches the signs of life of frame_service",
            service["WatchdogSec"] == "180" and service["NotifyAccess"] == "main",
        )
        # ... which it sends: service/tests/test_system_watchdog.py receives them.
        self.check("gains no rights through other programs", service["NoNewPrivileges"] == "yes")
        self.check("no drop-in is needed to choose it", not (UNITS / f"{SERVICE}.d").exists())

    def test_what_runs_in_scopes_of_its_own_ends_with_the_service(self) -> None:
        # Text of the unit only: what systemd makes of it shows on the device.
        command = unit(SERVICE)["Service"]["ExecStopPost"].split()
        self.check("after every end of the service", command[:2] == ["-/usr/bin/systemctl", "stop"])
        slices = sorted(path.name for path in UNITS.glob("*.slice"))
        self.check(
            "... every slice of its scopes is stopped", sorted(command[2:]) == slices, slices
        )
        named = {paths.PLUGIN_SLICE, paths.CONVERTER_SLICE}
        self.check("... the ones the service starts runs in", set(slices) == named, slices)


class HardeningTest(CheckCase):
    """The service and the display give up what they do not need, and nothing they do."""

    def test_service(self) -> None:
        service = unit(SERVICE)["Service"]
        found = {key: service.get(key) for key in SERVICE_HARDENING}
        self.check("the service is limited", found == SERVICE_HARDENING, found)
        own = [key for key in NAMESPACING if key in service]
        self.check("... without a mount namespace of its own: it remounts the root", own == [], own)

    def test_display(self) -> None:
        service = unit(DISPLAY)["Service"]
        found = {key: service.get(key) for key in DISPLAY_HARDENING}
        self.check("the display is limited", found == DISPLAY_HARDENING, found)
        kept = ("MemoryDenyWriteExecute", "DevicePolicy", "DeviceAllow")
        given = [key for key in kept if key in service]
        self.check("... but keeps the JIT of QML and its devices", given == [], given)
        self.check(
            "... and the script before its start runs outside the limits",
            service["ExecStartPre"].startswith("+"),
        )


class ClocksUnitTest(CheckCase):
    """aludra-clocks.service raises the lowest clock rates once, before the display."""

    def test_unit(self) -> None:
        described = unit("aludra-clocks.service")
        service = described["Service"]
        self.check(
            "runs the module of the service package once",
            service["ExecStart"] == "/usr/bin/python3 -m frame_service.system.clocks apply"
            and service["Type"] == "oneshot",
            service["ExecStart"],
        )
        self.check(
            "... from where the build puts the package",
            service["WorkingDirectory"] == unit(SERVICE)["Service"]["WorkingDirectory"],
        )
        self.check("before the display starts", DISPLAY in described["Unit"]["Before"].split())


class LogoUnitsTest(CheckCase):
    """The logo before the display and after it."""

    MODULE = "/usr/bin/python3 -S -m frame_service.system.start_logo"

    def hardened(self, name: str) -> None:
        service = unit(name)["Service"]
        found = {key: service.get(key) for key in LOGO_HARDENING}
        self.check(f"{name}: hardened", found == LOGO_HARDENING, found)
        text = (UNITS / name).read_text(encoding="utf-8")
        devices = [
            line.split("=", 1)[1] for line in text.splitlines() if line.startswith("DeviceAllow=")
        ]
        self.check(f"{name}: only framebuffers and the console", devices == LOGO_DEVICES, devices)
        self.check(
            f"{name}: ... the console the script switches",
            LOGO_DEVICES[1].split()[0] == "/" + start_logo.CONSOLE,
        )
        self.check(
            f"{name}: from where the build puts the package",
            service["WorkingDirectory"] == unit(SERVICE)["Service"]["WorkingDirectory"],
        )
        self.check(
            f"{name}: not in a container",
            unit(name)["Unit"]["ConditionVirtualization"] == "!container",
        )

    def test_boot(self) -> None:
        described = unit("aludra-boot-logo.service")
        self.hardened("aludra-boot-logo.service")
        service, start = described["Service"], described["Unit"]
        self.check(
            "shows the logo and gives the console back when it is stopped",
            (service["ExecStart"], service["ExecStop"], service["RemainAfterExit"])
            == (f"{self.MODULE} show", f"{self.MODULE} console", "yes"),
            dict(service),
        )
        self.check(
            "as early as systemd can: no default dependencies, after nothing",
            start["DefaultDependencies"] == "no"
            and "After" not in start
            and "Requires" not in start,
            dict(start),
        )
        self.check(
            "counts as started at once, while it still looks out for the driver",
            service["Type"] == "exec",
        )
        self.check(
            "holds up nothing: ordered before no unit",
            "Before" not in start and described["Install"]["WantedBy"] == "sysinit.target",
            dict(start),
        )
        self.check(
            "stays to the end: not stopped at shutdown, only when the rescue shell is isolated",
            "Conflicts" not in start,
        )

    def test_shutdown(self) -> None:
        described = unit("aludra-shutdown-logo.service")
        self.hardened("aludra-shutdown-logo.service")
        self.check(
            "after the display has ended",
            described["Unit"]["After"] == DISPLAY
            and described["Unit"]["DefaultDependencies"] == "no",
        )
        self.check(
            "when the device restarts or switches off",
            described["Install"]["WantedBy"].split()
            == ["reboot.target", "poweroff.target", "halt.target"],
        )
        self.check(
            "without waiting for the driver, without the bar",
            described["Service"]["ExecStart"] == f"{self.MODULE} show --now --logo-only",
        )

    def test_the_display_takes_the_logo_over(self) -> None:
        service = unit(DISPLAY)["Service"]
        self.check(
            "the console is neither reset nor cleared before the display: the logo stays",
            not {"TTYReset", "TTYVHangup", "TTYVTDisallocate"} & set(service),
            sorted(service),
        )
        script = (SCRIPTS / "aludra-prepare-display").read_text(encoding="utf-8")
        written = re.search(r"--start-file ([^\s)]+)", script)
        self.check(
            "the display reads the turn the script before its start writes",
            written is not None and service["EnvironmentFile"] == "-" + written[1],
            service.get("EnvironmentFile"),
        )
        self.check(
            "... into the runtime directory of the display",
            written is not None
            and written[1].startswith("/run/" + service["RuntimeDirectory"] + "/"),
        )


class GraphicsDriverTest(CheckCase):
    """The graphics driver is loaded by systemd at once, not when udev gets to it."""

    def test_loaded_early(self) -> None:
        listed = (ROOTFS / "etc/modules-load.d/aludra.conf").read_text(encoding="utf-8")
        modules = [line for line in listed.splitlines() if line and not line.startswith("#")]
        self.check("i915 in modules-load.d", modules == ["i915"], modules)


class EveryUnitTest(CheckCase):
    """No unit starts or names something that is not there."""

    def test_programs_and_units_exist(self) -> None:
        names = sorted(path.name for path in UNITS.glob("*.service"))
        self.check("the units of the device are found", len(names) >= 7, names)
        for name in names:
            described = unit(name)
            service = described["Service"]
            keys = ("ExecStart", "ExecStartPre", "ExecStop", "ExecStopPost")
            commands = [service[key] for key in keys if key in service]
            programs = [started(command) for command in commands]
            missing = [
                program
                for program in programs
                if program not in SYSTEM_PROGRAMS and not (ROOTFS / program.lstrip("/")).is_file()
            ]
            if name == DISPLAY:  # its program is built, not kept in rootfs
                missing = [program for program in missing if program != PROGRAM]
            self.check(f"{name}: what it starts exists", missing == [], missing)
            text = (UNITS / name).read_text(encoding="utf-8")
            unknown = sorted(set(REFERENCE.findall(text)) - set(names))
            self.check(f"{name}: the units it names exist", unknown == [], unknown)
            start = dict(described["Unit"]) if described.has_section("Unit") else {}
            pulled = start.get("Wants", "").split() + start.get("Requires", "").split()
            pointless = [
                after
                for after in start.get("After", "").split()
                if after == "systemd-udev-settle.service" and after not in pulled
            ]
            self.check(f"{name}: no order after a unit nothing starts", pointless == [], pointless)

    def test_scripts_name_no_unit_or_script_that_is_gone(self) -> None:
        names = {path.name for path in UNITS.glob("*.service")}
        scripts = {path.name for path in SCRIPTS.iterdir()}
        for path in sorted(SCRIPTS.iterdir()):
            text = path.read_text(encoding="utf-8")
            units = {f"{unit}.service" for unit in re.findall(r"-u (aludra[a-z-]*)", text)}
            units |= set(REFERENCE.findall(text))
            self.check(f"{path.name}: the units it names exist", units <= names, units - names)
            called = set(re.findall(r"/usr/local/bin/(aludra[a-z-]*)", text))
            self.check(
                f"{path.name}: the scripts it calls exist", called <= scripts, called - scripts
            )

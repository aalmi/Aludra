"""The shell side of updates on the sealed system: prepare, post-install, aludra-update-switch.

They run in the imitated device of shell_case.py, rauc and grub-editenv as stand-ins that note
their calls. RAUC and GRUB themselves meet them in the VM (build/vm-check.sh update).
"""

from __future__ import annotations

import configparser
import json
from pathlib import Path

from tests.lib.paths import REPO
from tests.system.shell_case import ShellCase

SEALED = REPO / "build/sealed/rootfs"
UPDATE = SEALED / "usr/local/lib/aludra/update"
HASH = "c" * 64
SLOT_A, SLOT_B = "F07A5EA1-0002-4000-8000-00000000000A", "F07A5EA1-0003-4000-8000-00000000000B"
COMMAND_LINE = (
    f"root=/dev/mapper/root rauc.slot=A aludra.efi=PARTUUID=F07A5EA1-0001"
    f" aludra.slot-a=PARTUUID={SLOT_A} aludra.slot-b=PARTUUID={SLOT_B} quiet\n"
)


class UpdateScriptCase(ShellCase):
    """The imitated device with the command line GRUB gives and stand-ins for rauc and sync."""

    def setUp(self) -> None:
        super().setUp()
        self.line = self.root / "cmdline"
        self.line.write_text(COMMAND_LINE)
        self.update = self.root / "srv/aludra/update"
        for name in ("rauc", "grub-editenv", "sync"):
            self.executable(f"bin/{name}", "#!/bin/sh\n" + self.log + 'exit "${FAIL:-0}"\n')
        (self.root / "lib/update").symlink_to(UPDATE)

    def script(self, path: Path, **places: str) -> Path:
        """Copy a script of the sealed system with its fixed paths pointing into the root."""
        text = self._redirected(path.read_text(encoding="utf-8"))
        for fixed, local in {"/proc/cmdline": "cmdline", **places}.items():
            text = text.replace(fixed, f"{self.root}/{local}")
        return self.executable(path.name, text)


class PrepareTest(UpdateScriptCase):
    """update/prepare: the slots of the drive the system started from, and the keyring."""

    def run_prepare(self) -> str:
        places = {"/dev/disk/by-partuuid": "dev/disk/by-partuuid"}
        places["/usr/local/share/aludra/rauc"] = "share/rauc"
        result = self.run_script(self.script(UPDATE / "prepare", **places))
        self.check("prepare succeeds", result.returncode == 0, result.stdout)
        return result.stdout

    def test_the_slots_by_the_uuids_grub_gave(self) -> None:
        self.run_prepare()
        run = self.root / "run/aludra/rauc"
        self.check(
            "links to the two slots, in small letters as udev names them",
            (run / "system-a").readlink() == self.root / f"dev/disk/by-partuuid/{SLOT_A.lower()}"
            and (run / "system-b").readlink()
            == self.root / f"dev/disk/by-partuuid/{SLOT_B.lower()}",
        )
        self.check("RAUC's data folder on the data area", (self.root / "srv/aludra/rauc").is_dir())

    def test_no_certificate_no_bundle(self) -> None:
        self.run_prepare()
        keyring = self.root / "run/aludra/rauc/keyring.pem"
        self.check("an empty keyring: RAUC takes nothing", keyring.read_text() == "")

    def test_the_certificates_the_system_carries(self) -> None:
        for name in ("a", "b"):
            (self.root / "share/rauc").mkdir(parents=True, exist_ok=True)
            (self.root / f"share/rauc/{name}.pem").write_text(f"certificate {name}\n")
        self.run_prepare()
        keyring = self.root / "run/aludra/rauc/keyring.pem"
        self.check("both", keyring.read_text() == "certificate a\ncertificate b\n")

    def test_an_own_root_on_the_data_area(self) -> None:
        own = self.root / "srv/aludra/update/own-keys"
        own.mkdir(parents=True)
        (own / "mine.pem").write_text("-----BEGIN CERTIFICATE-----\nMIIgarbage\n")
        output = self.run_prepare()
        keyring = self.root / "run/aludra/rauc/keyring.pem"
        self.check(
            "update/trust.py puts it together: what OpenSSL cannot read is left out",
            keyring.read_text() == "" and "left out" in output,
            output,
        )

    def test_without_the_slots_on_the_command_line_rauc_does_not_start(self) -> None:
        self.line.write_text("root=/dev/mapper/root quiet\n")
        result = self.run_script(self.script(UPDATE / "prepare"))
        self.check("fails", result.returncode != 0 and "no slot a" in result.stdout, result.stdout)


class PostInstallTest(UpdateScriptCase):
    """update/post-install: the root hash into grubenv, the waiting update onto the data area."""

    def install(self, hash_text: str = HASH + "\n", version: str = "1.3") -> int:
        bundle = self.root / "bundle"
        bundle.mkdir(exist_ok=True)
        (bundle / "aludra-system.roothash").write_text(hash_text)
        manifest = f"[update]\ncompatible=aludra-baytrail\nversion={version}\n\n[bundle]\n"
        (bundle / "manifest.raucm").write_text(manifest + "format=verity\n")
        environment = {
            # What RAUC 1.13 hands a handler: no RAUC_MF_* (those go to the hooks of a bundle)
            "RAUC_BUNDLE_MOUNT_POINT": str(bundle),
            "RAUC_TARGET_SLOTS": "2",
            "RAUC_SLOT_BOOTNAME_2": "B",
        }
        script = self.script(UPDATE / "post-install")
        wrapper = self.executable(
            "wrapper",
            "".join(f"export {k}='{v}'\n" for k, v in environment.items())
            + f'exec sh "{script}"\n',
        )
        result = self.run_script(wrapper)
        self.output = result.stdout
        return result.returncode

    def test_the_root_hash_and_the_waiting_update(self) -> None:
        self.check("succeeds", self.install() == 0, self.output)
        grubenv = f"{self.root}/run/aludra/esp/EFI/BOOT/grubenv"
        self.check(
            "B_ROOTHASH in grubenv on the EFI partition, B new and not proven",
            f"grub-editenv {grubenv} set B_ROOTHASH={HASH} B_PROVEN=0" in self.recorded(),
            self.recorded(),
        )
        pending = json.loads((self.update / "pending.json").read_text())
        self.check(
            "slot B waits with version 1.3, of the project (no own root)",
            pending == {"slot": "B", "version": "1.3", "project": True},
            pending,
        )

    def test_an_own_root_but_no_bundle_found(self) -> None:
        own = self.root / "run/aludra/rauc/own.pem"
        own.parent.mkdir(parents=True)
        own.write_text("-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n")
        self.check("succeeds", self.install() == 0, self.output)
        pending = json.loads((self.update / "pending.json").read_text())
        self.check("the stricter way: the project's", pending["project"] is True, pending)

    def test_a_bundle_without_root_hash_changes_nothing(self) -> None:
        self.check("fails", self.install("not a hash\n") != 0)
        self.check("nothing written", self.recorded() == [] and not self.update.exists())
        self.check("RAUC is told why", "no root hash" in self.output, self.output)

    def test_a_version_that_does_not_fit_into_json(self) -> None:
        self.check("fails", self.install(version='1.3", "slot": "A') != 0)
        self.check("nothing waits", not (self.update / "pending.json").exists())


class SwitchTest(UpdateScriptCase):
    """aludra-update-switch: the try is noted before RAUC switches, the update waits no more."""

    def switch(self, fail: bool = False) -> int:
        script = self.script(SEALED / "usr/local/sbin/aludra-update-switch")
        wrapper = self.executable("wrapper", f'export FAIL={int(fail)}\nexec sh "{script}"\n')
        result = self.run_script(wrapper)
        self.output = result.stdout
        return result.returncode

    def waiting(self, slot: str = "B") -> None:
        self.update.mkdir(parents=True)
        (self.update / "pending.json").write_text(f'{{"slot": "{slot}", "version": "1.3"}}\n')

    def test_switch(self) -> None:
        self.waiting()
        self.check("succeeds", self.switch() == 0, self.output)
        self.check(
            "RAUC makes the other slot active", "rauc status mark-active other" in self.recorded()
        )
        self.check(
            "the try is noted, the update no longer waits",
            json.loads((self.update / "trial.json").read_text())["slot"] == "B"
            and not (self.update / "pending.json").exists(),
        )

    def test_rauc_refusing_leaves_the_update_waiting(self) -> None:
        self.waiting()
        self.check("fails", self.switch(fail=True) != 0)
        self.check("still waits", (self.update / "pending.json").exists())

    def test_nothing_waits(self) -> None:
        self.check("fails", self.switch() != 0 and "no update waits" in self.output, self.output)
        self.check("RAUC is not asked", self.recorded() == [])

    def test_not_onto_the_running_slot(self) -> None:
        self.waiting("A")
        self.check("fails", self.switch() != 0 and "running slot" in self.output, self.output)
        self.check("RAUC is not asked", not any("rauc" in call for call in self.recorded()))


class ConfigurationTest(UpdateScriptCase):
    """/etc/rauc/system.conf and the units, as the plan asks for them."""

    def test_rauc_waits_with_the_written_slot(self) -> None:
        parser = configparser.ConfigParser()
        parser.read(SEALED / "etc/rauc/system.conf", encoding="utf-8")
        system = parser["system"]
        self.check(
            "GRUB, written slots wait",
            system["bootloader"] == "grub" and system["activate-installed"] == "false",
        )
        self.check("bundles of format verity only", system["bundle-formats"] == "verity")
        self.check(
            "RAUC keeps its data on the data area", system["data-directory"] == "/srv/aludra/rauc"
        )
        self.check(
            "two slots of the system, A and B, by the links of update/prepare",
            [
                (parser[s]["device"], parser[s]["bootname"])
                for s in ("slot.rootfs.0", "slot.rootfs.1")
            ]
            == [("/run/aludra/rauc/system-a", "A"), ("/run/aludra/rauc/system-b", "B")],
        )
        self.check(
            "the handlers: the versions before, the root hash after writing",
            dict(parser["handlers"])
            == {
                "pre-install": "/usr/local/lib/aludra/update/pre-install",
                "post-install": "/usr/local/lib/aludra/update/post-install",
            },
        )
        self.check(
            "bundles checked against the keyring of update/prepare, with a CRL, signed for code",
            dict(parser["keyring"])
            == {
                "path": "/run/aludra/rauc/keyring.pem",
                "check-crl": "true",
                "check-purpose": "codesign",
            },
        )

    def test_the_daily_check(self) -> None:
        units = SEALED / "etc/systemd/system"
        timer = (units / "aludra-update-check.timer").read_text()
        service = (units / "aludra-update-check.service").read_text()
        self.check(
            "once a day at a time of its own",
            "OnCalendar=daily" in timer and "RandomizedDelaySec=1d" in timer,
        )
        self.check(
            "enabled by the build",
            "aludra-update-check.timer" in (REPO / "build/sealed.sh").read_text(),
        )
        self.check(
            "update/check.py, in the background, with time to write a slot",
            "update/check.py" in service
            and "Nice=10" in service
            and "TimeoutStartSec=5h" in service,
        )

    def test_the_programs_are_executable(self) -> None:
        for path in (
            UPDATE / "prepare",
            UPDATE / "pre-install",
            UPDATE / "post-install",
            UPDATE / "trust.py",
            UPDATE / "check.py",
            SEALED / "usr/local/sbin/grub-editenv",
        ):
            self.check(f"{path.name} executable in the checkout", path.stat().st_mode & 0o100 != 0)
        self.check(
            "the health report starts with the system, without holding it up",
            "Type=exec" in (SEALED / "etc/systemd/system/aludra-health.service").read_text()
            and "WantedBy=multi-user.target"
            in (SEALED / "etc/systemd/system/aludra-health.service").read_text(),
        )

"""aludra-install: the running system is copied onto the internal storage.

The imitated tablet has its drives as files below the test root. Partitioning, formatting,
mounting and copying are stand-ins that note their call. The write protection of the copy is
set by the real script.
"""

from __future__ import annotations

import json
import re

from tests.lib.paths import ROOTFS, SCRIPTS
from tests.system.shell_case import ShellCase

KERNEL = "6.12.0-test"
# The ID the stick made for itself at its first start. rsync takes it along.
STICK_ID = "0123456789abcdef0123456789abcdef"
WIFI = "ssid=Beispielnetz\r\npassword=erfundenes-passwort\r\n"
STORED_WIFI = [
    {
        "ssid": "Beispielnetz",
        "password": "erfundenes-passwort",
        "hidden": False,
        "last_connected": 0,
    }
]
PLACES = {
    "/sys/block": "sys/block",
    "/sys/firmware": "sys/firmware",
    "/usr/local/share/aludra": "share",
    "/usr/local/bin": "bin",
    "/proc/sys/vm/drop_caches": "drop_caches",
}
# The steps for the sealed system, which the installer includes (install-sealed.sh)
SEALED_STEPS = ROOTFS / "usr/local/lib/aludra/install-sealed.sh"
# What the real programs leave behind and the script relies on afterwards.
FAKE_SFDISK = '#!/bin/sh\necho "sfdisk $*" >> CALLS\ncat >> CALLS\nfor last; do :; done\n'
FAKE_SFDISK += 'touch "${last}p1" "${last}p2"\n'
FAKE_RSYNC = """#!/bin/sh
echo "rsync $*" >> CALLS
for last; do :; done
mkdir -p "$last/boot" "$last/etc/initramfs-tools/scripts/init-premount"
touch "$last/etc/initramfs-tools/scripts/init-premount/aludra-stick"
rm -f "$last/etc/machine-id"
echo STICK_ID > "$last/etc/machine-id"
mkdir -p "$last/etc/systemd/system/multi-user.target.wants"
ln -sf ../aludra-install.service "$last/etc/systemd/system/multi-user.target.wants/"
"""
# Makes the host keys below the folder it is given (-A -f <root>), as ssh-keygen does.
FAKE_SSH_KEYGEN = """#!/bin/sh
echo "ssh-keygen $*" >> CALLS
for kind in rsa ecdsa ed25519; do echo "key" > "$3/etc/ssh/ssh_host_${kind}_key"; done
"""
# Lists the boot entries of the firmware (the file EFI, if there is one), notes every other call.
FAKE_EFIBOOTMGR = """#!/bin/sh
echo "efibootmgr $*" >> CALLS
if [ $# = 0 ] && [ -e EFI ]; then cat EFI; fi
"""
WRITE_PROTECTED = [
    "LABEL=FRINTERN  /     ext4   ro,noatime,errors=remount-ro  0 1",
    "tmpfs  /tmp  tmpfs  nosuid,nodev,size=128m  0 0",
    "tmpfs  /var  tmpfs  mode=0755,nosuid,nodev,size=96m  0 0",
]
LOGGED = ("mkfs.vfat", "mkfs.ext4", "umount", "udevadm", "sleep", "sync", "mpv")


# What the stick made of itself and the installed copy must not take over.
STICK_ONLY = (
    "/etc/ssh/ssh_host_*",
    "/srv/aludra/paired-devices.json",
    "/srv/aludra/photos/*",
    "/srv/aludra/starts.jsonl",
    "/srv/aludra/start-duration.json",
)


class InstallerCase(ShellCase):
    """The tablet started from a stick, with one internal storage and a card reader."""

    def setUp(self) -> None:
        super().setUp()
        for name in LOGGED:
            self.executable(f"bin/{name}", "#!/bin/sh\n" + self.log)
        fakes = {
            "sfdisk": FAKE_SFDISK,
            "rsync": FAKE_RSYNC,
            "ssh-keygen": FAKE_SSH_KEYGEN,
            "efibootmgr": FAKE_EFIBOOTMGR,
        }
        for name, fake in fakes.items():
            body = fake.replace("CALLS", str(self.calls)).replace("STICK_ID", STICK_ID)
            body = body.replace("EFI", str(self.root / "efi-entries"))
            self.executable(f"bin/{name}", body)
        self.executable("bin/findmnt", "#!/bin/sh\necho /dev/sda2\n")
        self.executable("bin/lsblk", f"#!/bin/sh\ncat {self.root}/start-disk\n")
        self.executable("bin/blockdev", f"#!/bin/sh\ncat {self.root}/size\n")
        self.executable("bin/aludra-diagnosis", "#!/bin/sh\n" + self.log)
        self.redirect(SCRIPTS / "aludra-write-protection", "bin/aludra-write-protection")
        (self.root / "start-disk").write_text("sda\n")
        self.file("dev/sda", "")
        (self.root / "size").write_text("15634268160\n")
        self.drive("mmcblk0", "MMC")
        self.drive("mmcblk0boot0", "MMC")
        self.drive("mmcblk1", "SD")
        for name in ("share/efi/bootia32-intern.efi", "share/efi/bootx64-intern.efi"):
            self.file(name, name)
        self.file("share/initrd-normal", "initrd without the stick hook")
        self.file("card/aludra-install.txt", "ja")
        (self.root / "vmlinuz").symlink_to(f"boot/vmlinuz-{KERNEL}")
        self.script = self.executable("installer", self.adapted())
        # Its fixed paths below the test root, too. The drives are files, not block devices.
        steps = self._redirected(SEALED_STEPS.read_text()).replace("[ -b ", "[ -e ")
        steps = steps.replace('"/dev/', f'"{self.root}/dev/')
        for fixed, local in {**PLACES, "/proc/cmdline": "cmdline"}.items():
            steps = steps.replace(fixed, f"{self.root}/{local}")
        self.executable("lib/install-sealed.sh", steps)

    def adapted(self) -> str:
        """Return the installer with every fixed path below the test root."""
        text = self.device_script("aludra-install", **PLACES).read_text()
        changes = {
            # The drives of the imitated tablet are files, not block devices.
            '[ -b "/dev/$ROOTDISK" ]': '[ -e "/dev/$ROOTDISK" ]',
            '"/dev/': f'"{self.root}/dev/',
            "readlink /vmlinuz": f"readlink {self.root}/vmlinuz",
            # The partitions of the imitated tablet are files, not block devices.
            '[ -b "${TARGET}p1" ]': '[ -e "${TARGET}p1" ]',
            '[ -b "${TARGET}p2" ]': '[ -e "${TARGET}p2" ]',
        }
        for fixed, local in changes.items():
            self.assertIn(fixed, text)
            text = text.replace(fixed, local)
        return text

    def file(self, name: str, content: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def drive(self, name: str, kind: str) -> None:
        self.file(f"sys/block/{name}/device/type", kind + "\n")
        self.file(f"dev/{name}", "")

    def install(self) -> list[str]:
        """Run the installer in the test root. Return the calls it made."""
        self.calls.write_text("")
        result = self.run_script(self.script)
        self.check("the installer ends by itself", result.returncode == 0, result)
        return self.recorded()

    def shown(self) -> list[str]:
        """Return the pictures put on the screen (one that is replaced at once may be missing)."""
        return [call.rsplit("/", 1)[-1] for call in self.recorded() if call.startswith("mpv ")]

    def target(self, name: str) -> str:
        return (self.root / "run/target" / name).read_text()

    def assert_untouched(self, name: str) -> None:
        """Run the installer and check that it refused before it touched anything."""
        calls = self.install()
        touched = [
            call
            for call in calls
            if call.split()[0] in ("sfdisk", "mkfs.vfat", "mkfs.ext4", "rsync")
        ]
        self.check(f"{name}: nothing is wiped, formatted or copied", touched == [], touched)
        self.check(
            f"{name}: the screen reports the failure",
            self.shown()[-1:] == ["install-failed.png"],
            self.shown(),
        )
        left = sorted(path.name for path in (self.root / "card").iterdir())
        self.check(
            f"{name}: the trigger stays, the log lies on the stick, no switching off",
            left == ["aludra-install-log.txt", "aludra-install.txt"]
            and "systemctl poweroff" not in calls,
            (left, calls),
        )


class InstallationTest(InstallerCase):
    """A good installation, step by step."""

    def test_internal_storage_is_partitioned_and_formatted(self) -> None:
        calls = self.install()
        log = "\n".join(calls)
        disk = f"{self.root}/dev/mmcblk0"
        wipe = f"sfdisk --wipe always --wipe-partitions always {disk}"
        self.check(
            "the internal storage is wiped: not the card, not a boot area", wipe in calls, calls
        )
        self.check(
            "two partitions with the names the boot loader looks for",
            "name=FRBOOT\n" in log and "name=FRINTERN" in log and "label: gpt" in log,
            log,
        )
        made = [call for call in calls if call.startswith("mkfs.")]
        expected = [f"mkfs.vfat -F 32 -n FRBOOTI {disk}p1", f"mkfs.ext4 -q -F -L FRINTERN {disk}p2"]
        self.check("both are formatted under their labels", made == expected, made)
        order = [calls.index(call) for call in (wipe, *expected) if call in calls]
        self.check("... after partitioning", order == sorted(order) and len(order) == 3, order)

    def test_system_is_copied_and_made_ready(self) -> None:
        calls = self.install()
        # The places of the device lie below the test root here. The excludes name them as on it.
        copy = next((call for call in calls if call.startswith("rsync ")), "").replace(
            str(self.root), ""
        )
        self.check(
            "the running system is copied without the photo card",
            copy.startswith("rsync -aHAXx --exclude=/card/* ")  # the card of the test root
            and copy.endswith(" / /run/target/"),
            copy,
        )
        self.check(
            "... and without what the stick made of itself: host keys, paired devices, photos,"
            " its starts and how long they took",
            all(f"--exclude={path} " in copy for path in STICK_ONLY),
            copy,
        )
        kept = ("/etc/aludra", "/srv/aludra/configuration")
        self.check("... but with settings and Wi-Fi", not any(p in copy for p in kept), copy)
        self.check(
            "the copy starts with the start image without the stick hook",
            self.target(f"boot/initrd.img-{KERNEL}") == "initrd without the stick hook",
        )
        hooks = list((self.root / "run/target/etc/initramfs-tools/scripts/init-premount").iterdir())
        self.check("... and the hook itself is gone", hooks == [], hooks)
        table = self.target("etc/fstab")
        self.check(
            "the copy is found by its label, write-protected, with /tmp and /var in memory",
            table.splitlines() == WRITE_PROTECTED,
            table,
        )
        settings = self.root / "run/target/srv/aludra/configuration"
        left = sorted(path.name for path in settings.iterdir())
        self.check("a stick without a Wi-Fi file: the copy has no credentials", left == [], left)

    def test_every_copy_is_a_machine_of_its_own(self) -> None:
        ids = []
        for _ in range(2):
            self.install()
            ids.append(self.target("etc/machine-id"))
        self.check(
            "a machine ID: 32 lowercase hexadecimal digits and a line end",
            all(re.fullmatch(r"[0-9a-f]{32}\n", found) for found in ids),
            ids,
        )
        self.check("not the ID of the stick", STICK_ID + "\n" not in ids, ids)
        self.check("two installations, two IDs", ids[0] != ids[1], ids)
        placed = self.root / "run/target/etc/machine-id"
        mode = placed.stat().st_mode & 0o777
        self.check("readable, not changed by anybody (as systemd writes it)", mode == 0o444, mode)
        left = [path.name for path in placed.parent.glob("machine-id.*")]
        self.check("nothing half-written left", left == [], left)
        log = (self.root / "card/aludra-install-log.txt").read_text()
        self.check("the ID is not in the log on the stick", ids[1].strip() not in log, log[-400:])
        self.check("... which still traces the steps after it", "never_install_again" in log)

    def test_wifi_of_the_stick_goes_along(self) -> None:
        stored = self.root / "run/target/srv/aludra/configuration/secrets.json"
        for name, text in (
            ("aludra-wifi.txt", WIFI),
            ("wlan.txt", WIFI.replace("password", "passwort")),
        ):
            self.file(f"card/{name}", text)
            self.install()
            self.check(
                f"{name}: the service package stored the credentials, for root only",
                json.loads(stored.read_text())["wifi"] == STORED_WIFI
                and stored.stat().st_mode & 0o777 == 0o600,
                stored.read_text(),
            )
            folder = stored.parent.stat().st_mode & 0o777
            self.check("... on the data area, in a folder of root alone", folder == 0o700)
            stored.unlink()
            (self.root / "card" / name).unlink()
            self.file("card/aludra-install.txt", "ja")

    def test_pictures_are_turned_as_the_frame_is(self) -> None:
        turned = [call for call in self.install() if call.startswith("mpv ")]
        default = [call for call in turned if "--video-rotate=270 " in call]
        self.check("nothing stored: the rotation of the device description", turned == default)
        self.file("frame/data/configuration/settings.json", json.dumps({"core": {"rotation": 90}}))
        self.file("card/aludra-install.txt", "ja")
        turned = [call for call in self.install() if call.startswith("mpv ")]
        self.check(
            "a stored rotation counts",
            bool(turned) and all("--video-rotate=90 " in call for call in turned),
            turned,
        )

    def test_boot_loader_for_the_firmware_of_the_tablet(self) -> None:
        calls = self.install()
        boot = self.root / "run/target-esp/EFI"
        placed = {
            name: (boot / name).read_text()
            for name in ("BOOT/BOOTIA32.EFI", "BOOT/BOOTX64.EFI", "Microsoft/Boot/bootmgfw.efi")
        }
        expected = {
            "BOOT/BOOTIA32.EFI": "share/efi/bootia32-intern.efi",
            "BOOT/BOOTX64.EFI": "share/efi/bootx64-intern.efi",
            "Microsoft/Boot/bootmgfw.efi": "share/efi/bootia32-intern.efi",
        }
        self.check("both loaders, and the 32-bit one where Windows had its own", placed == expected)
        entry = next((call for call in calls if call.startswith("efibootmgr -c ")), "")
        self.check(
            "an entry of the firmware names the loader",
            f"-c -d {self.root}/dev/mmcblk0 -p 1 -L Aludra" in entry and "BOOTIA32.EFI" in entry,
            entry,
        )
        self.file("sys/firmware/efi/fw_platform_size", "64\n")
        calls = self.install()
        entry = next((call for call in calls if call.startswith("efibootmgr -c ")), "")
        loader = (boot / "Microsoft/Boot/bootmgfw.efi").read_text()
        self.check(
            "64-bit firmware gets the 64-bit loader",
            "BOOTX64.EFI" in entry and loader == "share/efi/bootx64-intern.efi",
            (entry, loader),
        )

    def test_end_of_a_good_installation(self) -> None:
        # The countdown stays a moment, so that its picture is put on the screen before the next.
        self.executable(
            "bin/sleep",
            "#!/bin/sh\n" + self.log + 'if [ "$1" = 30 ]; then exec /bin/sleep 0.5; fi\n',
        )
        calls = self.install()
        self.check(
            "the screen says what happens",
            # The picture of the installation itself may be replaced before mpv noted it.
            self.shown()
            in (
                ["install-countdown.png", "install-running.png", "install-done.png"],
                ["install-countdown.png", "install-done.png"],
            ),
            self.shown(),
        )
        countdown = calls.index("sleep 30")
        wipe = next(index for index, call in enumerate(calls) if call.startswith("sfdisk"))
        self.check(
            "... first that the storage is about to be wiped, with 30 s to pull the stick",
            countdown < wipe,  # the picture is started in the background: its note may come later
            calls,
        )
        left = sorted(path.name for path in (self.root / "card").iterdir())
        self.check(
            "the trigger is disarmed and the log lies on the stick",
            left == ["aludra-install-log.txt", "aludra-installed.txt"],
            left,
        )
        self.check("a diagnosis report is written", "aludra-diagnosis now" in calls)
        self.check("the tablet switches off", "systemctl poweroff" in calls, calls)

    def test_trigger_of_the_first_version(self) -> None:
        (self.root / "card/aludra-install.txt").rename(self.root / "card/INSTALLIEREN.txt")
        self.install()
        left = sorted(path.name for path in (self.root / "card").iterdir())
        self.check(
            "the old name is disarmed too",
            left == ["aludra-install-log.txt", "aludra-installed.txt"],
            left,
        )


class RefusalTest(InstallerCase):
    """Whatever is not exactly the expected tablet is left untouched."""

    def test_two_internal_storages(self) -> None:
        self.drive("mmcblk2", "MMC")
        self.assert_untouched("two internal storages")

    def test_no_internal_storage(self) -> None:
        self.drive("mmcblk0", "SD")
        self.assert_untouched("no internal storage")

    def test_started_from_the_internal_storage(self) -> None:
        (self.root / "start-disk").write_text("mmcblk0\n")
        self.assert_untouched("the target is the start medium")

    def test_storage_too_small(self) -> None:
        (self.root / "size").write_text("3904897024\n")
        self.assert_untouched("less than 7 GB")

    def test_step_that_fails_in_the_middle(self) -> None:
        self.executable("bin/rsync", "#!/bin/sh\nexit 23\n")
        calls = self.install()
        later = [
            call for call in calls if call.split()[0] in ("efibootmgr", "aludra-write-protection")
        ]
        self.check("copying fails: no step after it runs", later == [], later)
        self.check("... no boot loader is placed", not (self.root / "run/target-esp/EFI").exists())
        self.check(
            "... and the failure is reported instead of switching off",
            self.shown()[-1:] == ["install-failed.png"] and "systemctl poweroff" not in calls,
            (self.shown(), calls),
        )

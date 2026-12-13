"""build/access.sh: what an image knows about its builder (Wi-Fi, SSH key, root password)."""

from __future__ import annotations

import json

from tests.build.script_case import FAKE_CHROOT, KEY, WIFI, ScriptCase, build_code
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO, ROOTFS

# Why a check reads build.sh: a word that must stand in none of its parts, run here or not.
NOWHERE = "a word that must stand nowhere in build.sh"

# Like FAKE_CHROOT, but what the script asks of the service package inside the image is
# answered by the package of this project, working on the image root.
CHROOT_WITH_PACKAGE = f"""#!/bin/sh
root=$1
shift
case "$*" in
*frame_service.script_support\\ store-wifi*)
    for target; do :; done  # the folder access.sh names, below the image root
    PYTHONPATH={REPO}/service exec python3 -B -m frame_service.script_support store-wifi \\
        "$root/tmp/aludra-wifi" "$root$target" ;;
esac
{FAKE_CHROOT.split(chr(10), 1)[1].replace("chroot $*", "chroot $root $*")}"""
STORED_WIFI = [
    {
        "ssid": "Beispielnetz",
        "password": "erfundenes-passwort",
        "hidden": False,
        "last_connected": 0,
    }
]


# The password database of an image root after an own build with ROOT_PW: a hash for root
# (invented, no real password behind it), and the backup copy the shadow tools keep of it.
BUILDER_HASH = "$y$j9T$erfundenesSalz$erfundenerHashDesErbauers0123456789abcd"
SHADOW = (
    f"root:{BUILDER_HASH}:20000:0:99999:7:::\ndaemon:*:20000:0:99999:7:::\naludra:!:20000::::::\n"
)
SSH_OFF = [
    f"chroot {{image}} systemctl disable {unit}"
    for unit in ("ssh.service", "aludra-ssh-host-keys.service")
]
SSH_ON = [line.replace("disable", "enable") for line in SSH_OFF]


class AccessTest(ScriptCase):
    """Personal files only for an own build, never for a public image."""

    def setUp(self) -> None:
        super().setUp()
        self.stand_in("chroot", CHROOT_WITH_PACKAGE)
        self.wifi = self.image / "srv/aludra/configuration/secrets.json"
        self.keys = self.image / "root/.ssh/authorized_keys"
        self.shadow = self.image / "etc/shadow"
        self.shadow.parent.mkdir(parents=True)
        self.shadow.write_text(SHADOW)
        self.shadow.chmod(0o640)
        self.shadow.with_name("shadow-").write_text(SHADOW)

    def access(self, **variables: str) -> int:
        self.calls.write_text("")
        script = REPO / "build/access.sh"
        return self.run_bash(script, str(self.project), str(self.image), **variables)

    def ssh(self, lines: list[str]) -> list[str]:
        return [line.format(image=self.image) for line in lines]

    def hashes_left(self) -> list[str]:
        """Return the files of the image root that still hold the builder's password hash."""
        files = [path for path in self.image.rglob("*") if path.is_file()]
        return [str(path) for path in files if BUILDER_HASH in path.read_text(errors="replace")]

    def test_own_build_without_personal_files(self) -> None:
        status = self.access()
        self.check("a build without Wi-Fi file and without a key succeeds", status == 0, status)
        present = [path.name for path in (self.wifi, self.keys) if path.exists()]
        self.check("... and the image holds neither of the two files", present == [], present)
        root = self.shadow.read_text().splitlines()[0]
        self.check(
            "without ROOT_PW root has no password: there is no known default",
            root.startswith("root:*:") and self.hashes_left() == [],
            (root, self.hashes_left()),
        )
        self.check(
            "... and without a key the SSH server is off",
            self.recorded() == self.ssh(SSH_OFF),
            self.recorded(),
        )

    def test_own_build_with_personal_files(self) -> None:
        self.personal_files()
        status = self.access(ROOT_PW="eigenes-passwort")
        stored = json.loads(self.wifi.read_text())["wifi"] if self.wifi.exists() else None
        copied = status == 0 and stored == STORED_WIFI and self.keys.read_text() == KEY
        self.check("own build: Wi-Fi and key are in the image", copied, (status, stored))
        handed = list((self.image / "tmp").glob("*"))
        self.check("... and the Wi-Fi file itself is not left in the image", handed == [], handed)
        modes = [
            oct(path.stat().st_mode & 0o777) for path in (self.wifi, self.keys.parent, self.keys)
        ]
        self.check("... readable by root only", modes == ["0o600", "0o700", "0o600"], modes)
        expected = [f"chroot {self.image} chpasswd", "root:eigenes-passwort", *self.ssh(SSH_ON)]
        self.check(
            "ROOT_PW is set, and with a key the SSH server runs",
            self.recorded()[-4:] == expected,
            self.recorded(),
        )

    def test_wifi_file_without_a_network(self) -> None:
        (self.project / "card-template/aludra-wifi.txt").write_text("# nothing in it\n")
        status = self.access()
        self.check(
            "a Wi-Fi file without a network stops the build and leaves no credentials",
            status != 0 and not self.wifi.exists(),
            status,
        )

    def test_the_name_of_the_first_version_is_not_read(self) -> None:
        (self.project / "card-template/wlan.txt").write_text(WIFI.replace("password", "passwort"))
        status = self.access()
        self.check(
            "card-template/wlan.txt goes into no image (the device reads it on a card only)",
            status == 0 and not self.wifi.exists(),
            status,
        )

    def test_public_image(self) -> None:
        self.personal_files()
        self.access()  # an own build ran before: the image root is reused between builds
        self.check("before: personal files in the image", self.wifi.exists() and self.keys.exists())
        status = self.access(PUBLIC="1")
        left = [path.name for path in (self.wifi, self.keys) if path.exists()]
        self.check(
            "PUBLIC=1: neither Wi-Fi nor key, not even from the run before",
            status == 0 and left == [],
            (status, left),
        )
        everything = [path for path in self.image.rglob("*") if path.is_file()]
        leaking = [path for path in everything if "erfundenes-passwort" in path.read_text()]
        self.check("... and no file of the image holds the password", leaking == [], leaking)
        self.check(
            "PUBLIC=1: no password is set and the SSH server is off",
            self.recorded() == self.ssh(SSH_OFF),
            self.recorded(),
        )

    def test_public_image_drops_the_hash_of_the_builder(self) -> None:
        status = self.access(PUBLIC="1")
        lines = self.shadow.read_text().splitlines()
        self.check(
            "PUBLIC=1 after an own build with ROOT_PW: the hash field of root is exactly '*'",
            status == 0 and lines[0].split(":")[:3] == ["root", "*", "20000"],
            (status, lines[0]),
        )
        self.check(
            "... no file holds the builder's hash, not the shadow tools' backup copy either",
            self.hashes_left() == [] and not self.shadow.with_name("shadow-").exists(),
            self.hashes_left(),
        )
        self.check(
            "... the other accounts are untouched and the mode stays 0640",
            lines[1:] == SHADOW.splitlines()[1:]
            and oct(self.shadow.stat().st_mode & 0o777) == "0o640",
            lines,
        )

    def test_locking_without_a_root_entry_stops(self) -> None:
        self.shadow.write_text("daemon:*:20000:0:99999:7:::\n")
        status = self.access(PUBLIC="1")
        self.check("a shadow file without root: stops", status != 0, status)
        self.shadow.unlink()
        status = self.access(PUBLIC="1")
        self.check("no shadow file at all: stops", status != 0, status)

    def test_contradictions(self) -> None:
        status = self.access(PUBLIC="1", ROOT_PW="geheim")
        self.check("PUBLIC=1 with ROOT_PW: stops", status != 0 and self.recorded() == [], status)
        status = self.access(PUBLIC="ja")
        self.check("PUBLIC=ja (neither 0 nor 1): stops", status != 0 and self.recorded() == [])

    def test_build_script_leaves_access_to_this_script(self) -> None:
        # That build.sh calls this script after rootfs.sh, with PUBLIC, and enables no SSH unit,
        # and that PUBLIC=1 empties the work folder: tests/build/test_build_script.py runs it.
        code = build_code()
        build = "\n".join(code)
        own = [word for word in ("chpasswd", "authorized_keys", "ROOT_PW:-") if word in build]
        self.check_text(
            "build.sh sets neither password nor key itself", own == [], own, why=NOWHERE
        )
        names = ("aludra-wifi.txt", "wlan.txt", "/src/card-template/")
        copying = [line for line in code if "mcopy" in line and any(n in line for n in names)]
        unguarded = [line for line in copying if '"$PUBLIC" = 0' not in line]
        self.check_text(
            "build.sh puts the Wi-Fi file on the card only under PUBLIC=0",
            len(copying) == 1 and unguarded == [],
            copying,
            why="the part that fills the photo partition needs mtools and a disk image",
        )
        self.check_text(
            "... and writes no credentials itself", "secrets.json" not in build, why=NOWHERE
        )


class SshServerTest(CheckCase):
    """The SSH server of the image takes keys only, whatever Debian's own file says."""

    def test_keys_only(self) -> None:
        text = (ROOTFS / "etc/ssh/sshd_config.d/aludra.conf").read_text(encoding="utf-8")
        settings = dict(
            line.split(maxsplit=1)
            for line in text.splitlines()
            if line and not line.startswith("#")
        )
        expected = {
            "PasswordAuthentication": "no",
            "KbdInteractiveAuthentication": "no",
            "PermitRootLogin": "prohibit-password",
        }
        self.check(
            "no password, neither asked directly nor through PAM", settings == expected, settings
        )

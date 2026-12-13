"""Whom the sealed system trusts with an update (update/trust.py): the keyring and the signer.

The keyring is put together from files of the test. Whether OpenSSL can read a file is the test
of update/trust.py itself (Python's ssl). Real certificates, CRLs and RAUC meet it in
tests/build/test_update_signature.py. Who signed a mounted bundle is asked of a stand-in for
RAUC, with the mount table and the block devices of the kernel as files of the test.
"""

from __future__ import annotations

import base64
import contextlib
import io
import subprocess
from unittest import mock

from tests.lib.checks import CheckCase
from tests.lib.temp import temp_dir
from tests.system.test_update_grubenv import load

trust = load("trust")
MOUNT_POINT = "/run/rauc/mnt/bundle"


def pem(kind: str, content: bytes) -> str:
    """Return bytes as PEM text."""
    lines = base64.b64encode(content).decode()
    body = "\n".join(lines[i : i + 64] for i in range(0, len(lines), 64))
    return f"-----BEGIN {kind}-----\n{body}\n-----END {kind}-----\n"


CERTIFICATE = pem("CERTIFICATE", b"\x30\x03\x02\x01\x01")
CRL = pem("X509 CRL", b"\x30\x00")


class KeyringTest(CheckCase):
    """assemble: the factory certificates always, own ones only when OpenSSL reads them."""

    def setUp(self) -> None:
        folder = temp_dir(self)
        self.factory, self.own, self.keyring = folder / "factory", folder / "own", folder / "k.pem"
        self.factory.mkdir()
        (self.factory / "aludra-root.pem").write_text("root of the project\n")
        (self.factory / "aludra-root.crl.pem").write_text("its CRL")
        (self.factory / "notes.txt").write_text("not a .pem\n")
        self.said = io.StringIO()

    def assemble(self, readable: set[str] | None = None) -> str:
        """Put the keyring together. `readable`: the own files OpenSSL could read."""
        allowed = readable or set()
        openssl = mock.patch.object(trust, "readable", lambda path: path.name in allowed)
        with openssl, contextlib.redirect_stderr(self.said):
            done = trust.assemble(self.factory, self.own, self.keyring)
        self.check("assemble succeeds", done == 0)
        return self.keyring.read_text()

    def test_the_factory_certificates_without_an_own_folder(self) -> None:
        self.check(
            "the .pem files in the order of their names, each ending a line",
            self.assemble() == "its CRL\nroot of the project\n",
            self.keyring.read_text(),
        )
        self.check("no own part", self.keyring.with_name("own.pem").read_text() == "")
        self.check("no .new left", not self.keyring.with_name("k.pem.new").exists())

    def test_own_certificates_of_the_developer_option(self) -> None:
        self.own.mkdir()
        (self.own / "mine.pem").write_text(CERTIFICATE + CRL)
        (self.own / "broken.pem").write_text("-----BEGIN CERTIFICATE-----\nMIIgarbage\n")
        (self.own / "lonely.pem").write_text(CERTIFICATE)
        text = self.assemble({"mine.pem", "lonely.pem"})
        self.check("the own ones after those of the factory", text.startswith("its CRL\nroot"))
        self.check("a readable own file is trusted", CRL in text and CERTIFICATE in text)
        self.check("a broken one is left out", "MIIgarbage" not in text, text)
        self.check(
            "the own part alone beside it",
            self.keyring.with_name("own.pem").read_text() == CERTIFICATE + CERTIFICATE + CRL,
        )
        said = self.said.getvalue()
        self.check("... and the journal says so", "left out" in said and "broken.pem" in said, said)
        self.check(
            "an own root without a CRL is trusted, with a warning",
            "lonely.pem carries no CRL" in said and "mine.pem carries" not in said,
            said,
        )

    def test_without_any_keys_the_keyring_is_empty(self) -> None:
        for path in self.factory.iterdir():
            path.unlink()
        self.check("empty: RAUC takes no bundle", self.assemble() == "")

    def test_openssl_reads_what_it_can(self) -> None:
        folder = temp_dir(self)
        broken = "-----BEGIN CERTIFICATE-----\nMIIgarbage\n-----END CERTIFICATE-----\n"
        (folder / "garbage.pem").write_text(broken)
        (folder / "text.pem").write_text("hello\n")
        self.check("broken base64 is unreadable", not trust.readable(folder / "garbage.pem"))
        self.check("no certificate: it trusts nothing", not trust.readable(folder / "text.pem"))
        self.check("a file that is not there", not trust.readable(folder / "missing.pem"))


class SignerTest(CheckCase):
    """signed_by_own: `rauc info` with the own part of the keyring, on the mounted bundle."""

    def setUp(self) -> None:
        self.kernel = temp_dir(self)
        self.keyring = self.kernel / "rauc/keyring.pem"
        self.keyring.parent.mkdir()
        self.keyring.with_name("own.pem").write_text(CERTIFICATE + CRL)
        mounts = self.kernel / "mountinfo"
        mounts.write_text(
            f"36 25 253:1 / {MOUNT_POINT} ro,relatime shared:1 - squashfs /dev/dm-1 ro\n"
        )
        (self.kernel / "dev/253:1/slaves/loop0").mkdir(parents=True)
        (self.kernel / "block/loop0/loop").mkdir(parents=True)
        (self.kernel / "block/loop0/loop/backing_file").write_text("/run/updates/b.raucb\n")
        places = {"MOUNTS": mounts, "BLOCK": self.kernel / "dev", "LOOPS": self.kernel / "block"}
        places["STREAMED"] = self.kernel / "streamed"
        for name, value in places.items():
            patch = mock.patch.object(trust, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.asked: list[list[str]] = []
        self.verifies = True

    def rauc(self, words: list[str]) -> subprocess.CompletedProcess[str]:
        """Answer `rauc info` as RAUC would: verified under the own root or not."""
        self.asked.append(words)
        return subprocess.CompletedProcess(words, 0 if self.verifies else 1, "", "")

    def own(self) -> bool:
        with contextlib.redirect_stderr(io.StringIO()):
            return bool(trust.signed_by_own(MOUNT_POINT, self.keyring, self.rauc))

    def test_the_file_behind_the_loop_device(self) -> None:
        self.check("signed under the own root", self.own())
        own = self.keyring.with_name("own.pem")
        self.check(
            "asked with the own part only, of the file RAUC mounted",
            self.asked == [["rauc", f"--keyring={own}", "info", "/run/updates/b.raucb"]],
            self.asked,
        )
        self.verifies = False
        self.check("not verified under it: the project's", not self.own())

    def test_streamed_through_nbd(self) -> None:
        loop = self.kernel / "dev/253:1/slaves/loop0"
        loop.rename(loop.with_name("nbd0"))
        self.check("without the address noted: the project's", not self.own() and not self.asked)
        (self.kernel / "streamed").write_text("http://10.0.2.2:8000/b.raucb\n")
        self.check(
            "with it: asked", self.own() and self.asked[0][-1] == "http://10.0.2.2:8000/b.raucb"
        )

    def test_what_cannot_be_found_counts_as_the_project(self) -> None:
        self.check(
            "another mount point", not trust.signed_by_own("/elsewhere", self.keyring, self.rauc)
        )
        self.check("RAUC not asked", self.asked == [])
        self.keyring.with_name("own.pem").write_text("")
        self.check("no own root: the project's", not self.own() and self.asked == [])

    def test_as_a_program(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            self.check("exit 2 without a command", trust.main(["nothing"]) == 2)
            self.check(
                "no own root: exit 1",
                trust.main(["own", MOUNT_POINT, str(temp_dir(self) / "k.pem")]) == 1,
            )

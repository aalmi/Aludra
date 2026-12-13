"""Signed bundles as a device checks them: real RAUC, real OpenSSL, throwaway keys.

build/update-keys.sh makes the keys (a root of the project, one of an owner, one of a stranger),
build/bundle.sh the bundles with a small image, and `rauc info` checks them with the options of
[keyring] in /etc/rauc/system.conf, against a keyring update/trust.py put together. faketime
gives RAUC a wrong clock. Installing needs dm-verity, which a container lacks: that, and the
handlers with what RAUC hands them, the VM does (build/vm-check.sh signature). Needs rauc,
mksquashfs, OpenSSL 3 and faketime. Without them (a Mac) it runs in the tools container.
"""

from __future__ import annotations

import configparser
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import ModuleType
from unittest import mock

from tests.lib import kernel_route
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO

KEYS = REPO / "build/update-keys.sh"
BUNDLE = REPO / "build/bundle.sh"
CHECK_KEYS = REPO / "build/check-update-keys.sh"
UPDATE = REPO / "build/sealed/rootfs/usr/local/lib/aludra/update"
SYSTEM_CONF = REPO / "build/sealed/rootfs/etc/rauc/system.conf"
PASSPHRASE = {"ALUDRA_ROOT_PASSPHRASE": "throwaway"}
VERIFIED = "Verified inline signature"


def available() -> bool:
    """Tell whether RAUC, mksquashfs, faketime and OpenSSL 3 or newer are here."""
    if not all(shutil.which(name) for name in ("rauc", "mksquashfs", "faketime", "openssl")):
        return False
    version = subprocess.run(["openssl", "version"], capture_output=True, text=True, check=False)
    return re.match(r"OpenSSL [3-9]\.", version.stdout) is not None


def update_module(name: str) -> ModuleType:
    """Load a file of update/ (the files import each other by name, as on the device)."""
    if str(UPDATE) not in sys.path:
        sys.path.insert(0, str(UPDATE))
    path = UPDATE / (name if (UPDATE / name).is_file() else f"{name}.py")
    loader = importlib.machinery.SourceFileLoader(f"signature_{name}", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def run(*command: str | Path, **variables: str) -> subprocess.CompletedProcess[str]:
    """Run a program with more variables in its environment. Keep what it printed."""
    environment = os.environ | PASSPHRASE | variables
    words = [str(word) for word in command]
    return subprocess.run(words, capture_output=True, text=True, check=False, env=environment)


class Signed(CheckCase):
    """Keys, bundles and keyrings made once for all tests of the class."""

    work: Path
    trust: ModuleType

    @classmethod
    def setUpClass(cls) -> None:
        cls.work = Path(tempfile.mkdtemp(prefix="aludra-signature-"))
        cls.trust = update_module("trust")
        for name in ("project", "owner", "stranger"):
            cls.keys(name, "root", name)
            cls.keys(name, "signing", name)
        cls.keys("project", "signing", "old")
        image = cls.work / "small.img"
        image.write_bytes(os.urandom(1024 * 1024))
        (cls.work / "small.roothash").write_text("e" * 64 + "\n")
        for name, signer, version in (
            ("p-1.3", "project/signing-project", "1.3"),
            ("p-old", "project/signing-old", "1.3"),
            ("s-1.3", "stranger/signing-stranger", "1.3"),
            ("o-0.1", "owner/signing-owner", "0.1"),
        ):
            cls.bundle(name, signer, version)
        factory = cls.work / "factory"
        factory.mkdir()
        shutil.copy(cls.work / "project/root.pem", factory / "aludra-root.pem")
        shutil.copy(cls.work / "project/root.crl.pem", factory / "aludra-root.crl.pem")

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.work, ignore_errors=True)

    @classmethod
    def keys(cls, folder: str, *words: str) -> None:
        made = run("bash", KEYS, words[0], cls.work / folder, *words[1:])
        if made.returncode:
            raise RuntimeError(made.stdout + made.stderr)

    @classmethod
    def bundle(cls, name: str, signer: str, version: str, **variables: str) -> int:
        content = (cls.work / "small.img", cls.work / "small.roothash")
        signing = (cls.work / f"{signer}.pem", cls.work / f"{signer}.key")
        made = run(
            "bash", BUNDLE, *content, version, *signing, cls.work / f"{name}.raucb", **variables
        )
        return made.returncode

    def keyring(self, *own: Path, factory: Path | None = None) -> Path:
        """Put the keyring together as update/prepare does. Return it."""
        folder = Path(tempfile.mkdtemp(dir=self.work))
        (folder / "own").mkdir()
        for index, path in enumerate(own):
            shutil.copy(path, folder / "own" / f"{index}-{path.name}")
        with contextlib.redirect_stderr(io.StringIO()):
            self.trust.assemble(factory or self.work / "factory", folder / "own", folder / "k.pem")
        return folder / "k.pem"

    def info(self, name: str, keyring: Path, clock: str = "") -> str:
        """Return what `rauc info` says of a bundle, checked as a device checks it."""
        parser = configparser.ConfigParser()
        parser.read(SYSTEM_CONF, encoding="utf-8")
        options = "".join(f"{k}={v}\n" for k, v in parser["keyring"].items() if k != "path")
        conf = keyring.with_suffix(".conf")
        conf.write_text(
            "[system]\ncompatible=aludra-baytrail\nbootloader=noop\n\n"
            f"[keyring]\npath={keyring}\n{options}"
        )
        command = ["rauc", f"--conf={conf}", "info", str(self.work / f"{name}.raucb")]
        done = run(*(["faketime", clock] if clock else []), *command)
        return done.stdout + done.stderr


class SignatureTest(Signed):
    """Whom a device trusts: the root of the project with its CRL, and an own root."""

    def test_signed_by_the_project_is_taken(self) -> None:
        said = self.info("p-1.3", self.keyring())
        self.check("verified", VERIFIED in said, said)

    def test_a_stranger_is_refused(self) -> None:
        said = self.info("s-1.3", self.keyring())
        self.check(
            "refused", VERIFIED not in said and "signature verification failed" in said, said
        )

    def test_a_changed_signature_is_refused(self) -> None:
        changed = self.work / "p-changed.raucb"
        data = bytearray((self.work / "p-1.3.raucb").read_bytes())
        data[-200] ^= 0xFF
        changed.write_bytes(bytes(data))
        said = self.info("p-changed", self.keyring())
        self.check("refused", VERIFIED not in said, said)

    def test_a_revoked_signing_key_is_refused(self) -> None:
        self.check("taken before", VERIFIED in self.info("p-old", self.keyring()))
        revoked = self.work / "revoked"
        shutil.copytree(self.work / "project", revoked)
        self.check(
            "revoked",
            run("bash", KEYS, "revoke", revoked, revoked / "signing-old.pem").returncode == 0,
        )
        factory = self.work / "factory-revoked"
        factory.mkdir()
        shutil.copy(revoked / "root.pem", factory / "aludra-root.pem")
        shutil.copy(revoked / "root.crl.pem", factory / "aludra-root.crl.pem")
        said = self.info("p-old", self.keyring(factory=factory))
        self.check("refused with the new CRL", "certificate revoked" in said, said)
        self.check(
            "the other key still signs",
            VERIFIED in self.info("p-1.3", self.keyring(factory=factory)),
        )

    def test_without_crl_nothing_is_taken(self) -> None:
        factory = self.work / "factory-without-crl"
        factory.mkdir()
        shutil.copy(self.work / "project/root.pem", factory / "aludra-root.pem")
        said = self.info("p-1.3", self.keyring(factory=factory))
        self.check("refused", "unable to get certificate CRL" in said, said)

    def test_an_expired_crl_stops_every_update(self) -> None:
        factory = self.work / "factory-expired"
        factory.mkdir()
        shutil.copy(self.work / "project/root.pem", factory / "aludra-root.pem")
        command = ["openssl", "ca", "-batch", "-config", "ca.cnf", "-keyfile", "root.key"]
        command += ["-passin", "env:ALUDRA_ROOT_PASSPHRASE", "-cert", "root.pem", "-gencrl"]
        command += ["-crl_lastupdate", "20000101000000Z", "-crl_nextupdate", "20200101000000Z"]
        made = subprocess.run(
            [*command, "-out", str(factory / "aludra-root.crl.pem")],
            cwd=self.work / "project",
            capture_output=True,
            text=True,
            check=False,
            env=os.environ | PASSPHRASE,
        )
        self.check("an expired CRL made", made.returncode == 0, made.stderr)
        said = self.info("p-1.3", self.keyring(factory=factory))
        self.check("refused", "CRL has expired" in said, said)
        checked = run("bash", CHECK_KEYS, factory)
        self.check(
            "the build refuses to put it into a system", checked.returncode != 0, checked.stdout
        )

    def test_a_wrong_clock(self) -> None:
        keyring = self.keyring()
        said = self.info("p-1.3", keyring, "1999-12-01 00:00:00")
        self.check("before 2000: not yet valid", "not yet valid" in said, said)
        for clock in ("2001-06-01 00:00:00", "2030-06-01 00:00:00"):
            said = self.info("p-1.3", keyring, clock)
            self.check(f"{clock}: taken, the keys start in 2000", VERIFIED in said, said)
        said = self.info("p-1.3", keyring, f"{time.gmtime().tm_year + 6}-06-01 00:00:00")
        self.check(
            "after the five years of a signing key: refused",
            "certificate has expired" in said,
            said,
        )


class DeveloperOptionTest(Signed):
    """An own root on the data area: bundles signed under it are taken, with any version."""

    def test_an_own_root_is_trusted_beside_the_project(self) -> None:
        own = self.work / "owner/keyring.pem"
        own.write_text(
            (self.work / "owner/root.pem").read_text()
            + (self.work / "owner/root.crl.pem").read_text()
        )
        broken = self.work / "broken.pem"
        broken.write_text("-----BEGIN CERTIFICATE-----\nMIIgarbage\n-----END CERTIFICATE-----\n")
        keyring = self.keyring(own, broken)
        self.check("the own bundle is taken", VERIFIED in self.info("o-0.1", keyring))
        self.check("the project's still is", VERIFIED in self.info("p-1.3", keyring))
        self.check("a stranger's is not", VERIFIED not in self.info("s-1.3", keyring))
        self.check(
            "without the own root: refused", VERIFIED not in self.info("o-0.1", self.keyring())
        )

    def test_who_signed_as_the_handlers_ask_it(self) -> None:
        keyring = self.keyring(self.work / "owner/root.pem", self.work / "owner/root.crl.pem")
        self.info("p-1.3", keyring)  # writes the configuration of the device beside the keyring
        conf = keyring.with_suffix(".conf")

        def device_rauc(words: list[str]) -> subprocess.CompletedProcess[str]:
            # rauc as on the device, where /etc/rauc/system.conf names the options of [keyring]
            return run(words[0], f"--conf={conf}", *words[1:])

        judged = {}
        for name in ("p-1.3", "o-0.1", "s-1.3"):
            found = mock.patch.object(
                self.trust, "bundle_source", return_value=str(self.work / f"{name}.raucb")
            )
            with found, contextlib.redirect_stderr(io.StringIO()):
                judged[name] = self.trust.signed_by_own("/mnt", keyring, device_rauc)
        self.check(
            "update/trust.py: the owner's under an own root, the others not",
            judged == {"p-1.3": False, "o-0.1": True, "s-1.3": False},
            judged,
        )


class BuildTest(Signed):
    """What the build does with the keys: check them, and check every bundle against them."""

    def test_a_bundle_a_device_would_refuse_does_not_leave_the_build(self) -> None:
        keyring = self.work / "project/keyring.pem"
        keyring.write_text(
            (self.work / "project/root.pem").read_text()
            + (self.work / "project/root.crl.pem").read_text()
        )
        good = self.bundle("checked", "project/signing-project", "1.4", KEYRING=str(keyring))
        self.check(
            "signed by the project: made", good == 0 and (self.work / "checked.raucb").exists()
        )
        bad = self.bundle("refused", "stranger/signing-stranger", "1.4", KEYRING=str(keyring))
        self.check(
            "by a stranger: refused, nothing left",
            bad != 0 and not (self.work / "refused.raucb").exists(),
        )

    def test_the_keys_a_system_carries(self) -> None:
        checked = run("bash", CHECK_KEYS, self.work / "factory")
        self.check("root and CRL of update-keys.sh pass", checked.returncode == 0, checked.stderr)
        empty = self.work / "no-keys"
        empty.mkdir()
        self.check("none: an own build", run("bash", CHECK_KEYS, empty).returncode == 0)
        public = run("bash", CHECK_KEYS, empty, PUBLIC="1")
        self.check("none in a public build: refused", public.returncode != 0, public.stderr)
        alone = self.work / "root-alone"
        alone.mkdir()
        shutil.copy(self.work / "project/root.pem", alone / "aludra-root.pem")
        self.check(
            "a root without its CRL: refused", run("bash", CHECK_KEYS, alone).returncode != 0
        )

    def test_the_dates_of_the_keys(self) -> None:
        dates = {
            name: run(
                "openssl",
                "x509",
                "-in",
                self.work / f"project/{name}.pem",
                "-noout",
                "-startdate",
                "-enddate",
            ).stdout
            for name in ("root", "signing-project")
        }
        self.check(
            "valid since 1 January 2000",
            all("notBefore=Jan  1 00:00:00 2000 GMT" in d for d in dates.values()),
            dates,
        )
        crl = run(
            "openssl", "crl", "-in", self.work / "project/root.crl.pem", "-noout", "-lastupdate"
        ).stdout
        self.check("the CRL as well", "Jan  1 00:00:00 2000 GMT" in crl, crl)
        key = (self.work / "project/root.key").read_text()
        self.check("the root key is encrypted", "ENCRYPTED PRIVATE KEY" in key)


class InContainer(unittest.TestCase):
    """Runs this module in the tools container, where RAUC and faketime are."""

    def test_signature_tests_pass_in_the_container(self) -> None:
        names = [
            "test_signed_by_the_project_is_taken",
            "test_an_expired_crl_stops_every_update",
            "test_a_wrong_clock",
            "test_who_signed_as_the_handlers_ask_it",
            "test_the_keys_a_system_carries",
        ]
        kernel_route.run_in_container(self, __name__, names, namespaces=False)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Load the tests right here when RAUC is, else through the container."""
    del tests, pattern  # the suite is built from the classes
    kinds = (SignatureTest, DeveloperOptionTest, BuildTest)
    return kernel_route.suite(loader, (), kinds, InContainer, available())

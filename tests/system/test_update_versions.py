"""No step back (update/versions.py, update/pre-install): the order of versions and the floor.

pre-install runs as RAUC starts it, with the environment RAUC gives a handler and the manifest in
a folder that stands in for the mounted bundle. Whether an own root signed it is the answer of
update/trust.py, which the test gives (its own tests are in test_update_trust.py).
"""

from __future__ import annotations

import contextlib
import io
import os
from unittest import mock

from tests.lib.checks import CheckCase
from tests.lib.temp import temp_dir
from tests.system.test_update_grubenv import load

versions = load("versions")
pre_install = load("pre-install")
OLDER_THAN = (
    ("1.2", "1.3"),
    ("1.9", "1.10"),
    ("1.3~beta1", "1.3"),
    ("1.3~beta1", "1.3~beta2"),
    ("1.3", "1.3.1"),
    ("1.3", "1.3+fix"),
    ("1.3", "1.3a"),
    ("1.3a", "1.3+fix"),
    ("2026.11.30", "2026.12.1"),
    ("0.9", "1.0"),
)


class OrderTest(CheckCase):
    """Versions in the order of Debian's upstream versions."""

    def test_older_and_newer(self) -> None:
        for older, newer in OLDER_THAN:
            self.check(f"{older} < {newer}", versions.compare(older, newer) < 0)
            self.check(f"{newer} > {older}", versions.compare(newer, older) > 0)

    def test_the_same(self) -> None:
        for version in ("1.3", "01.3", "1.03"):
            self.check(f"{version} == 1.3", versions.compare(version, "1.3") == 0)

    def test_valid_and_highest(self) -> None:
        self.check("letters, digits, . + ~ -", versions.valid("1.3~beta1+fix-2"))
        self.check("no spaces, no quotes", not versions.valid("1.3 x") and not versions.valid('1"'))
        self.check(
            "not empty, not too long", not versions.valid("") and not versions.valid("1" * 65)
        )
        self.check("the highest", versions.highest("1.2", "", "1.10", "x y") == "1.10")
        self.check("none", versions.highest("", "a b") == "")


class FloorTest(CheckCase):
    """The floor: installed versions, the channel's minimum, the version of the system."""

    def setUp(self) -> None:
        self.update = temp_dir(self) / "update"
        self.system = temp_dir(self) / "system-version"

    def test_nothing_known(self) -> None:
        self.check("no floor", versions.floor(self.update, self.system) == "")
        self.check("no version failed", not versions.failed("1.0", self.update))

    def test_raised_never_lowered(self) -> None:
        for name in (versions.INSTALLED, versions.MINIMUM):
            self.check(f"{name}: 1.2 noted", versions.raise_noted(name, "1.2", self.update))
            self.check(f"{name}: 1.1 is not", not versions.raise_noted(name, "1.1", self.update))
            self.check(
                f"{name}: nonsense is not", not versions.raise_noted(name, "a b", self.update)
            )
        self.check("the floor", versions.floor(self.update, self.system) == "1.2")
        self.check("installed", versions.installed(self.update, self.system) == "1.2")
        versions.raise_noted(versions.MINIMUM, "1.5", self.update)
        self.check(
            "the channel raises the floor", versions.floor(self.update, self.system) == "1.5"
        )
        self.check(
            "... not what is installed", versions.installed(self.update, self.system) == "1.2"
        )
        self.check(
            "nothing left behind",
            sorted(p.name for p in self.update.iterdir())
            == sorted((versions.INSTALLED, versions.MINIMUM)),
        )

    def test_the_version_of_the_running_system(self) -> None:
        self.system.write_text("1.4\n")
        self.check("counts as installed", versions.installed(self.update, self.system) == "1.4")
        self.check("... and as the floor", versions.floor(self.update, self.system) == "1.4")

    def test_failed_versions(self) -> None:
        self.update.mkdir()
        (self.update / "failed-versions").write_text("1.1\n1.3~beta1\n")
        self.check("noted", versions.failed("1.3~beta1", self.update))
        self.check("others not", not versions.failed("1.3", self.update))


class PreInstallTest(CheckCase):
    """update/pre-install: the last word before RAUC writes."""

    def setUp(self) -> None:
        self.update = temp_dir(self) / "update"
        self.system = temp_dir(self) / "system-version"
        self.bundle = temp_dir(self)
        for name, value in (("UPDATE", self.update), ("SYSTEM_VERSION", self.system)):
            patch = mock.patch.object(pre_install.versions, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.signed_by_own = False
        judged = mock.patch.object(
            pre_install.trust, "signed_by_own", lambda *_: self.signed_by_own
        )
        judged.start()
        self.addCleanup(judged.stop)
        self.said = ""

    def install(self, version: str, own: bool = False, compatible: str = "aludra-baytrail") -> int:
        """Let pre-install judge a bundle. Return its exit status."""
        manifest = (
            f"[update]\ncompatible={compatible}\nversion={version}\n\n[bundle]\nformat=verity\n"
        )
        (self.bundle / "manifest.raucm").write_text(manifest)
        self.signed_by_own = own
        conf = self.bundle.parent / "system.conf"
        conf.write_text("[system]\ncompatible=aludra-baytrail\n")
        environment = {
            "RAUC_BUNDLE_MOUNT_POINT": str(self.bundle),
            "RAUC_SYSTEM_CONFIG": str(conf),
        }
        said = io.StringIO()
        with mock.patch.dict(os.environ, environment), contextlib.redirect_stderr(said):
            status = int(pre_install.main())
        self.said = said.getvalue()
        return status

    def floor(self, version: str) -> None:
        versions.raise_noted(versions.INSTALLED, version, self.update)

    def test_a_newer_version_of_the_project(self) -> None:
        self.floor("1.2")
        self.check("taken", self.install("1.3") == 0, self.said)
        self.check("the same version too (written again)", self.install("1.2") == 0, self.said)
        self.check("RAUC's journal says who signed", "signed by the project" in self.said)

    def test_no_step_back(self) -> None:
        self.floor("1.2")
        self.check("older: refused", self.install("1.1") != 0)
        self.check("... and why", "older than 1.2" in self.said, self.said)
        (self.update / versions.MINIMUM).write_text("1.5\n")
        self.check("below the channel's minimum: refused", self.install("1.4") != 0, self.said)
        self.system.write_text("2.0\n")
        self.check("below the running system: refused", self.install("1.9") != 0, self.said)

    def test_a_version_that_failed_here(self) -> None:
        self.update.mkdir()
        (self.update / "failed-versions").write_text("1.3\n")
        self.check("refused", self.install("1.3") != 0 and "failed on this device" in self.said)
        self.check("a later one is taken", self.install("1.3.1") == 0, self.said)

    def test_another_device(self) -> None:
        self.check("refused", self.install("1.3", compatible="aludra-other") != 0)
        self.check("... and why", "'aludra-other'" in self.said, self.said)

    def test_the_kind_of_device_from_the_configuration_of_rauc(self) -> None:
        conf = temp_dir(self) / "system.conf"
        conf.write_text("[system]\ncompatible=aludra-baytrail\nbootloader=grub\n")
        with mock.patch.dict(os.environ, {"RAUC_SYSTEM_CONFIG": str(conf)}):
            os.environ.pop("RAUC_SYSTEM_COMPATIBLE", None)
            self.check(
                "read from RAUC_SYSTEM_CONFIG",
                pre_install.system_compatible() == "aludra-baytrail",
            )
            conf.write_text("[system]\ncompatible=aludra-other\n")
            self.check("... whatever it names", pre_install.system_compatible() == "aludra-other")

    def test_no_usable_version(self) -> None:
        self.check("refused", self.install("1.3 beta") != 0 and "no usable version" in self.said)
        (self.bundle / "manifest.raucm").unlink()
        environment = {"RAUC_BUNDLE_MOUNT_POINT": str(self.bundle), "RAUC_SYSTEM_COMPATIBLE": "x"}
        with mock.patch.dict(os.environ, environment), contextlib.redirect_stderr(io.StringIO()):
            self.check("no manifest: refused", pre_install.main() != 0)

    def test_an_own_certificate_may_be_any_version(self) -> None:
        self.floor("1.2")
        self.update.joinpath("failed-versions").write_text("0.5\n")
        self.check(
            "older and failed, but own: taken", self.install("0.5", own=True) == 0, self.said
        )
        self.check("RAUC's journal says so", "an own certificate" in self.said, self.said)
        self.check("another device stays refused", self.install("0.5", True, "aludra-other") != 0)

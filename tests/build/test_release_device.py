"""End-to-end release acceptance on the device side with real RAUC 1.13 and OpenSSL 3.

Generates throwaway keys (build/update-keys.sh), builds signed bundles (build/release_bundle.sh)
and channel files (build/release_channels.py), serves them over HTTP with Range support, and
verifies that update/trust.py, update/check.py, update/versions.py and update/pre-install accept
valid Beta and Stabil releases and reject wrong signatures, older versions and expired channels.
"""

from __future__ import annotations

import configparser
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from types import ModuleType
from unittest import mock

from build import release_channels
from build.release_channels import BetaOffer
from tests.build.test_update_signature import available, run, update_module
from tests.lib import kernel_route
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir

KEYS = REPO / "build/update-keys.sh"
BUNDLE = REPO / "build/bundle.sh"
RELEASE_BUNDLE = REPO / "build/release_bundle.sh"
SYSTEM_CONF = REPO / "build/sealed/rootfs/etc/rauc/system.conf"
BASE_NOW = 1_796_000_000.0
DAY = 86400.0


class RangeHandler(http.server.BaseHTTPRequestHandler):
    """Serves files from `server.root` with HTTP Range support for real RAUC streaming."""

    server: RangeServer

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """Stay silent during tests."""

    def do_GET(self) -> None:
        """Serve full file or requested byte range."""
        rel = self.path.lstrip("/")
        target = (self.server.root / rel).resolve()
        if not target.is_file() or not str(target).startswith(str(self.server.root.resolve())):
            self.send_error(404)
            return
        data = target.read_bytes()
        header = self.headers.get("Range")
        if header and header.startswith("bytes="):
            start_s, end_s = header[6:].split("-", 1)
            start = int(start_s)
            end = int(end_s) if end_s else len(data) - 1
            chunk = data[start : end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            self.send_header("Content-Length", str(len(chunk)))
            self.end_headers()
            self.wfile.write(chunk)
            return
        self.send_response(200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class RangeServer(http.server.ThreadingHTTPServer):
    """HTTP server bound to loopback with a document root."""

    root: Path


def _write_rauc_conf(keyring: Path, conf: Path) -> None:
    parser = configparser.ConfigParser()
    parser.read(SYSTEM_CONF, encoding="utf-8")
    opts = "".join(f"{k}={v}\n" for k, v in parser["keyring"].items() if k != "path")
    conf.write_text(
        "[system]\ncompatible=aludra-baytrail\nbootloader=noop\n\n"
        f"[keyring]\npath={keyring}\n{opts}"
    )


class DeviceReleaseAcceptanceTest(CheckCase):
    """Real RAUC, real OpenSSL 3, real update/check.py + trust.py + versions.py + pre-install."""

    work: Path
    web: Path
    server: RangeServer
    address: str
    trust: ModuleType
    check_mod: ModuleType
    versions_mod: ModuleType
    pre_install: ModuleType
    rauc_conf: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.work = Path(tempfile.mkdtemp(prefix="aludra-release-e2e-"))
        cls.web = cls.work / "web"
        (cls.web / "bundles").mkdir(parents=True)
        (cls.web / "channels").mkdir(parents=True)
        cls.trust = update_module("trust")
        cls.check_mod = update_module("check")
        cls.versions_mod = cls.check_mod.versions
        cls.pre_install = update_module("pre-install")
        cls._build_keys_and_bundles()
        cls.server = RangeServer(("127.0.0.1", 0), RangeHandler)
        cls.server.root = cls.web
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.address = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def _build_keys_and_bundles(cls) -> None:
        for who in ("project", "stranger"):
            cls._must_run("bash", KEYS, "root", cls.work / who, who)
            cls._must_run("bash", KEYS, "signing", cls.work / who, "release")
        factory = cls.work / "factory"
        factory.mkdir()
        shutil.copy(cls.work / "project/root.pem", factory / "aludra-root.pem")
        shutil.copy(cls.work / "project/root.crl.pem", factory / "aludra-root.crl.pem")
        img = cls.work / "system.img"
        img.write_bytes(os.urandom(512 * 1024))
        roothash = cls.work / "system.roothash"
        roothash.write_text("b" * 64 + "\n")
        for ver in ("1.2", "1.3", "1.3-sec20261201"):
            cls._must_run(
                "bash",
                RELEASE_BUNDLE,
                img,
                roothash,
                ver,
                factory,
                cls.work / "project/signing-release.pem",
                cls.work / "project/signing-release.key",
                cls.web / f"bundles/aludra-{ver}.raucb",
            )
        cls._must_run(
            "bash",
            BUNDLE,
            img,
            roothash,
            "1.4",
            cls.work / "stranger/signing-release.pem",
            cls.work / "stranger/signing-release.key",
            cls.web / "bundles/stranger-1.4.raucb",
        )
        keyring = cls.work / "device-keyring.pem"
        with contextlib.redirect_stderr(io.StringIO()):
            cls.trust.assemble(factory, cls.work / "no-own", keyring)
        cls.rauc_conf = cls.work / "device-rauc.conf"
        _write_rauc_conf(keyring, cls.rauc_conf)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.work, ignore_errors=True)

    @classmethod
    def _must_run(cls, *words: str | Path) -> None:
        done = run(*words)
        if done.returncode != 0:
            raise RuntimeError(done.stdout + done.stderr)

    def setUp(self) -> None:
        channels = self.web / "channels"
        shutil.rmtree(channels, ignore_errors=True)
        channels.mkdir(parents=True)

    def _device_command(
        self, installed_urls: list[str], words: list[str], timeout: float = 60
    ) -> subprocess.CompletedProcess[str]:
        del timeout
        if words[:2] == ["systemctl", "start"]:
            return subprocess.CompletedProcess(words, 0, "", "")
        if words[:2] == ["rauc", "info"]:
            return run("rauc", f"--conf={self.rauc_conf}", *words[1:])
        if words[:2] == ["rauc", "install"]:
            installed_urls.append(words[2])
            return subprocess.CompletedProcess(words, 0, "", "")
        return subprocess.CompletedProcess(words, 1, "", "unexpected command")

    def _run_device_check(
        self, *, channel: str = "stable", installed_version: str = "", now: float = BASE_NOW
    ) -> tuple[dict[str, object], list[str]]:
        folder = temp_dir(self)
        update = folder / "update"
        update.mkdir()
        (update / "settings.json").write_text(
            json.dumps({"channel": channel, "automatic": "install"})
        )
        (update / "own-source").write_text(f"{self.address}/channels\n")
        if installed_version:
            (update / "highest-version").write_text(installed_version + "\n")
        sync = folder / "synchronized"
        sync.touch()
        installed_urls: list[str] = []
        patches = {
            "SYNCHRONIZED": sync,
            "SOURCE": folder / "none",
            "SYSTEM_CONF": self.rauc_conf,
            "STREAMED": folder / "rauc/streamed",
            "BUSY": folder / "run/busy.json",
            "LOCK": folder / "run/update.lock",
        }
        with contextlib.ExitStack() as stack:
            for name, value in patches.items():
                stack.enter_context(mock.patch.object(self.check_mod, name, value))
            stack.enter_context(
                mock.patch.object(self.versions_mod, "SYSTEM_VERSION", folder / "sys-ver")
            )
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            self.check_mod.main(
                update,
                lambda w, timeout=60: self._device_command(installed_urls, w, timeout),
                lambda: now,
                "daily",
            )
        return json.loads((update / "check.json").read_text()), installed_urls

    def test_device_accepts_released_stable_and_beta(self) -> None:
        channels = self.web / "channels"
        offer1 = BetaOffer("1.3", f"{self.address}/bundles/aludra-1.3.raucb", min_version="1.2")
        release_channels.write_beta(channels, offer1, now=BASE_NOW)
        release_channels.promote(channels, expected_version="1.3", now=BASE_NOW)
        offer2 = BetaOffer(
            "1.3-sec20261201",
            f"{self.address}/bundles/aludra-1.3-sec20261201.raucb",
            security=True,
        )
        release_channels.write_beta(channels, offer2, now=BASE_NOW)
        stable_res, stable_urls = self._run_device_check(channel="stable")
        self.check(
            "device accepts valid stable release signed by project",
            stable_res["result"] == "installed"
            and stable_res["version"] == "1.3"
            and stable_urls == [f"{self.address}/bundles/aludra-1.3.raucb"],
            (stable_res, stable_urls),
        )
        beta_res, beta_urls = self._run_device_check(channel="beta", installed_version="1.3")
        self.check(
            "device accepts newer security Beta release",
            beta_res["result"] == "installed"
            and beta_res["version"] == "1.3-sec20261201"
            and beta_res["security"] is True
            and beta_urls == [f"{self.address}/bundles/aludra-1.3-sec20261201.raucb"],
            (beta_res, beta_urls),
        )

    def test_device_rejects_expired_channel_and_accepts_after_refresh(self) -> None:
        channels = self.web / "channels"
        offer = BetaOffer("1.3", f"{self.address}/bundles/aludra-1.3.raucb", min_version="1.2")
        release_channels.write_beta(channels, offer, now=BASE_NOW)
        release_channels.promote(channels, expected_version="1.3", now=BASE_NOW)
        expired_res, expired_urls = self._run_device_check(
            channel="stable", now=BASE_NOW + 31 * DAY
        )
        self.check(
            "expired channel rejected",
            expired_res["result"] == "channel_expired" and not expired_urls,
            expired_res,
        )
        release_channels.refresh_channels(channels, now=BASE_NOW + 31 * DAY)
        refreshed_res, _ = self._run_device_check(channel="stable", now=BASE_NOW + 31 * DAY)
        self.check(
            "refreshed channel accepted again",
            refreshed_res["result"] == "installed",
            refreshed_res,
        )

    def test_device_rejects_wrong_signature(self) -> None:
        channels = self.web / "channels"
        release_channels.write_json(
            channels / "stable.json",
            {
                "version": "1.4",
                "url": f"{self.address}/bundles/stranger-1.4.raucb",
                "security": False,
                "notes": [],
                "min_version": "1.3",
                "expires": release_channels.format_utc(BASE_NOW + 30 * DAY),
            },
        )
        bad_sig, bad_urls = self._run_device_check(channel="stable", installed_version="1.3")
        self.check(
            "wrong signature rejected by real RAUC info",
            bad_sig["result"] == "refused" and not bad_urls,
            bad_sig,
        )

    def test_device_rejects_older_version(self) -> None:
        channels = self.web / "channels"
        release_channels.write_json(
            channels / "stable.json",
            {
                "version": "1.2",
                "url": f"{self.address}/bundles/aludra-1.2.raucb",
                "security": False,
                "notes": [],
                "min_version": "1.2",
                "expires": release_channels.format_utc(BASE_NOW + 30 * DAY),
            },
        )
        older_res, older_urls = self._run_device_check(channel="stable", installed_version="1.3")
        self.check(
            "older version rejected by update/check.py",
            older_res["result"] == "up_to_date" and not older_urls,
            older_res,
        )
        update = temp_dir(self) / "update"
        self.versions_mod.raise_noted(self.versions_mod.INSTALLED, "1.3", update)
        with mock.patch.object(self.pre_install.versions, "UPDATE", update):
            why = self.pre_install.refusal(
                {"compatible": "aludra-baytrail", "version": "1.2"}, "aludra-baytrail", True
            )
        self.check(
            "older version also rejected by update/pre-install",
            bool(re.search(r"older than 1\.3", why)),
            why,
        )


class InContainer(unittest.TestCase):
    """Runs the real RAUC device-acceptance tests inside the tools container on macOS."""

    def test_release_acceptance_passes_in_the_container(self) -> None:
        names = [
            "test_device_accepts_released_stable_and_beta",
            "test_device_rejects_expired_channel_and_accepts_after_refresh",
            "test_device_rejects_wrong_signature",
            "test_device_rejects_older_version",
        ]
        kernel_route.run_in_container(self, __name__, names, namespaces=False)


def load_tests(
    loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None
) -> unittest.TestSuite:
    """Run real RAUC acceptance tests right here when RAUC is present, else in the container."""
    del tests, pattern
    return kernel_route.suite(loader, (), DeviceReleaseAcceptanceTest, InContainer, available())

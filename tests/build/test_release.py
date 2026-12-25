"""Pure-Python tests for release channels and security assessment."""

from __future__ import annotations

import json
from pathlib import Path

from build import release_channels, release_security
from build.release_channels import BetaOffer
from build.release_security import AssessOptions
from tests.lib.checks import CheckCase
from tests.lib.temp import temp_dir

BASE_NOW = 1_796_000_000.0
DAY = 86400.0


class ChannelLogicTest(CheckCase):
    """Version parsing, Beta/Stabil channels, promotion, refresh, stop and release notes."""

    def test_tag_and_version_parsing(self) -> None:
        self.check(
            "standard tag",
            release_channels.parse_version("v1.3")
            == {
                "version": "1.3",
                "tag": "v1.3",
                "asset_version": "1.3",
                "bundle_name": "aludra-1.3.raucb",
                "install_name": "aludra-install-1.3.img.xz",
            },
        )
        beta = release_channels.parse_version("refs/tags/v1.4-beta1")
        self.check(
            "beta tag maps -beta to ~beta in version while asset stays URL-safe",
            beta["version"] == "1.4~beta1" and beta["bundle_name"] == "aludra-1.4-beta1.raucb",
            beta,
        )
        with self.assertRaises(ValueError):
            release_channels.parse_version("not-a-version")

    def test_beta_manual_promotion_refresh_and_monotonic_guard(self) -> None:
        channels = temp_dir(self) / "channels"
        offer = BetaOffer(
            "1.3",
            "https://example.invalid/aludra-1.3.raucb",
            notes=("update.notes.1-3",),
            min_version="1.2",
        )
        ptr = release_channels.write_beta(channels, offer, now=BASE_NOW)
        self.check(
            "beta written with min_version",
            ptr["version"] == "1.3" and ptr["min_version"] == "1.2",
        )
        with self.assertRaises(ValueError):
            old = BetaOffer("1.2", "https://example.invalid/old.raucb")
            release_channels.write_beta(channels, old, now=BASE_NOW)
        promoted = release_channels.promote(channels, expected_version="1.3", now=BASE_NOW + DAY)
        self.check(
            "manual promotion writes stable.json",
            promoted["promoted"] and (channels / "stable.json").is_file(),
        )
        before = json.loads((channels / "stable.json").read_text())["expires"]
        refreshed = release_channels.refresh_channels(channels, now=BASE_NOW + 10 * DAY)
        after = json.loads((channels / "stable.json").read_text())["expires"]
        self.check(
            "daily refresh extends expires",
            refreshed == ["stable.json", "beta.json"] and after > before,
        )

    def test_security_auto_promotion_after_three_days_and_stop(self) -> None:
        channels = temp_dir(self) / "channels"
        release_channels.write_beta(
            channels, BetaOffer("1.3", "https://example.invalid/1.3.raucb"), now=BASE_NOW
        )
        release_channels.promote(channels, now=BASE_NOW)
        sec1 = BetaOffer("1.3-sec20261201", "https://example.invalid/sec.raucb", security=True)
        release_channels.write_beta(channels, sec1, now=BASE_NOW)
        early = release_channels.promote(channels, auto_security=True, now=BASE_NOW + 2 * DAY)
        self.check(
            "waits 3 full days",
            not early["promoted"] and early["reason"] == "waiting_three_days",
        )
        done = release_channels.promote(channels, auto_security=True, now=BASE_NOW + 3 * DAY)
        self.check(
            "auto-promotes after 3 days",
            done["promoted"] and done["version"] == "1.3-sec20261201",
        )
        sec2 = BetaOffer("1.3-sec20261208", "https://example.invalid/sec2.raucb", security=True)
        release_channels.write_beta(channels, sec2, now=BASE_NOW + 8 * DAY)
        stopped = release_channels.stop_beta(channels, now=BASE_NOW + 9 * DAY)
        self.check("stop reverts beta to stable", stopped["reverted_to"] == "1.3-sec20261201")
        after = release_channels.promote(channels, auto_security=True, now=BASE_NOW + 15 * DAY)
        self.check("stopped version is not promoted", not after["promoted"])

    def test_security_update_of_a_beta_release_waits_for_the_publisher(self) -> None:
        channels = temp_dir(self) / "channels"

        def beta(version: str, *, security: bool = False) -> None:
            url = f"https://example.invalid/{version}.raucb"
            offer = BetaOffer(version, url, security=security)
            release_channels.write_beta(channels, offer, now=BASE_NOW)

        def later() -> dict[str, object]:
            return release_channels.promote(channels, auto_security=True, now=BASE_NOW + 9 * DAY)

        beta("1.3~beta1-sec20261130", security=True)
        self.check("nothing on stable yet: it waits", later()["reason"] == "release_not_on_stable")
        beta("1.3")
        release_channels.promote(channels, now=BASE_NOW)
        beta("1.4~beta1")
        beta("1.4~beta1-sec20261201", security=True)
        waiting = later()
        stable = json.loads((channels / "stable.json").read_text())["version"]
        self.check(
            "a release that is on beta only does not reach stable with its security update",
            waiting["reason"] == "release_not_on_stable" and stable == "1.3",
            (waiting, stable),
        )
        release_channels.promote(channels, now=BASE_NOW)
        beta("1.4~beta1-sec20261208.2", security=True)
        self.check("once the publisher promoted it, the next one does", later()["promoted"])
        beta("1.4", security=False)
        beta("1.4-sec20261215", security=True)
        self.check("the final version is another release", not later()["promoted"])

    def test_release_notes_include_licences_and_developer_option(self) -> None:
        text = release_channels.release_notes("1.3", "v1.3", "example/aludra", security=False)
        required = (
            "GPL-3.0-or-later",
            "TRADEMARKS.md",
            "debian-sources.tar",
            "build/update-keys.sh",
            "## Licences and source code",
        )
        for token in (*required, "own-keys"):
            self.check(f"notes mention {token}", token in text)


class SecurityLogicTest(CheckCase):
    """Debian security update detection, 7-day cadence, urgent CVE bypass and snapshot pin."""

    def _fixtures(self) -> tuple[Path, Path, Path, Path]:
        folder = temp_dir(self)
        channels = folder / "channels"
        release_channels.write_beta(
            channels, BetaOffer("1.3", "https://example.invalid/1.3.raucb"), now=BASE_NOW
        )
        release_channels.promote(channels, now=BASE_NOW)
        packages = folder / "packages.txt"
        packages.write_text(
            "# Debian trixie, snapshot.debian.org 20261124T000000Z\n"
            "openssl 3.5.0-1 source openssl 3.5.0-1 built-using \n"
            "base-files 13.8 source base-files 13.8 built-using \n"
        )
        index = folder / "Packages"
        index.write_text(
            "Package: openssl\nVersion: 3.5.0-2+deb13u1\nSource: openssl\n\n"
            "Package: unused-pkg\nVersion: 9.9-1\n\n"
        )
        tracker = folder / "tracker.json"
        tracker.write_text("{}")
        return channels, packages, index, tracker

    def test_weekly_cadence_holds_ordinary_updates(self) -> None:
        channels, packages, index, tracker = self._fixtures()
        opts = AssessOptions(index_paths=(index,), tracker_path=tracker, now=BASE_NOW)
        first = release_security.assess(packages, channels, opts)
        self.check(
            "first security update builds immediately",
            first["build_security"]
            and first["version"].startswith("1.3-sec")
            and first["updates_count"] == 1,
            first,
        )
        sec = BetaOffer(first["version"], "https://example.invalid/sec.raucb", security=True)
        release_channels.write_beta(channels, sec, now=BASE_NOW)
        opts_soon = AssessOptions(
            index_paths=(index,), tracker_path=tracker, now=BASE_NOW + 2 * DAY
        )
        within_week = release_security.assess(packages, channels, opts_soon)
        self.check(
            "non-urgent update waits for 7-day cadence",
            not within_week["build_security"] and within_week["reason"] == "weekly_cadence",
            within_week,
        )

    def test_urgent_cve_bypasses_weekly_cadence(self) -> None:
        channels, packages, index, tracker = self._fixtures()
        sec = BetaOffer("1.3-sec20261130", "https://example.invalid/sec.raucb", security=True)
        release_channels.write_beta(channels, sec, now=BASE_NOW)
        tracker_data = {
            "openssl": {
                "CVE-2026-9999": {
                    "description": "Critical issue",
                    "releases": {"trixie": {"urgency": "high", "fixed_version": "3.5.0-2+deb13u1"}},
                }
            }
        }
        tracker.write_text(json.dumps(tracker_data))
        opts = AssessOptions(index_paths=(index,), tracker_path=tracker, now=BASE_NOW + 2 * DAY)
        urgent = release_security.assess(packages, channels, opts)
        self.check(
            "high-urgency CVE bypasses 7-day cadence",
            urgent["build_security"]
            and urgent["reason"] == "urgent_cve"
            and urgent["urgent_cves"] == ["CVE-2026-9999"],
            urgent,
        )

    def _stopped(self, version: str) -> tuple[Path, Path, Path, Path]:
        """Return the fixtures after `version`, which held openssl 3.5.0-2+deb13u1, was stopped."""
        security = "-sec" in version
        channels, packages, index, tracker = self._fixtures()
        held = packages.read_text().replace("3.5.0-1", "3.5.0-2+deb13u1")
        (channels / "packages.txt").write_text(held)
        offer = BetaOffer(version, "https://example.invalid/new.raucb", security=security)
        release_channels.write_beta(channels, offer, now=BASE_NOW)
        release_channels.stop_beta(channels, now=BASE_NOW)
        aside = channels / "stopped-packages.txt"
        kept = aside.is_file() and aside.read_text() == held
        self.check("the list of a stopped security update is set aside", kept == security)
        return channels, packages, index, tracker

    def test_a_stopped_security_update_is_not_built_again(self) -> None:
        version = release_security.next_security_version(temp_dir(self), BASE_NOW)
        version = version.replace("1.0", "1.3")
        channels, packages, index, tracker = self._stopped(version)

        def assessed(days: int, *, force: bool = False) -> dict[str, object]:
            now = BASE_NOW + days * DAY
            opts = AssessOptions(index_paths=(index,), tracker_path=tracker, now=now, force=force)
            return release_security.assess(packages, channels, opts)

        later = assessed(8)
        self.check("not a week later", later["reason"] == "stopped" and not later["build_security"])
        again = release_channels.stop_beta(channels, now=BASE_NOW)
        self.check("stopping once more stops nothing", again["stopped_version"] == "", again)
        self.check("and forgets nothing", assessed(8)["reason"] == "stopped")
        forced = assessed(0, force=True)
        self.check(
            "forced on the same day it gets a version of its own",
            forced["build_security"] and forced["version"] == f"{version}.2",
            forced,
        )
        release = BetaOffer("1.4~beta1", "https://example.invalid/1.4.raucb")
        release_channels.write_beta(channels, release, now=BASE_NOW)
        release_channels.stop_beta(channels, now=BASE_NOW)
        self.check("a release stopped after it changes nothing", assessed(8)["reason"] == "stopped")
        listed = channels / "stopped-packages.txt"
        full = listed.read_text()
        listed.write_text("base-files 13.8 source base-files 13.8 built-using \n")
        self.check("nor a package it no longer had", assessed(8)["reason"] == "stopped")
        listed.write_text(full)
        index.write_text("Package: openssl\nVersion: 3.5.0-2+deb13u2\nSource: openssl\n\n")
        self.check("something newer is built", assessed(8)["reason"] == "weekly_due")

    def test_a_stopped_release_holds_back_no_security_update(self) -> None:
        channels, packages, index, tracker = self._stopped("1.4~beta1")
        opts = AssessOptions(index_paths=(index,), tracker_path=tracker, now=BASE_NOW)
        found = release_security.assess(packages, channels, opts)
        self.check(
            "stable gets its update",
            found["build_security"] and str(found["version"]).startswith("1.3-sec"),
            found,
        )

    def test_apply_snapshot_changes_only_debian_snapshot(self) -> None:
        pins = temp_dir(self) / "pins.env"
        pins.write_text("DEBIAN_IMAGE=debian:trixie@sha256:abc\nDEBIAN_SNAPSHOT=20261124T000000Z\n")
        release_security.apply_snapshot(pins, "20261201T031700Z")
        expected = "DEBIAN_IMAGE=debian:trixie@sha256:abc\nDEBIAN_SNAPSHOT=20261201T031700Z\n"
        self.check("only snapshot updated", pins.read_text() == expected)
        with self.assertRaises(ValueError):
            release_security.apply_snapshot(pins, "not-a-timestamp")

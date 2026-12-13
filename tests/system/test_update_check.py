"""The daily look into the update channel (update/check.py), against a web server of the test.

The server on the loopback stands in for GitHub and serves the channels. RAUC is a stand-in that
answers `rauc info` and `rauc install` as the test says (tests/system/update_check_support.py).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from unittest import mock

from tests.lib.temp import temp_dir
from tests.system.update_check_support import DAY, NOW, CheckSetup, check


class CheckTest(CheckSetup):
    """A device with its data area, a server with its channels, RAUC as a stand-in."""

    def test_a_newer_version_is_written(self) -> None:
        self.offer()
        found = self.look()
        bundle = f"{self.address}/aludra-1.3.raucb"
        self.check("written", found["result"] == "installed" and self.status == 0, found)
        self.check("the address relative to the channel", self.written() == [bundle], self.calls)
        self.check(
            "RAUC read the signed bundle first, started for keyring and NBD",
            self.calls[:2]
            == [
                ["systemctl", "start", "rauc.service"],
                ["rauc", "info", "--output-format=json", bundle],
            ],
            self.calls,
        )
        self.check(
            "what the page will show",
            found | {"at": 0}
            == {
                "result": "installed",
                "channel": "stable",
                "version": "1.3",
                "security": True,
                "notes": ["update.notes.1-3"],
                "at": 0,
            },
            found,
        )
        self.check(
            "the address noted while RAUC streams it, for update/trust.py",
            self.streamed == bundle + "\n" and not check.STREAMED.exists(),
        )
        self.check(
            "the channel's minimum is noted",
            (self.update / "channel-minimum").read_text() == "1.2\n",
        )

    def test_nothing_without_the_clock_set_from_the_network(self) -> None:
        self.offer()
        self.synchronized.unlink()
        self.check("it waits", self.look()["result"] == "waiting_for_time")
        self.check("GitHub is not asked", self.server.asked == [] and self.calls == [])  # type: ignore[attr-defined]

    def test_off_and_without_an_address(self) -> None:
        self.offer()
        (self.update / "settings.json").write_text('{"automatic": "off"}')
        self.check("off: nothing", self.look()["result"] == "off" and self.calls == [])
        (self.update / "settings.json").unlink()
        (self.update / "own-source").unlink()
        self.check("no address: nothing", self.look()["result"] == "no_source")

    def test_only_notify(self) -> None:
        self.offer()
        (self.update / "settings.json").write_text('{"automatic": "notify"}')
        self.check("noted as available", self.look()["result"] == "available")
        self.check("not written", self.written() == [])
        choice = {"version": "1.3", "when": "later", "at": int(NOW)}
        (self.update / "choice.json").write_text(json.dumps(choice))
        self.check("later: still only noted", self.look()["result"] == "available")
        choice["at"] = int(NOW - 7 * DAY)
        (self.update / "choice.json").write_text(json.dumps(choice))
        self.check("later, seven days on: written", self.look()["result"] == "installed")
        choice |= {"when": "tonight", "version": "1.2"}
        (self.update / "choice.json").write_text(json.dumps(choice))
        self.check(
            "a choice for another version does not count", self.look()["result"] == "available"
        )

    def test_the_beta_channel(self) -> None:
        self.offer("beta", version="1.4~beta1", url="https://example.invalid/b.raucb")
        self.bundle["version"] = "1.4~beta1"
        (self.update / "settings.json").write_text('{"channel": "beta"}')
        found = self.look()
        self.check(
            "taken from beta.json",
            found["result"] == "installed" and found["channel"] == "beta",
            found,
        )
        self.check(
            "an absolute address stays", self.written() == ["https://example.invalid/b.raucb"]
        )

    def test_what_the_device_has_already(self) -> None:
        self.offer()
        (self.update / "highest-version").write_text("1.3\n")
        self.check("installed: up to date", self.look()["result"] == "up_to_date")
        (self.update / "highest-version").unlink()
        (self.update / "failed-versions").write_text("1.3\n")
        self.check("failed here: left alone", self.look()["result"] == "failed_before")
        (self.update / "failed-versions").unlink()
        (self.update / "pending.json").write_text('{"slot": "B", "version": "1.3"}')
        self.check("written already: waits", self.look()["result"] == "waiting")
        self.check("never written again", self.written() == [])

    def test_the_running_system_counts_as_installed(self) -> None:
        self.offer()
        Path(check.versions.SYSTEM_VERSION).write_text("1.3\n")
        self.check("up to date", self.look()["result"] == "up_to_date")

    def test_a_channel_below_the_floor(self) -> None:
        self.offer(min_version="")
        (self.update / "channel-minimum").write_text("1.5\n")
        self.check("an older channel is not followed", self.look()["result"] == "too_old")

    def test_a_channel_past_its_date(self) -> None:
        self.offer(expires=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - DAY)))
        found = self.look()
        self.check("not taken", found["result"] == "channel_expired" and self.calls == [], found)

    def test_a_broken_channel(self) -> None:
        for changes in (
            {"version": "1 3"},
            {"url": 5},
            {"notes": "x"},
            {"expires": "soon"},
            {"min_version": "a b"},
        ):
            self.offer(**changes)
            found = self.look()
            self.check(f"{changes}: refused", found["result"] == "invalid_channel", found)
        self.server.files["/updates/stable.json"] = b"[1]"  # type: ignore[attr-defined]
        self.check("not an object", self.look()["result"] == "invalid_channel")
        self.server.files["/updates/stable.json"] = b"{" * 70000  # type: ignore[attr-defined]
        self.check("too long", self.look()["result"] == "invalid_channel")
        self.offer(url="file:///etc/shadow")
        self.check("a bundle on the device itself", self.look()["result"] == "invalid_channel")

    def test_github_not_reachable(self) -> None:
        found = self.look()
        self.check("nothing there", found["result"] == "unreachable" and self.status == 0, found)

    def test_a_bundle_rauc_does_not_trust(self) -> None:
        self.offer()
        self.info_fails = True
        found = self.look()
        self.check(
            "refused", found["result"] == "refused" and "signature" in found["detail"], found
        )
        self.check("not written", self.written() == [])

    def test_a_bundle_that_is_not_what_the_channel_says(self) -> None:
        self.offer()
        for bundle in ({"version": "1.4"}, {"compatible": "aludra-other"}):
            self.bundle |= bundle
            self.check(f"{bundle}: refused", self.look()["result"] == "refused")
            self.bundle = {"compatible": "aludra-baytrail", "version": "1.3"}
        self.check("not written", self.written() == [])

    def test_writing_fails(self) -> None:
        self.offer()
        self.install_fails = True
        found = self.look()
        self.check(
            "noted, exit 1 for the journal",
            found["result"] == "install_failed" and self.status == 1,
            found,
        )

    def test_the_address_of_the_system(self) -> None:
        (self.update / "own-source").unlink()
        built_in = temp_dir(self) / "update-source"
        built_in.write_text(self.address + "\n")
        self.offer()
        with mock.patch.object(check, "SOURCE", built_in):
            self.check("used without an own one", self.look()["result"] == "installed")
        (self.update / "own-source").write_text("ftp://nowhere\n")
        self.check("an own one that is no web address is ignored", check.source(self.update) == "")

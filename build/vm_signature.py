"""Signed updates in the VM (docs/updates.md): whom the system trusts, and with what.

Part of build/vm_check.py (`signature`), in the container of build/vm-check.sh. Three sets of
throwaway keys (build/vm_keys.py): "project" stands in for the keys of the project, "owner" for
an own root of the developer option, "stranger" for keys nobody trusts. The system of
`build/run.sh sealed` carries no keys of updates (the project has none yet), so the VM first
takes a system that carries those of "project", as a release build will:

1. first start: the system takes no bundle. The owner puts his root onto the data area
2. own update: the system with the keys of "project", signed by the owner, written, started
3. the channel: a web server in the container offers version 1.0 (stable.json). Before the clock
   was set from the network the check waits, then it streams the bundle and writes it
4. refusals: older than the floor, a stranger's signature, another device, a version that failed
   here. An older version under the owner's own certificate is let through
5. a channel past its date (beta.json) is not taken
6. a wrong clock: before 2000 the certificates are not yet valid, in 2001 they are
7. an expired CRL stops every update

Only the built system is started. The other bundles carry a small image: they are refused
before RAUC writes, or written into the free slot and never started.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from build.vm_console import Machine, overlay
from build.vm_http import serve
from build.vm_keys import Keys, make_keys
from build.vm_update import BUNDLES, INSTALL_LIMIT_S, PORT, Chain, StepError, variant

UPDATE = "/srv/aludra/update"
OWN_KEYS = f"{UPDATE}/own-keys"
FACTORY = "/usr/local/share/aludra/rauc"
SMALL_BYTES = 4 * 1024 * 1024
DAY_S = 86400
# A moment before every certificate begins (1 January 2000), and one after
BEFORE_2000 = 946_000_000
IN_2001 = 991_000_000
# name of the bundle -> keys, version, kind of device
SMALL = {
    "p-1.0": ("project", "1.0", "aludra-baytrail"),
    "p-0.9": ("project", "0.9", "aludra-baytrail"),
    "s-2.0": ("stranger", "2.0", "aludra-baytrail"),
    "p-2.0-other": ("project", "2.0", "aludra-other"),
    "p-1.1": ("project", "1.1", "aludra-baytrail"),
    "o-0.5": ("owner", "0.5", "aludra-baytrail"),
}
TIMESYNC = "/run/systemd/timesync"
CHECK = f"systemctl start aludra-update-check.service; cat {UPDATE}/check.json"


def bundle(content: tuple[Path, Path], version: str, keys: Keys, out: Path, kind: str) -> None:
    """Make a bundle with build/bundle.sh, checked against the keys as a device checks it."""
    environment = os.environ | {"KEYRING": str(keys.keyring), "COMPATIBLE": kind}
    signing = [str(keys.cert), str(keys.key), str(out)]
    subprocess.run(
        ["bash", "build/bundle.sh", str(content[0]), str(content[1]), version, *signing],
        check=True,
        capture_output=True,
        env=environment,
    )


def keys_system(system: Path, work: Path, project: Keys, owner: Keys, out: Path) -> None:
    """The system with the root and CRL of "project" in its keyring, signed by the owner."""
    commands = f"mkdir {FACTORY}\n"
    commands += f"write {project.folder / 'root.pem'} {FACTORY}/aludra-root.pem\n"
    commands += f"write {project.folder / 'root.crl.pem'} {FACTORY}/aludra-root.crl.pem\n"
    hashes = variant(system, work, "keys", commands)
    bundle((work / "keys.img", hashes), "0.1-own", owner, out, "aludra-baytrail")
    (work / "keys.img").unlink()


def expired_crl(project: Keys, out: Path) -> None:
    """Write the root of "project" with a CRL that ran out in 2020."""
    command = ["openssl", "ca", "-batch", "-config", "ca.cnf", "-keyfile", "root.key"]
    command += ["-passin", "env:ALUDRA_ROOT_PASSPHRASE", "-cert", "root.pem", "-gencrl"]
    command += ["-crl_lastupdate", "20000101000000Z", "-crl_nextupdate", "20200101000000Z"]
    environment = os.environ | {"ALUDRA_ROOT_PASSPHRASE": "throwaway project"}
    subprocess.run(
        [*command, "-out", "expired.crl.pem"],
        cwd=project.folder,
        check=True,
        capture_output=True,
        env=environment,
    )
    out.write_text(
        (project.folder / "root.pem").read_text() + (project.folder / "expired.crl.pem").read_text()
    )


def channels(folder: Path) -> None:
    """The channels of the web server: stable offers 1.0, beta is past its date."""
    now = time.time()
    offer = {"version": "1.0", "url": "p-1.0.raucb", "security": True, "min_version": "1.0"}
    offer["notes"] = ["update.notes.vm"]
    stable = offer | {"expires": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 30 * DAY_S))}
    beta = offer | {"expires": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - DAY_S))}
    (folder / "stable.json").write_text(json.dumps(stable))
    (folder / "beta.json").write_text(json.dumps(beta))


def signed_bundles(system: Path, work: Path) -> tuple[Path, Path, dict[str, float]]:
    """Make keys, bundles, channels and a disk with them. Return disk, folder and sizes in MB."""
    folder = work / "signed"
    folder.mkdir(parents=True, exist_ok=True)
    keys = {name: make_keys(work, name) for name in ("project", "owner", "stranger")}
    keys_system(system, work, keys["project"], keys["owner"], folder / "keys.raucb")
    content = (work / "small.img", work / "small.roothash")
    content[0].write_bytes(os.urandom(SMALL_BYTES))
    content[1].write_text("e" * 64 + "\n")
    for name, (signer, version, kind) in SMALL.items():
        bundle(content, version, keys[signer], folder / f"{name}.raucb", kind)
    shutil.copy(keys["owner"].keyring, folder / "owner-keyring.pem")
    expired_crl(keys["project"], folder / "expired-crl-keyring.pem")
    channels(folder)
    sizes = {p.stem: round(p.stat().st_size / 1e6, 1) for p in folder.glob("*.raucb")}
    disk = work / "signed.img"
    megabytes = int(sum(sizes.values()) * 1.1) + 64
    subprocess.run(
        ["mke2fs", "-q", "-t", "ext4", "-d", str(folder), str(disk), f"{megabytes}M"], check=True
    )
    return disk, folder, sizes


class Signed(Chain):
    """The VM through the steps of signed updates."""

    def attempt(self, name: str, source: str = BUNDLES) -> dict[str, object]:
        """Install a bundle. Return RAUC's status and its last words, refused or not."""
        status = self.console.run(
            f"rauc install {source}/{name}.raucb > /run/install.log 2>&1; echo status=$?",
            timeout_s=INSTALL_LIMIT_S,
        )
        said = "journalctl -b -o cat -u rauc | grep -E 'pre-install: |verification failed'"
        said += " | tail -n 1"
        return {
            "status": status.rsplit("status=", 1)[-1],
            "rauc": self.console.run("tail -n 2 /run/install.log"),
            "journal": self.console.run(said),
        }

    def info(self, name: str) -> str:
        """Return what `rauc info` says of a bundle on the disk: verified, or why not."""
        asked = f"rauc info {BUNDLES}/{name}.raucb 2>&1 | grep -E 'Verified|failed|rror'"
        return self.console.run(asked)

    def first_start(self) -> None:
        """No keys of updates in the system: nothing taken. Then the owner's root on data."""
        self.start(trust=False)
        self.found["bundle while nothing is trusted"] = self.info("p-1.0")
        self.console.run(
            f"mkdir -p {OWN_KEYS} && cp {BUNDLES}/owner-keyring.pem {OWN_KEYS}/owner.pem"
            " && systemctl restart rauc"
        )
        self.found["keyring"] = self.console.run("grep -c BEGIN /run/aludra/rauc/keyring.pem")
        self.found["prepare"] = self.console.run("journalctl -b -o cat -u rauc | grep trust:")

    def own_update(self) -> None:
        """Write the system with the keys of "project", signed by the owner, and start it."""
        self.install("keys")
        self.found["pre-install"] = self.console.run(
            "journalctl -b -o cat -u rauc | grep pre-install | tail -n 1"
        )
        self.switch()
        self.start(trust=False)
        self.found["keys of the system"] = self.console.run(f"ls {FACTORY}")
        self.found["keyring"] = self.console.run("grep -c BEGIN /run/aludra/rauc/keyring.pem")
        self.found["floor"] = self.console.run(f"cat {UPDATE}/highest-version 2>&1")

    def channel(self) -> None:
        """Look into the channel before and after the clock was set, as the timer does."""
        self.console.run(f"echo http://10.0.2.2:{PORT} > {UPDATE}/own-source")
        self.console.run(f"systemctl stop systemd-timesyncd; rm -f {TIMESYNC}/synchronized")
        self.found["before the clock was set"] = self.console.run(CHECK, timeout_s=300)
        self.console.run(f"mkdir -p {TIMESYNC} && touch {TIMESYNC}/synchronized")
        server = self.server
        if server is None:
            raise StepError("no web server for the channel")
        sent, asked, began = server.sent, server.requests, time.monotonic()
        self.found["after"] = self.console.run(CHECK, timeout_s=INSTALL_LIMIT_S)
        self.found["check s"] = self.since(began)
        self.found["fetched MB"] = round((server.sent - sent) / 1e6, 1)
        self.found["range requests"] = server.requests - asked
        self.found["waiting"] = self.console.run(f"cat {UPDATE}/pending.json")
        self.found["floor"] = self.console.run(f"head -v {UPDATE}/*-version* {UPDATE}/*minimum*")
        if '"installed"' not in str(self.found["after"]):
            raise StepError("the channel did not lead to a written update")

    def refusals(self) -> None:
        """Older, a stranger's, another device's, failed before. An own older one is taken."""
        self.console.run(f"echo 1.1 >> {UPDATE}/failed-versions")
        expected = {"p-0.9": "1", "s-2.0": "1", "p-2.0-other": "1", "p-1.1": "1", "o-0.5": "0"}
        statuses = {}
        for name in expected:
            attempt = self.attempt(name)
            self.found[name], statuses[name] = attempt, str(attempt["status"])
        self.found["waiting"] = self.console.run(f"cat {UPDATE}/pending.json")
        if statuses != expected:
            raise StepError(f"not refused or taken as expected: {statuses}")

    def expired_channel(self) -> None:
        """The beta channel is past its date: the device does not take it."""
        self.console.run(f'echo \'{{"channel": "beta"}}\' > {UPDATE}/settings.json')
        self.found["beta"] = self.console.run(CHECK, timeout_s=300)
        self.console.run(f"rm {UPDATE}/settings.json")

    def wrong_clock(self) -> None:
        """Set the clock before 2000, then to 2001, and back to the time of the container."""
        self.console.run(f"date -s @{BEFORE_2000}")
        self.found["1999"] = self.info("p-1.0")
        self.console.run(f"date -s @{IN_2001}")
        self.found["2001"] = self.info("p-1.0")
        self.console.run(f"date -s @{int(time.time())}")

    def expired(self) -> None:
        """The keyring with a CRL that ran out: RAUC takes nothing until it is renewed."""
        self.console.run(f"cp {BUNDLES}/expired-crl-keyring.pem /run/aludra/rauc/keyring.pem")
        self.found["expired CRL"] = self.info("p-1.0")
        self.console.run("systemctl restart rauc")
        self.found["renewed"] = self.info("p-1.0")


def live_through(chain: Signed, work: Path, report: dict[str, object]) -> None:
    """Let the VM live through the steps. Note each as it ends, stop at the first that fails."""
    steps = {
        "1 first start": chain.first_start,
        "2 own update with the keys of the project": chain.own_update,
        "3 channel": chain.channel,
        "4 refusals": chain.refusals,
        "5 channel past its date": chain.expired_channel,
        "6 wrong clock": chain.wrong_clock,
        "7 expired CRL": chain.expired,
    }
    for name, step in steps.items():
        began, chain.found = time.monotonic(), {}
        try:
            step()
        except (StepError, TimeoutError) as error:
            report[name] = chain.found | {"failed": str(error), "console": chain.console.tail(40)}
            (work / "vm-signature.json").write_text(json.dumps(report, indent=2))
            return
        report[name] = chain.found | {"step s": chain.since(began)}
        (work / "vm-signature.json").write_text(json.dumps(report, indent=2))


def run_signature(
    image: Path, system: Path, work: Path, scratch: Path, password: str
) -> dict[str, object]:
    """Make keys and bundles, then let one VM live through the steps. Return what each showed."""
    began = time.monotonic()
    disk_of_bundles, folder, sizes = signed_bundles(system, scratch)
    report: dict[str, object] = {"bundle MB": sizes, "making s": round(time.monotonic() - began)}
    disk = overlay(scratch, image, "signature")
    server = serve(folder, PORT)
    with Machine(disk, work, "signature", password, extra=disk_of_bundles) as machine:
        chain = Signed(machine, password)
        chain.server = server
        live_through(chain, work, report)
    server.shutdown()
    disk.unlink()
    disk_of_bundles.unlink()
    shutil.rmtree(folder)
    return report

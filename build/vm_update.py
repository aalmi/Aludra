"""Updates in the VM (docs/updates.md): RAUC writes, GRUB switches, back on failure.

Part of build/vm_check.py (`update`), in the container of build/vm-check.sh. From the system of
`build/run.sh sealed` it makes three more, each with its own root hash: good (one file more),
broken (the service does not start) and hang (the kernel crashes and stays down, only the
watchdog of the hardware restarts it). Each becomes a bundle (build/bundle.sh), signed with keys
made for this run and thrown away with the container (build/vm_keys.py). The bundles lie on a
second disk. The system trusts these keys through the developer option, so they count as an own
certificate: update/pre-install lets any version through (the versions are build/vm_signature.py's).

One VM lives through all of it on the same disk, the slots taking turns:
1. first start: slot A is marked good. RAUC refuses a bundle while the system knows no certificate
2. power cut while RAUC writes slot B: A runs on
3. good update: streamed from a web server in the container (adaptive, what it fetched is
   counted), written to B, switched (aludra-update-switch), B starts and is marked good
4. broken update: written to A, A starts but is not healthy, after three minutes back to B, and
   the update has failed at once
5. hang: written to A, the kernel of A crashes, the watchdog resets the VM, back to B. The update
   waits for its second try
6. power cut in the first start of a new system (the good one, written to A): back to B, and the
   update waits for its second try
7. the second try: switched again, A starts and is marked good
8. the proven A hangs once, before its health report: it starts again (its second start)
9. the proven A does not get healthy three starts in a row (power cut each time): back to B
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from build.vm_console import Console, Machine, overlay
from build.vm_http import Counted, serve
from build.vm_keys import make_keys

HASH_OFFSET = 3 * 1024 * 1024 * 1024
START_LIMIT_S = 1200
HEALTH_LIMIT_S = 1200
INSTALL_LIMIT_S = 3600
# How much longer than usual the console waits: a busy host slows the VM down a lot
PATIENCE = 5.0
# How long RAUC writes before the power is cut (the whole slot takes minutes in the VM)
WRITING_S = 90
# The web server the VM streams the good bundle from (build/vm_http.py)
PORT = 8000
GRUBENV = "/run/aludra/esp/EFI/BOOT/grubenv"
BUNDLES = "/run/updates"
# Root certificate and CRL of the throwaway keys of this run (build/vm_keys.py), given to RAUC
# in place of the keys of the project
KEYRING = "vm-test-keyring.pem"
# ... through the developer option: root and CRL onto the data area, RAUC takes them on its start
OWN_KEYS = "/srv/aludra/update/own-keys"
TRUST = f"mkdir -p {OWN_KEYS} && cp {BUNDLES}/{KEYRING} {OWN_KEYS}/vm-update.pem"
TRUST += " && systemctl restart rauc"
VARIANT_FILE = "/usr/local/share/aludra/vm-variant"
BROKEN = "[Service]\nExecStart=\nExecStart=/bin/false\n"
HANG = """[Unit]
Description=VM check: the whole system hangs
After=basic.target
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'until [ -e /dev/watchdog0 ]; do sleep 1; done; sleep 20; \
echo 0 > /proc/sys/kernel/panic; echo c > /proc/sysrq-trigger'
[Install]
WantedBy=multi-user.target
"""
UNITS = "/etc/systemd/system"
DONE = "systemctl is-active aludra-health"
# The emulated x86 starts five to ten times slower than the tablet: the first start of an update
# gets fifteen minutes instead of three to be healthy (update/health.py).
SLOWER = "[Service]\nEnvironment=ALUDRA_HEALTH_TRIAL_S=900\n"
LOOK = {
    "slot": "sed -n 's/.*rauc\\.slot=\\([AB]\\).*/\\1/p' /proc/cmdline",
    "variant": f"cat {VARIANT_FILE} 2>/dev/null || echo base",
    "grubenv": f"grub-editenv {GRUBENV} list | grep -v ROOTHASH",
    "update files": "head -v /srv/aludra/update/* 2>/dev/null",
    "health": "journalctl -b -o cat -u aludra-health | tail -n 4",
    "failed units": "systemctl --failed --no-legend",
}


def debugfs(image: Path, commands: str, work: Path) -> None:
    """Change the file system of a system image with debugfs."""
    script = work / "debugfs.txt"
    script.write_text(commands, encoding="utf-8")
    subprocess.run(
        ["debugfs", "-w", "-f", str(script), str(image)], check=True, capture_output=True
    )


def put(work: Path, name: str, text: str) -> Path:
    """Write a file to copy into a system. Return its path."""
    path = work / name
    path.write_text(text, encoding="utf-8")
    return path


def variant(system: Path, work: Path, name: str, extra: str = "") -> Path:
    """Make a changed copy of the system with its own hash tree. Return the root hash file.

    `extra`: more commands of debugfs for the copy (build/vm_signature.py adds keys with them).
    """
    image = work / f"{name}.img"
    subprocess.run(["cp", "--sparse=always", str(system), str(image)], check=True)
    commands = f"write {put(work, 'variant', name + chr(10))} {VARIANT_FILE}\n"
    health = f"{UNITS}/aludra-health.service.d"
    commands += f"mkdir {health}\nwrite {put(work, 'slower.conf', SLOWER)} {health}/vm.conf\n"
    if name == "broken":
        commands += f"mkdir {UNITS}/aludra.service.d\n"
        commands += (
            f"write {put(work, 'broken.conf', BROKEN)} {UNITS}/aludra.service.d/vm-broken.conf\n"
        )
    if name == "hang":
        commands += f"write {put(work, 'hang.service', HANG)} {UNITS}/aludra-vm-hang.service\n"
        wanted = f"{UNITS}/multi-user.target.wants/aludra-vm-hang.service"
        commands += f"symlink {wanted} {UNITS}/aludra-vm-hang.service\n"
    debugfs(image, commands + extra, work)
    layout = [f"--hash-offset={HASH_OFFSET}", f"--data-blocks={HASH_OFFSET // 4096}"]
    formatted = subprocess.run(
        ["veritysetup", "format", *layout, str(image), str(image)],
        check=True,
        capture_output=True,
        text=True,
    )
    found = re.search(r"Root hash:\s*([0-9a-f]{64})", formatted.stdout)
    if found is None:
        raise RuntimeError(f"veritysetup gave no root hash: {formatted.stdout}")
    roothash = work / f"{name}.roothash"
    roothash.write_text(found.group(1) + "\n", encoding="utf-8")
    return roothash


def bundles(system: Path, work: Path) -> tuple[Path, Path, dict[str, float]]:
    """Make the three bundles and a disk with them. Return disk, folder and sizes in MB."""
    folder = work / "bundles"
    folder.mkdir(parents=True, exist_ok=True)
    keys = make_keys(work, "vm-update")
    cert, key = keys.cert, keys.key
    shutil.copy(keys.keyring, folder / KEYRING)
    sizes = {}
    for name in ("good", "broken", "hang"):
        hashes = variant(system, work, name)
        bundle = folder / f"{name}.raucb"
        inputs = [str(work / f"{name}.img"), str(hashes), f"0.3.0-vm-{name}"]
        signing = [str(cert), str(key), str(bundle)]
        subprocess.run(
            ["bash", "build/bundle.sh", *inputs, *signing], check=True, capture_output=True
        )
        (work / f"{name}.img").unlink()
        sizes[name] = round(bundle.stat().st_size / 1e6, 1)
    disk = work / "bundles.img"
    megabytes = int(sum(sizes.values()) * 1.1) + 64
    subprocess.run(
        ["mke2fs", "-q", "-t", "ext4", "-d", str(folder), str(disk), f"{megabytes}M"], check=True
    )
    return disk, folder, sizes


class StepError(Exception):
    """A step of the chain went wrong: what it saw."""


class Chain:
    """The VM through one update after another, with what each step showed.

    A step notes what it sees in `found` as it goes, so that a step that fails keeps it.
    """

    def __init__(self, machine: Machine, password: str) -> None:
        """Drive this VM. It has just been switched on."""
        self.machine, self.password = machine, password
        self.console: Console = machine.console
        self.console.patience = PATIENCE
        self.found: dict[str, object] = {}
        self.server: Counted | None = None

    def since(self, began: float) -> float:
        """Return the seconds since a moment, rounded."""
        return round(time.monotonic() - began, 1)

    def login(self) -> float:
        """Wait for the login prompt and log in. Return the seconds since the VM started."""
        prompt = self.console.wait_for("login:", START_LIMIT_S)
        self.console.log_in(self.password)
        return round(prompt - self.machine.started_at, 1)

    def start(self, trust: bool = True) -> None:
        """Log in, wait for the health report, prepare RAUC. Note what the start showed.

        `trust`: give RAUC the certificate of this run, as the system will carry the project's.
        """
        self.found["login prompt s"] = self.login()
        deadline = time.monotonic() + HEALTH_LIMIT_S
        self.found["marked good s"] = None
        health = "journalctl -b -o cat -u aludra-health | grep -c 'marked good'"
        while time.monotonic() < deadline:
            if self.console.run(health).strip().endswith("1"):
                self.found["marked good s"] = self.since(self.machine.started_at)
                break
            time.sleep(5)
        # The report notes what became of an update after the mark: wait until it is done
        while time.monotonic() < deadline and "inactive" not in self.console.run(DONE):
            time.sleep(5)
        self.found |= {name: self.console.run(command) for name, command in LOOK.items()}
        self.console.run(f"mkdir -p {BUNDLES} && mount -o ro /dev/vdb {BUNDLES} && rauc status")
        if trust:
            self.console.run(TRUST)

    def install(self, name: str, source: str = BUNDLES) -> None:
        """Write a bundle into the free slot. Note how long it took and what RAUC said."""
        began = time.monotonic()
        status = self.console.run(
            f"rauc install {source}/{name}.raucb > /run/install.log 2>&1; echo status=$?",
            timeout_s=INSTALL_LIMIT_S,
        )
        self.found |= {
            "install s": self.since(began),
            "status": status,
            "rauc": self.console.run("tail -n 3 /run/install.log"),
            "after install": self.console.run(LOOK["grubenv"]),
            "waiting": self.console.run("cat /srv/aludra/update/pending.json"),
        }
        if not status.endswith("status=0"):
            self.found["journal"] = self.console.run("journalctl -b -o cat -u rauc | tail -n 25")
            raise StepError(f"rauc install {source}/{name}.raucb failed")

    def switch(self) -> None:
        """Switch to the written update and restart, as the service does in the night."""
        self.found["switch"] = self.console.run("aludra-update-switch")
        self.console.send("systemctl reboot\n")
        self.machine.started_at = time.monotonic()

    def first_start(self) -> None:
        """The first start of slot A, and RAUC without a certificate it trusts."""
        self.start(trust=False)
        asked = f"rauc info {BUNDLES}/good.raucb > /run/info.log 2>&1; echo status=$?"
        self.found["bundle while no certificate is known"] = self.console.run(
            f"{asked}; tail -n 1 /run/info.log"
        )
        self.console.run(TRUST)

    def cut_while_writing(self) -> None:
        """Cut the power while RAUC writes slot B."""
        self.console.run(f"(rauc install {BUNDLES}/good.raucb > /run/install.log 2>&1 &)")
        time.sleep(WRITING_S)
        self.found["before the cut"] = self.console.run(
            f"tail -n 2 /run/install.log; {LOOK['grubenv']}"
        )
        self.machine.power_cut()
        self.start()

    def streamed(self, name: str) -> None:
        """Write a bundle as RAUC streams it from the web, adaptive. Fall back to the disk."""
        if self.server is None:
            self.install(name)
            return
        sent, asked = self.server.sent, self.server.requests
        try:
            self.install(name, f"http://10.0.2.2:{PORT}")
        except StepError:
            self.found = {"streaming failed": dict(self.found)}
            self.install(name)
            return
        self.found["fetched MB"] = round((self.server.sent - sent) / 1e6, 1)
        self.found["range requests"] = self.server.requests - asked

    def good_update(self) -> None:
        """Write the good system (streamed), switch, and see it marked good."""
        self.streamed("good")
        self.switch()
        self.start()

    def broken_update(self) -> None:
        """Write a system whose service does not start: its first start is not healthy."""
        self.install("broken")
        self.switch()
        self.found["broken start: login prompt s"] = self.login()
        self.found["broken start"] = {name: self.console.run(c) for name, c in LOOK.items()}
        self.start()  # after the restart of the health report

    def hang(self) -> None:
        """Write a system that hangs: only the watchdog of the hardware restarts it."""
        self.install("hang")
        self.switch()
        panic = self.console.wait_for("Kernel panic", START_LIMIT_S)
        self.found["kernel panic s"] = round(panic - self.machine.started_at, 1)
        self.start()

    def cut_in_first_start(self) -> None:
        """Write the good system again, switch, and cut the power while it starts."""
        self.install("good")
        self.switch()
        prompt = self.console.wait_for("login:", START_LIMIT_S)
        self.found["cut at s"] = round(prompt - self.machine.started_at, 1)
        self.machine.power_cut()
        self.start()

    def second_try(self) -> None:
        """Switch to the update that waits again, as the next night does: now it starts."""
        self.switch()
        self.start()

    def crash(self) -> None:
        """Crash the kernel so that only the watchdog of the hardware restarts the VM."""
        self.console.send("echo 0 > /proc/sys/kernel/panic; echo c > /proc/sysrq-trigger\n")
        self.console.wait_for("Kernel panic", START_LIMIT_S)
        self.machine.started_at = time.monotonic()

    def proven_hang_once(self) -> None:
        """Hang a start of the proven slot before its health report: the same slot starts again."""
        self.crash()  # after the report: the next start is its first
        self.login()
        self.console.run("systemctl stop aludra-health")
        self.found["before the hang"] = self.console.run(LOOK["grubenv"])
        self.crash()
        self.start()

    def proven_three_failures(self) -> None:
        """Cut the power in three starts of the proven slot in a row, each before its report."""
        cuts = []
        self.console.send("systemctl reboot\n")
        self.machine.started_at = time.monotonic()
        for _ in range(3):
            prompt = self.console.wait_for("login:", START_LIMIT_S)
            cuts.append(round(prompt - self.machine.started_at, 1))
            self.machine.power_cut()
        self.found["cut at s"] = cuts
        self.start()


def live_through(chain: Chain, work: Path, report: dict[str, object]) -> None:
    """Let the VM live through the steps. Note each as it ends, stop at the first that fails."""
    steps = {
        "1 first start": chain.first_start,
        "2 power cut while writing": chain.cut_while_writing,
        "3 good update": chain.good_update,
        "4 broken update": chain.broken_update,
        "5 hang": chain.hang,
        "6 power cut in the first start": chain.cut_in_first_start,
        "7 second try": chain.second_try,
        "8 proven slot hangs once": chain.proven_hang_once,
        "9 proven slot three starts without health": chain.proven_three_failures,
    }
    for name, step in steps.items():
        began, chain.found = time.monotonic(), {}
        try:
            step()
        except (StepError, TimeoutError) as error:
            report[name] = chain.found | {"failed": str(error), "console": chain.console.tail(40)}
            (work / "vm-update.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            return
        report[name] = chain.found | {"step s": chain.since(began)}
        (work / "vm-update.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    report["rauc status"] = chain.console.run("rauc status --detailed")


def run_updates(
    image: Path, system: Path, work: Path, scratch: Path, password: str
) -> dict[str, object]:
    """Make the bundles, then let one VM live through the steps. Return what each showed."""
    disk_of_bundles, folder, sizes = bundles(system, scratch)
    report: dict[str, object] = {"bundle MB": sizes}
    disk = overlay(scratch, image, "update")
    server = serve(folder, PORT)
    with Machine(disk, work, "update", password, extra=disk_of_bundles) as machine:
        chain = Chain(machine, password)
        chain.server = server
        live_through(chain, work, report)
    server.shutdown()
    disk.unlink()
    disk_of_bundles.unlink()
    shutil.rmtree(folder)
    return report

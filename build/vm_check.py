"""Starts the sealed system in a VM with 32-bit UEFI, as the tablet has it, and looks at it.

Runs in the container of build/vm-check.sh (QEMU, OVMF for ia32, GRUB, mtools, debugfs), never
on the machine of the developer itself, and is not part of ./check: an emulated x86 takes
minutes to start. The image is that of `build/run.sh sealed`, built with a console on the serial
port and a root password (build/vm-check.sh says how). It is never changed: every start writes
into an overlay of its own.

Five checks, each on a fresh overlay:
1. sealed: the service answers on port 80, the display starts (and when its first photo came), the
   data area is mounted, the machine ID comes from it and stays the same after a restart.
2. plain: the same system without dm-verity (GRUB with a configuration of its own, the root
   mounted directly), for the time verity costs.
3. corrupt: one byte of a file of the system changed: reading it is a read error of dm-verity,
   and the device restarts (restart-on-corruption).
4. update: updates with RAUC, good, broken and hanging, with power cuts (build/vm_update.py).
   Its bundles and its disk lie in --scratch, which needs room for about 6 GB.
5. signature: signed updates, whom the system trusts and what it refuses (build/vm_signature.py).
   About 3 GB in --scratch.
6. migration: a tablet of the old layout saved onto the stick by aludra-backup, installed from
   it with a power cut, and the same frame afterwards (build/vm_migration.py). Needs the images
   out/aludra-test.img and out/aludra-stick-head.img as well. About 9 GB in --scratch.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from build.vm_console import Console, Machine, http_answers, overlay
from build.vm_migration import run_migration
from build.vm_signature import run_signature
from build.vm_update import run_updates

CHECKS = ("sealed", "plain", "corrupt", "update", "signature", "migration")
CHAINS = {"update": run_updates, "signature": run_signature, "migration": run_migration}
# Without a choice: all but the migration, which needs a second build (the old layout)
ALWAYS = CHECKS[:-1]

ESP_OFFSET = 1024 * 1024
SLOT_OFFSET = (1 + 128) * 1024 * 1024
ESP_BYTES = 128 * 1024 * 1024
# A file nothing reads while the frame runs: the picture of a failed installation.
CORRUPTED = "/usr/local/share/aludra/install-failed.png"
VERITY_ARGUMENTS = re.compile(r" (roothash|systemd\.verity_root_\w+)=\S+")
START_LIMIT_S = 900
DROP_CACHE = "echo 3 > /proc/sys/vm/drop_caches"
ANSWER_LIMIT_S = 300
LOOK = (
    "systemd-analyze",
    "findmnt -no SOURCE,OPTIONS /",
    "findmnt -no SOURCE,OPTIONS /srv/aludra",
    "systemctl is-active aludra.service aludra-display.service",
    "cat /srv/aludra/start-duration.json",
    "cmp /etc/machine-id /srv/aludra/machine-id && echo machine-id-from-data",
    "readlink -f /etc/localtime /etc/ssh/ssh_host_ed25519_key",
    # What the start read through dm-verity (sectors of 512 bytes), and what reading costs with
    # and without the check, from the drive itself (the cache dropped before)
    "awk '{print $3 * 512 / 1048576, \"MiB read through dm-verity\"}' /sys/block/dm-0/stat",
    f"{DROP_CACHE}; dd if=/dev/mapper/root of=/dev/null bs=1M count=400 2>&1 | tail -n 1",
    f"{DROP_CACHE}; dd if=/dev/vda2 of=/dev/null bs=1M count=400 2>&1 | tail -n 1",
    "systemctl --failed --no-legend",
    "journalctl -b -o cat -u aludra-early-data",
    "journalctl -b -o cat -u aludra-display | tail -n 30",
    "journalctl -b -o cat -u aludra-card -u console-setup | tail -n 20",
    "journalctl -b -o cat -p warning --no-pager | tail -n 40",
)


def write_into(disk: Path, offset: int, *, source: Path | None = None, byte: int = 0) -> None:
    """Write a file, or one byte, into the overlay at this offset of the disk."""
    if source is not None:
        command = f"write -s {source} {offset} {source.stat().st_size}"
    else:
        command = f"write -P {byte} {offset} 1"
    subprocess.run(
        ["qemu-io", "-f", "qcow2", "-c", command, str(disk)], check=True, capture_output=True
    )


def debugfs(system: Path, request: str) -> str:
    """Return what debugfs answers about the file system of the system image."""
    done = subprocess.run(
        ["debugfs", "-R", request, str(system)], capture_output=True, text=True, check=True
    )
    return done.stdout


def plain_esp(work: Path, system: Path, esp: Path) -> Path:
    """Return a copy of the EFI partition whose GRUB starts slot A without dm-verity."""
    slot_config = debugfs(system, "cat /boot/grub/aludra.cfg")
    plain = VERITY_ARGUMENTS.sub("", slot_config).replace(
        "root=/dev/mapper/root", "root=PARTUUID=$slot"
    )
    config = work / "plain.cfg"
    config.write_text(
        "insmod part_gpt\ninsmod fat\ninsmod ext2\ninsmod regexp\ninsmod probe\ninsmod loadenv\n"
        "insmod all_video\nset timeout=0\nregexp --set=1:disk '^\\(([^,)]+)' \"$fw_path\"\n"
        "load_env --file ($disk,gpt1)/EFI/BOOT/grubenv A_ROOTHASH ALUDRA_STICK\n"
        "set chosen=A\nset root=($disk,gpt2)\nset roothash=$A_ROOTHASH\n"
        "probe --set=slot --part-uuid $root\nprobe --set=data --part-uuid ($disk,gpt4)\n"
        "probe --set=efi --part-uuid ($disk,gpt1)\nprobe --set=slot_a --part-uuid ($disk,gpt2)\n"
        "probe --set=slot_b --part-uuid ($disk,gpt3)\n" + plain
    )
    efi, plain_copy = work / "plain.efi", work / "plain-esp.img"
    grub = ["grub-mkstandalone", "-O", "i386-efi", "-o", str(efi), f"boot/grub/grub.cfg={config}"]
    subprocess.run(grub, check=True)
    plain_copy.write_bytes(esp.read_bytes())
    subprocess.run(
        ["mcopy", "-o", "-i", str(plain_copy), str(efi), "::/EFI/BOOT/BOOTIA32.EFI"], check=True
    )
    return plain_copy


def started(machine: Machine, console: Console, password: str) -> dict[str, object]:
    """Wait for the start, log in. Return seconds from the power button to each milestone."""
    begin = machine.started_at
    times: dict[str, object] = {"login prompt": console.wait_for("login:", START_LIMIT_S) - begin}
    console.log_in(password)
    deadline = time.monotonic() + ANSWER_LIMIT_S
    while not http_answers(machine.http_port):
        if time.monotonic() > deadline:
            times["service answers"] = None
            return times
        time.sleep(0.5)
    times["service answers"] = round(time.monotonic() - begin, 1)
    return times


def settled(console: Console) -> dict[str, object]:
    """Wait until systemd has started everything. Return how long kernel, initrd and system took."""
    console.run("systemctl is-system-running --wait", timeout_s=START_LIMIT_S)
    return {"systemd-analyze": console.run("systemd-analyze | head -n 1")}


def first_start(console: Console, machine: Machine, report: dict[str, object]) -> None:
    """Look at the running sealed system, then restart it and compare the machine ID."""
    console.run("sleep 30", timeout_s=60)  # the first photo of the display, at its own pace
    for command in LOOK:
        report[command] = console.run(command)
    report["display picture"] = machine.screenshot("vm-display.png")
    report["machine id"] = console.run("cat /etc/machine-id")
    console.send("systemctl reboot\n")
    machine.started_at = time.monotonic()
    report["after restart"] = started(machine, console, machine.password) | settled(console)
    report["machine id after restart"] = console.run("cat /etc/machine-id")


def corrupt_start(console: Console, report: dict[str, object]) -> None:
    """Read the changed file: dm-verity refuses the block, and the device restarts."""
    console.send(f"cat {CORRUPTED} > /dev/null; echo read-status-$?\n")
    begin = time.monotonic()
    found = console.wait_any(("is corrupted", "read-status-0", "Restarting system", "login:"), 300)
    report["after reading the changed file"] = found
    report["seconds until"] = round(time.monotonic() - begin, 1)
    report["console"] = console.tail(30)


def corrupted(image: Path, system: Path, disk: Path) -> dict[str, object]:
    """Change one byte of a file of the system in the overlay. Return where."""
    block = int(debugfs(system, f"bmap {CORRUPTED} 0").strip())
    offset = SLOT_OFFSET + block * 4096 + 100
    with image.open("rb") as raw:
        raw.seek(offset)
        original = raw.read(1)[0]
    write_into(disk, offset, byte=original ^ 0xFF)
    return {"file": CORRUPTED, "block": block, "disk offset": offset}


def one_start(arguments: argparse.Namespace, name: str, disk: Path) -> dict[str, object]:
    """Start the VM on this disk, run the checks of the start, stop it. Return the findings."""
    report: dict[str, object] = {}
    work = Path(arguments.work)
    with Machine(disk, work, name, arguments.password) as machine:
        console = machine.console
        start = started(machine, console, arguments.password)
        report["start"] = start | settled(console) if name != "corrupt" else start
        if name == "sealed":
            first_start(console, machine, report)
        elif name == "corrupt":
            corrupt_start(console, report)
    return report


def main() -> int:
    """Run the starts and write the findings as JSON (also to standard output)."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", required=True, help="aludra-install.img")
    parser.add_argument("--system", required=True, help="aludra-system.img")
    parser.add_argument("--work", required=True, help="a folder for overlays and logs")
    parser.add_argument("--scratch", required=True, help="a folder for bundles and updated disks")
    parser.add_argument("--only", choices=CHECKS, action="append")
    arguments = parser.parse_args()
    arguments.password = os.environ[
        "VM_PASSWORD"
    ]  # the ROOT_PW of the build, not on a command line
    image, system, work = Path(arguments.image), Path(arguments.system), Path(arguments.work)
    disks = work / "disks"
    disks.mkdir(parents=True, exist_ok=True)
    findings: dict[str, object] = {}
    for name in arguments.only or ALWAYS:
        if name in CHAINS:
            scratch = Path(arguments.scratch)
            findings[name] = CHAINS[name](image, system, work, scratch, arguments.password)
            (work / "vm-report.json").write_text(json.dumps(findings, indent=2), encoding="utf-8")
            continue
        disk = overlay(disks, image, name)
        if name == "plain":
            esp = disks / "esp.img"
            with image.open("rb") as raw:
                raw.seek(ESP_OFFSET)
                esp.write_bytes(raw.read(ESP_BYTES))
            write_into(disk, ESP_OFFSET, source=plain_esp(disks, system, esp))
        if name == "corrupt":
            findings["changed byte"] = corrupted(image, system, disk)
        findings[name] = one_start(arguments, name, disk)
        (work / "vm-report.json").write_text(json.dumps(findings, indent=2), encoding="utf-8")
    print(json.dumps(findings, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

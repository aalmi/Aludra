"""A tablet moved from the old layout to the sealed one, in VMs (docs/updates.md).

Run by build/vm_check.py (`build/vm-check.sh migration`). Disks: build/vm_disks.py. In order:
1. The old frame (the image of `build/run.sh test`, one system partition) starts with the stick
   plugged in over USB. Over SSH it gets what a frame in use has: a paired phone (a token the check
   made up), an invented Wi-Fi, two changed settings and three uploaded test pictures. Then
   aludra-backup runs exactly as the owner runs it (`ssh root@<frame> sh -s < aludra-backup`).
2. Two starts from copies of the stick whose backup is broken (one changed byte) or gone: the
   installer stops, and not one byte of the tablet is written (its overlay stays empty).
3. The installation from the stick. The internal storage is an SD card here: QEMU has no eMMC
   for a PC, so the stick runs a copy of its system whose installer takes an SD card as well
   (build/vm_disks.py, sd_card_stick). These starts have no watchdog: writing the emulated card
   stalled the system for longer than its 30 s, and it reset in the middle. Power is cut while
   it copies the system. The next start from the stick installs again and puts the backup back.
4. The installed tablet starts without the stick: the same machine ID, SSH host key, time zone,
   Wi-Fi, settings and photos, the paired token still opens the API, a stranger still gets 401.
Every disk is a file in --scratch (about 9 GB), never a real drive. STICK_LABEL=FOTOS names the
photo volume of the stick as before the rename (build/vm_disks.py, stick).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from build import vm_disks
from build.vm_console import HTTP_OK, OVMF_VARS, Console
from build.vm_frame import Frame, api, collected, ssh, wait_for_ssh

# The token of a phone paired with the old frame, made up for the check
TOKEN = "vm-migration-" + "0123456789abcdef" * 3
SETTINGS = {"interval_s": 47, "time_zone": "Asia/Tokyo"}
WIFI = "ssid=Testnetz-VM\npassword=nur-ein-test-1234\n"
BOOT_S, BACKUP_S, INSTALL_S = 1200, 1800, 9000
TOOL = Path("/src/rootfs/usr/local/bin/aludra-backup")
LOG = "/run/aludra/install.log"
# Where install-sealed.sh puts system-a on the tablet: after efi (1 MiB on, 128 MiB long), 4 GiB
SYSTEM_A = (129 * vm_disks.MIB, (129 + 4096) * vm_disks.MIB)
# sfdisk --wipe-partitions clears the old signature at the start of system-a (one qcow2 cluster):
# only what lies behind it is the system. The cut waits for some MiB of it, at least one counts.
SIGNATURE = 64 * 1024
COPIED_WAIT, COPIED_MIN = 8 * vm_disks.MIB, vm_disks.MIB
# After a start from the stick: the card is mounted (or not) and the installer started (or not).
STARTED = (
    'for i in $(seq 60); do [ "$(systemctl show -P ActiveState aludra-card)" = activating ]'
    " || break; sleep 5; done; for u in aludra-card aludra-install; do"
    ' echo "$u=$(systemctl is-active $u)"; done;'
    ' echo "card=$(findmnt -no SOURCE,LABEL /media/card)";'
    " journalctl -b -o short-monotonic --no-pager -u aludra-card -u aludra-install | tail -n 25"
)
SERVICE = "PYTHONPATH=/usr/local/lib/aludra/service python3 -B -m frame_service.script_support"
# What both frames are asked: the old one before the backup, the installed one after it.
FACTS = {
    "machine id": "cat /etc/machine-id",
    "ssh host key": "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub",
    "time zone": "readlink -f /etc/localtime",
    "wifi": f"{SERVICE} wifi-names",
    "paired devices": "sha256sum < /srv/aludra/paired-devices.json",
    "uploaded photos": "ls /srv/aludra/photos | sort | sha256sum",
}
LOOK = (
    "findmnt -no SOURCE,OPTIONS /srv/aludra",
    "lsblk -no NAME,PARTLABEL,SIZE /dev/vda",
    "cat /etc/timezone; date +%Z",
    "systemctl --failed --no-legend",
    "systemctl --failed --no-legend --plain | cut -d' ' -f1 | xargs -r -n1"
    " journalctl -b -o short-monotonic --no-pager -n 15 -u",
    "ls -A /srv/aludra",
)


def paired_devices() -> str:
    """Return paired-devices.json with one phone whose token is TOKEN (only its hash is kept)."""
    digest = hashlib.sha256(TOKEN.encode()).hexdigest()
    entry = {"id": "0badc0de", "kind": "iphone", "paired_at": 1764547200, "token_sha256": digest}
    return json.dumps({"devices": [entry]})


def seed(key: Path, port: int, pictures: list[Path]) -> dict[str, Any]:
    """Give the old frame a paired phone, a Wi-Fi, settings and photos, as a frame in use has."""
    script = (
        "mount -o remount,rw / ; umask 077; mkdir -p /tmp/wifi"
        " && cat > /tmp/wifi/aludra-wifi.txt"
        f" && {SERVICE} store-wifi /tmp/wifi/ /srv/aludra/configuration"
    )
    ssh(key, script, WIFI.encode())
    devices = "cat > /srv/aludra/paired-devices.json && systemctl restart aludra"
    ssh(key, devices, paired_devices().encode())
    collected(lambda: api(port, "/api/v2/state", TOKEN)[0] == HTTP_OK, 300, "restarted frame")
    found: dict[str, Any] = {"settings": api(port, "/api/v2/settings", TOKEN, SETTINGS)[0]}
    found["uploads"] = [
        api(port, f"/api/v2/photos?name={p.name}", TOKEN, p.read_bytes())[0] for p in pictures
    ]
    found["stranger"] = api(port, "/api/v2/state")[0]
    return found


def frame_view(port: int) -> dict[str, Any]:
    """Return what the API shows a paired phone: the photo ids and the two settings."""
    _, photos = api(port, "/api/v2/photos?limit=100", TOKEN)
    _, state = api(port, "/api/v2/state", TOKEN)
    text = json.dumps(state)
    return {
        "photo ids": sorted(p["id"] for p in (photos or {}).get("photos", [])),
        "settings kept": all(f'"{k}": {json.dumps(v)}' in text for k, v in SETTINGS.items()),
    }


def old_frame(disks: dict[str, Any], work: Path, key: Path) -> dict[str, Any]:
    """Part 1 of 4: the old frame in use, then aludra-backup onto the stick."""
    drives = Frame.virtio(disks["tablet"], "raw") + Frame.usb(disks["stick"])
    with Frame(work, "migration-old", disks["vars"], drives) as frame:
        report: dict[str, Any] = {"ssh after s": wait_for_ssh(key, frame, BOOT_S)}
        collected(lambda: api(frame.http_port, "/")[0] == HTTP_OK, BOOT_S, "old frame")
        report["seeded"] = seed(key, frame.http_port, disks["pictures"])
        report["facts"] = {name: ssh(key, line).stdout.strip() for name, line in FACTS.items()}
        report["view"] = frame_view(frame.http_port)
        begin = time.monotonic()
        done = ssh(key, "sh -s", TOOL.read_bytes(), BACKUP_S, check=False)
        report["backup"] = {
            "status": done.returncode,
            "seconds": round(time.monotonic() - begin, 1),
            "said": (done.stdout + done.stderr).strip().splitlines()[-14:],
        }
        report["boot entries"] = ssh(key, "efibootmgr", check=False).stdout.splitlines()
        ssh(key, "systemctl poweroff", check=False)
        frame.wait_off(300)
    if report["backup"]["status"] != 0:
        raise RuntimeError(f"aludra-backup failed: {report['backup']}")
    return report


def stick_start(disks: dict[str, Any], work: Path, name: str, drives: tuple[Path, Path],
                password: str) -> Frame:  # fmt: skip
    """Return a running VM started from the stick (drives: stick, tablet), logged in.

    The firmware keeps the variables of disks["firmware"], by default those the old frame left.
    """
    stick, tablet = drives
    variables = work / f"{name}-vars.fd"
    shutil.copy(disks.get("firmware", disks["vars"]), variables)
    kind = "qcow2" if stick.suffix == ".qcow2" else "raw"
    drives_of_vm = Frame.sd_card(tablet) + Frame.usb(stick, kind)
    frame = Frame(work, name, variables, drives_of_vm, watchdog=False).__enter__()
    frame.console.patience = 3.0
    frame.console.wait_for("login:", BOOT_S)
    settled_login(frame.console, password)
    frame.started = frame.console.run(STARTED, timeout_s=400).splitlines()
    card = next((line for line in frame.started if line.startswith("card=")), "card=")
    if "aludra-install=active" not in frame.started or card.split()[-1] != disks["label"]:
        frame.__exit__(None, None, None)
        raise RuntimeError(f"the installer did not start from {disks['label']}: {frame.started}")
    return frame


def settled_login(console: Console, password: str) -> None:
    """Log in and wait until the shell no longer echoes what is typed.

    The prompt the login waits for also stands in the echo of the line that sets it, so the next
    command could be typed while the echo is still on, and its output read wrongly.
    """
    console.log_in(password)
    time.sleep(5)
    console.run("stty -echo", timeout_s=120)


def picture(console: Console, wanted: tuple[str, ...]) -> str:
    """Return which picture of the installer is shown, if it is one of `wanted`, '' otherwise."""
    try:
        shown = console.run("pgrep -a mpv | grep -o 'install-[a-z]*' | tail -n 1", timeout_s=60)
    except TimeoutError:
        return ""
    name = shown.strip().removeprefix("install-")
    return name if name in wanted else ""


def copying(console: Console) -> bool:
    """Tell whether the installer has begun to copy the system onto the tablet."""
    try:
        count = console.run(f"grep -c '^+ dd if=' {LOG} 2>/dev/null || true", timeout_s=60)
    except TimeoutError:
        return False
    return count.strip().isdigit() and int(count) > 0


def spoiled_stick(disks: dict[str, Any], scratch: Path, what: str) -> Path:
    """Return an overlay of the stick whose backup has one byte changed (broken) or is gone."""
    fotos = scratch / "fotos-changed.img"
    vm_disks.take_fotos(disks["stick"], fotos)
    if what == "broken":
        part = scratch / "part"
        vm_disks.run("mcopy", "-o", "-i", fotos, "::/aludra-backup/data.tar.000", part)
        data = bytearray(part.read_bytes())
        data[len(data) // 2] ^= 0xFF
        part.write_bytes(bytes(data))
        vm_disks.run("mcopy", "-o", "-i", fotos, part, "::/aludra-backup/data.tar.000")
        part.unlink()
    else:
        vm_disks.run("mdeltree", "-i", fotos, "::/aludra-backup")
    stick = vm_disks.overlay(disks["stick"], scratch / f"stick-{what}.qcow2")
    vm_disks.put_fotos_over(fotos, disks["stick"], stick)
    fotos.unlink()
    return stick


def refusal(disks: dict[str, Any], work: Path, what: str, password: str) -> dict[str, Any]:
    """Part 2 of 4: a stick whose backup is broken or gone. The tablet stays untouched."""
    scratch = disks["scratch"]
    stick = spoiled_stick(disks, scratch, what)
    tablet = vm_disks.overlay(disks["tablet"], scratch / f"tablet-{what}.qcow2")
    frame = stick_start(disks, work, f"migration-{what}", (stick, tablet), password)
    try:
        ended = collected(lambda: picture(frame.console, ("failed", "done")), INSTALL_S, "end")
        log = frame.console.run(f"tail -n 8 {LOG}", timeout_s=60).splitlines()
    finally:
        frame.__exit__(None, None, None)
    written = vm_disks.written(tablet)
    return {
        "started": frame.started,
        "screen": ended,
        "log": log,
        "bytes written to the tablet": written,
    }


def system_on_disk(disks: dict[str, Any]) -> int:
    """Return how many bytes of the system QEMU has written into system-a of the tablet."""
    start, end = SYSTEM_A
    return vm_disks.written(disks["installed"], start + SIGNATURE, end)


def cut_power(frame: Frame, disks: dict[str, Any]) -> dict[str, Any]:
    """Wait until the installer copies the system onto the tablet, then end QEMU.

    The cut waits for some MiB of the system on the disk (at most ten minutes). While it copies,
    the console of the VM may answer too late: the log is then noted as not readable. That the cut
    came in the middle of the copy is told by the disk itself, the bytes QEMU had written into
    system-a, more than one MiB and fewer than the system has. Otherwise the check fails.
    """
    begin = time.monotonic()
    found: dict[str, Any] = {}
    try:
        collected(lambda: copying(frame.console), INSTALL_S, "copy of the system")
        with contextlib.suppress(TimeoutError):
            collected(lambda: system_on_disk(disks) > COPIED_WAIT, 600, "system on the tablet")
        found["power cut after s"] = round(time.monotonic() - begin, 1)
        try:
            found["log at the cut"] = frame.console.run(f"tail -n 3 {LOG}").splitlines()
        except TimeoutError:
            found["log at the cut"] = ["(not readable: the console answered too late)"]
    finally:
        frame.__exit__(None, None, None)
    found["system bytes on the tablet at the cut"] = copied = system_on_disk(disks)
    found["system bytes in all"] = disks["system bytes"]
    found["cut while copying"] = COPIED_MIN < copied < disks["system bytes"]
    if not found["cut while copying"]:
        raise RuntimeError(f"the power cut did not come while the system was copied: {found}")
    return found


def install(disks: dict[str, Any], work: Path, password: str) -> dict[str, Any]:
    """Part 3 of 4: install from the stick, power cut while the system is copied, install again.

    The cut ends QEMU itself, as the battery would: what it had not written is lost.
    """
    drives = (disks["stick"], disks["installed"])
    frame = stick_start(disks, work, "migration-install", drives, password)
    report: dict[str, Any] = {"at the start": frame.started}
    report["firmware"] = frame.console.run("efibootmgr").splitlines()
    report.update(cut_power(frame, disks))
    disks["firmware"] = work / "migration-install-vars.fd"
    frame = stick_start(disks, work, "migration-again", drives, password)
    try:
        again = time.monotonic()
        report["after the cut"] = frame.started
        ended = collected(lambda: picture(frame.console, ("failed", "done")), INSTALL_S, "end")
        report["screen"] = ended
        report["second installation s"] = round(time.monotonic() - again, 1)
        steps = f"grep -E '^\\+ (tar|sfdisk|sha256sum)' {LOG}"
        report["steps"] = frame.console.run(steps).splitlines()
        frame.wait_off(600)
    finally:
        frame.__exit__(None, None, None)
    report["stick afterwards"] = sorted(vm_disks.card_files(disks["stick"], disks["scratch"]))
    return report


def installed(
    disks: dict[str, Any], work: Path, before: dict[str, str], password: str
) -> dict[str, Any]:
    """Part 4 of 4: the installed tablet on its own, compared with the old frame."""
    drives = Frame.virtio(disks["installed"], "qcow2")
    with Frame(work, "migration-installed", work / "migration-again-vars.fd", drives) as frame:
        console = frame.console
        console.patience = 3.0
        console.wait_for("login:", BOOT_S)
        settled_login(console, password)
        collected(lambda: api(frame.http_port, "/")[0] == HTTP_OK, BOOT_S, "service")
        report: dict[str, Any] = {
            "service answers after s": round(time.monotonic() - frame.started_at, 1)
        }
        facts = {name: console.run(line, timeout_s=120) for name, line in FACTS.items()}
        report["same as the old frame"] = {name: facts[name] == before[name] for name in FACTS}
        report["facts"] = facts
        report["view"] = frame_view(frame.http_port)
        report["stranger"] = api(frame.http_port, "/api/v2/state")[0]
        for line in LOOK:
            report[line] = console.run(line, timeout_s=120).splitlines()
    return report


def kept(work: Path, report: dict[str, Any]) -> None:
    """Write what the phases found so far: a later phase that fails loses nothing of them."""
    (work / "vm-migration.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


def run_migration(
    image: Path, system: Path, work: Path, scratch: Path, password: str
) -> dict[str, Any]:
    """Run the four phases. Return what they found."""
    out = image.parent
    scratch.mkdir(parents=True, exist_ok=True)
    key = scratch / "migration-key"
    for old in (key, key.with_suffix(".pub")):
        old.unlink(missing_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    disks: dict[str, Any] = {"scratch": scratch, "vars": work / "migration-vars.fd"}
    disks["vars"].write_bytes(OVMF_VARS.read_bytes())
    disks["tablet"] = vm_disks.old_tablet(out / "aludra-test.img", scratch, key)
    label = os.environ.get("STICK_LABEL") or "ALUDRA"
    disks["label"] = label
    disks["stick"] = vm_disks.stick(out / "aludra-stick-head.img", scratch, label)
    vm_disks.sd_card_stick(disks["stick"], system, scratch)
    disks["system bytes"] = system.stat().st_size
    disks["pictures"] = vm_disks.jpegs(image, scratch)
    report: dict[str, Any] = {"stick label": label}
    kept(work, report)
    report["old frame"] = old_frame(disks, work, key)
    kept(work, report)
    for what in ("broken", "gone"):
        report[f"stick with the backup {what}"] = refusal(disks, work, what, password)
        kept(work, report)
    disks["installed"] = vm_disks.overlay(disks["tablet"], scratch / "installed.qcow2")
    report["installation"] = install(disks, work, password)
    kept(work, report)
    after = installed(disks, work, report["old frame"]["facts"], password)
    after["photos and settings as before"] = after["view"] == report["old frame"]["view"]
    report["installed tablet"] = after
    kept(work, report)
    if after["systemctl --failed --no-legend"]:
        raise RuntimeError(f"units failed on the installed tablet: {after}")
    return report

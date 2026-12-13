"""The disks of the migration check (build/vm_migration.py): an old tablet, a stick, overlays.

Made from the images of the build in the container of build/vm-check.sh, never on the machine
of the developer and never on a real drive: every disk here is a file.
- The tablet of the old layout comes from `build/run.sh test`: its photo partition goes (a
  tablet has none inside), the system partition is named FRINTERN as on a tablet, and the disk
  grows to 16 GiB (the eMMC QEMU emulates wants a power of two). A throwaway key lets the check
  in over SSH, as the owner logs in: the image of the test build has none.
- The stick is what write-stick.sh <disk> sealed makes of out/aludra-stick-head.img: the photo
  volume ALUDRA stretched to its end (here 1 GiB) and formatted. With STICK_LABEL=FOTOS its file
  system is named FOTOS, as on a stick written before the rename and kept by write-stick.sh.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from build.vm_update import variant

GIB, MIB = 1024**3, 1024**2
SECTOR = 512
TABLET_BYTES = 16 * GIB
FOTOS_BYTES = GIB
FOTOS_NUMBER = 5
# What the check needs on the old tablet: its key for root, the SSH server on (as access.sh does
# it for a build with a key), the host keys made at the first start.
ALLOW_SSH = """cd /root/.ssh
write {key} authorized_keys
sif /root/.ssh/authorized_keys mode 0100600
sif /root/.ssh/authorized_keys uid 0
sif /root/.ssh/authorized_keys gid 0
symlink /etc/systemd/system/multi-user.target.wants/ssh.service /usr/lib/systemd/system/ssh.service
symlink /etc/systemd/system/sshd.service /usr/lib/systemd/system/ssh.service
symlink /etc/systemd/system/multi-user.target.wants/aludra-ssh-host-keys.service \
/etc/systemd/system/aludra-ssh-host-keys.service
"""


def run(*command: object, data: bytes | None = None) -> str:
    """Run a program. Return what it printed. Fails with its message."""
    done = subprocess.run(
        [str(part) for part in command], input=data, capture_output=True, check=False
    )
    if done.returncode != 0:
        raise RuntimeError(f"{command[0]} failed: {done.stderr.decode(errors='replace')[-800:]}")
    return done.stdout.decode(errors="replace")


def partitions(disk: Path) -> list[dict[str, object]]:
    """Return the partitions of a disk as sfdisk names them (start and size in sectors)."""
    table = json.loads(run("sfdisk", "-J", disk))["partitiontable"]
    return list(table["partitions"])


def place(disk: Path, number: int) -> tuple[int, int]:
    """Return offset and length in bytes of partition `number` of a disk."""
    entry = next(p for p in partitions(disk) if str(p["node"]).endswith(str(number)))
    return int(str(entry["start"])) * SECTOR, int(str(entry["size"])) * SECTOR


def old_tablet(old_image: Path, scratch: Path, key: Path) -> Path:
    """Return the internal storage of a tablet with the old layout: FRBOOT and FRINTERN."""
    tablet = scratch / "tablet.raw"
    run("cp", "--sparse=always", old_image, tablet)
    run("sfdisk", "-q", "--delete", tablet, "3")
    os.truncate(tablet, TABLET_BYTES)
    run("sfdisk", "-q", "--relocate", "gpt-bak-std", tablet)
    run("sfdisk", "-q", "--part-label", tablet, "2", "FRINTERN")
    offset, length = place(tablet, 2)
    system = scratch / "frintern.img"
    run("dd", f"if={tablet}", f"of={system}", "bs=4M", f"skip={offset}", f"count={length}",
        "iflag=skip_bytes,count_bytes", "conv=sparse", "status=none")  # fmt: skip
    commands = scratch / "allow-ssh.debugfs"
    commands.write_text(ALLOW_SSH.format(key=key.with_suffix(".pub")), encoding="utf-8")
    run("debugfs", "-w", "-f", commands, system)
    wanted = run("debugfs", "-R", "ls /etc/systemd/system/multi-user.target.wants", system)
    if "ssh.service" not in wanted or "authorized_keys" not in run(
        "debugfs", "-R", "ls /root/.ssh", system
    ):
        raise RuntimeError("the key or the SSH server did not get into the old tablet")
    run("dd", f"if={system}", f"of={tablet}", "bs=4M", f"seek={offset}", "oflag=seek_bytes",
        "conv=notrunc", "status=none")  # fmt: skip
    system.unlink()
    return tablet


LABELS = ("ALUDRA", "FOTOS")


def stick(head: Path, scratch: Path, label: str = "ALUDRA") -> Path:
    """Return a stick as write-stick.sh <disk> sealed writes it: ALUDRA stretched and formatted.

    `label` FOTOS names only the file system so, as on a stick whose volume FOTOS of an earlier
    run write-stick.sh kept. The partition keeps the name ALUDRA of the head, as the script
    writes it in the new table.
    """
    if label not in LABELS:
        raise ValueError(f"the photo volume is ALUDRA or FOTOS, not {label!r}")
    disk = scratch / "stick.raw"
    run("cp", "--sparse=always", head, disk)
    os.truncate(disk, head.stat().st_size + FOTOS_BYTES + MIB)
    run("sfdisk", "-q", "--relocate", "gpt-bak-std", disk)
    run("sfdisk", "-q", "--no-reread", "-N", str(FOTOS_NUMBER), disk, data=b", +\n")
    _, length = place(disk, FOTOS_NUMBER)
    fotos = scratch / "fotos.img"
    fotos.unlink(missing_ok=True)
    run("mkfs.vfat", "-F", "32", "-n", label, "-C", fotos, length // 1024)
    put_fotos(fotos, disk)
    fotos.unlink()
    return disk


def take_fotos(disk: Path, fotos: Path) -> None:
    """Copy the photo partition of a stick (a raw file) into a file of its own."""
    offset, length = place(disk, FOTOS_NUMBER)
    run("dd", f"if={disk}", f"of={fotos}", "bs=4M", f"skip={offset}", f"count={length}",
        "iflag=skip_bytes,count_bytes", "conv=sparse", "status=none")  # fmt: skip


def put_fotos(fotos: Path, disk: Path) -> None:
    """Write a photo partition back into a stick (a raw file)."""
    offset, _ = place(disk, FOTOS_NUMBER)
    run("dd", f"if={fotos}", f"of={disk}", "bs=4M", f"seek={offset}", "oflag=seek_bytes",
        "conv=notrunc", "status=none")  # fmt: skip


def put_fotos_over(fotos: Path, stick_raw: Path, overlay: Path) -> None:
    """Write a photo partition into a qcow2 overlay of the stick, which stays as it is."""
    offset, length = place(stick_raw, FOTOS_NUMBER)
    run("qemu-io", "-f", "qcow2", "-c", f"write -s {fotos} {offset} {length}", overlay)


def overlay(base: Path, path: Path, size: int | None = None) -> Path:
    """Return a fresh qcow2 overlay over a raw disk (the disk itself is never written)."""
    path.unlink(missing_ok=True)
    command = ["qemu-img", "create", "-q", "-f", "qcow2", "-b", str(base), "-F", "raw", str(path)]
    run(*command, *([str(size)] if size else []))
    return path


def written(path: Path, start: int = 0, end: int | None = None) -> int:
    """Return how many bytes were written into a qcow2 overlay since it was made.

    With `start` and `end` only those between the two offsets count. It may be asked while QEMU
    still writes into the overlay (-U).
    """
    entries = json.loads(run("qemu-img", "map", "-U", "--output=json", path))
    total = 0
    for entry in entries:
        if entry["depth"] != 0 or not entry.get("present"):
            continue
        first, length = int(entry["start"]), int(entry["length"])
        last = first + length if end is None else min(first + length, end)
        total += max(0, last - max(first, start))
    return total


def card_files(disk: Path, scratch: Path) -> dict[str, str]:
    """Return the files in the top folder of ALUDRA of a stick, the small ones with their text."""
    fotos = scratch / "fotos-read.img"
    take_fotos(disk, fotos)
    names = run("mdir", "-b", "-i", fotos, "::/").split()
    found = {}
    for name in names:
        short = name.rstrip("/").split("/")[-1]
        text = run("mtype", "-i", fotos, name) if short.endswith(".txt") else "(folder)"
        found[short] = text[-3000:]
    fotos.unlink()
    return found


def jpegs(install_image: Path, scratch: Path) -> list[Path]:
    """Return the sample pictures the build put on ALUDRA of the install image (no real photo)."""
    offset, _ = place(install_image, FOTOS_NUMBER)
    pictures = []
    for number in (1, 2, 3):
        picture = scratch / f"test{number}.jpg"
        run("mcopy", "-o", "-i", f"{install_image}@@{offset}", f"::/test{number}.jpg", picture)
        pictures.append(picture)
    return pictures


# QEMU offers no eMMC on a PC (`-device emmc` is not pluggable), only an SD card, and the
# installer takes nothing but an eMMC (device/type MMC). The stick of the check therefore runs a
# copy of the system in which that one test also takes an SD card. The emulated start is five to
# ten times slower than the tablet: the card gets ten minutes to be mounted instead of one
# (a drop-in, like the longer first start of build/vm_update.py). Nothing else differs.
SD_CARD_TEST = '[ "$(cat "$b/device/type" 2>/dev/null)" = "MMC" ] || continue'
SD_CARD_TOO = 'case "$(cat "$b/device/type" 2>/dev/null)" in MMC | SD) ;; *) continue ;; esac'
INSTALLER = "/usr/local/bin/aludra-install"
CARD_UNIT = "/etc/systemd/system/aludra-card.service.d"
SLOWER_CARD = "[Service]\nTimeoutStartSec=600\n"
SLOT_A = 1 + 128  # MiB from the start of the stick


def sd_card_stick(stick_disk: Path, system: Path, scratch: Path) -> str:
    """Put the copy of the system that installs onto an SD card into slot A of the stick.

    Returns its root hash, which goes into the grubenv of the stick as A_ROOTHASH.
    """
    original = scratch / "aludra-install"
    run("debugfs", "-R", f"dump {INSTALLER} {original}", system)
    text = original.read_text(encoding="utf-8")
    if SD_CARD_TEST not in text:
        raise RuntimeError("the installer no longer tests the type of the drive as expected")
    original.write_text(text.replace(SD_CARD_TEST, SD_CARD_TOO), encoding="utf-8")
    slower = scratch / "card-vm.conf"
    slower.write_text(SLOWER_CARD, encoding="utf-8")
    extra = f"rm {INSTALLER}\nwrite {original} {INSTALLER}\nsif {INSTALLER} mode 0100755\n"
    extra += f"mkdir {CARD_UNIT}\nwrite {slower} {CARD_UNIT}/vm.conf\n"
    roothash = variant(system, scratch, "sd-card", extra).read_text(encoding="utf-8").strip()
    image = scratch / "sd-card.img"
    run("dd", f"if={image}", f"of={stick_disk}", "bs=4M", f"seek={SLOT_A * MIB}",
        "oflag=seek_bytes", "conv=notrunc", "status=none")  # fmt: skip
    image.unlink()
    offset, _ = place(stick_disk, 1)
    env = scratch / "grubenv"
    run("mcopy", "-o", "-i", f"{stick_disk}@@{offset}", "::/EFI/BOOT/grubenv", env)
    run("grub-editenv", env, "set", f"A_ROOTHASH={roothash}")
    run("mcopy", "-o", "-i", f"{stick_disk}@@{offset}", env, "::/EFI/BOOT/grubenv")
    return roothash

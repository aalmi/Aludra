#!/usr/bin/python3
"""Whom the sealed system trusts with an update (docs/updates.md).

    trust.py assemble <factory dir> <own dir> <keyring>
        Puts together the keyring RAUC checks every bundle against, before RAUC starts
        (update/prepare): the root certificate of the project and its CRL, which the system
        carries (<factory dir>), and, the developer option, the certificate and CRL of an own
        root an owner put onto the data area (<own dir>). An own file OpenSSL cannot read is left
        out with a line for the journal: in the keyring it would make RAUC refuse every bundle,
        those of the project too. The own part alone goes beside it (own.pem), for `own`.
    trust.py own <mount point> <keyring>
        For a handler of RAUC: exit 0 when the bundle mounted there is signed under an own root,
        1 when not (then it is the project's: RAUC took it). RAUC tells a handler nothing of the
        signer (RAUC_BUNDLE_SPKI_HASHES reaches only the hooks of a bundle, seen in the VM), so
        this asks `rauc info` again, with the own part of the keyring only. The bundle is the
        file behind the loop device of the mount, or, streamed through NBD, the address
        update/check.py noted (STREAMED). Whatever cannot be found or checked counts as the
        project's: the stricter rules of update/pre-install then apply.

Only files ending in .pem are read. Python's ssl reads them with the same function of OpenSSL as
RAUC does, which is the test of whether RAUC could.
"""

from __future__ import annotations

import re
import ssl
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

PEM = re.compile(r"-----BEGIN (CERTIFICATE|X509 CRL)-----")
CRL = "X509 CRL"
OWN_KEYRING = "own.pem"
STREAMED = Path("/run/aludra/rauc/streamed")
MOUNTS = Path("/proc/self/mountinfo")
BLOCK = Path("/sys/dev/block")
LOOPS = Path("/sys/block")
# The field of a line of mountinfo that names the mount point (the third names the device)
MOUNT_FIELD = 4

Run = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a program and keep what it printed."""
    return subprocess.run(command, capture_output=True, text=True, check=False, timeout=600)


def say(text: str) -> None:
    """Write a line for the journal."""
    print(f"trust: {text}", file=sys.stderr, flush=True)


def readable(path: Path) -> bool:
    """Tell whether OpenSSL reads the file as certificates and CRLs, at least one of them."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        context.load_verify_locations(cafile=str(path))
    except (ssl.SSLError, OSError, ValueError):
        return False
    stats = context.cert_store_stats()
    return stats.get("x509", 0) + stats.get("crl", 0) > 0


def pem_files(folder: Path) -> list[Path]:
    """Return the .pem files of a folder in the order of their names, [] without the folder."""
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir() if path.suffix == ".pem" and path.is_file())


def write(path: Path, parts: list[str]) -> None:
    """Write PEM texts one after the other, whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(path.name + ".new")
    fresh.write_text("".join(part if part.endswith("\n") else part + "\n" for part in parts))
    fresh.replace(path)


def assemble(factory: Path, own: Path, keyring: Path) -> int:
    """Write the keyring from the factory certificates and the readable own ones. Return 0."""
    parts = [path.read_text(encoding="ascii", errors="replace") for path in pem_files(factory)]
    owned = []
    for path in pem_files(own):
        if not readable(path):
            say(f"left out {path}: OpenSSL cannot read it as certificates and CRLs")
            continue
        text = path.read_text(encoding="ascii", errors="replace")
        if CRL not in PEM.findall(text):
            say(f"{path} carries no CRL: RAUC takes a bundle signed under it only with one")
        say(f"trusted from the data area as well: {path}")
        owned.append(text)
    write(keyring, parts + owned)
    write(keyring.with_name(OWN_KEYRING), owned)
    return 0


def mounted_device(mount_point: str) -> str:
    """Return major:minor of what is mounted at this point, '' if nothing is."""
    try:
        lines = MOUNTS.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        fields = line.split()
        if len(fields) > MOUNT_FIELD and fields[MOUNT_FIELD] == mount_point:
            return fields[2]
    return ""


def bundle_source(mount_point: str) -> str:
    """Return the file or address of the bundle RAUC mounted there, '' when not found.

    RAUC mounts a bundle through dm-verity, on a loop device over the file or on an NBD device
    when it streams.
    """
    device = mounted_device(mount_point)
    slaves = BLOCK / device / "slaves"
    if not device or not slaves.is_dir():
        return ""
    for slave in sorted(slaves.iterdir()):
        backing = LOOPS / slave.name / "loop/backing_file"
        if backing.is_file():
            return backing.read_text(encoding="utf-8").strip()
        if slave.name.startswith("nbd") and STREAMED.is_file():
            return STREAMED.read_text(encoding="utf-8").strip()
    return ""


def signed_by_own(mount_point: str, keyring: Path, command: Run = run) -> bool:
    """Tell whether the mounted bundle is signed under an own root (the developer option)."""
    own = keyring.with_name(OWN_KEYRING)
    if not own.is_file() or not PEM.search(own.read_text(encoding="ascii", errors="replace")):
        return False
    source = bundle_source(mount_point)
    if not source:
        say("cannot find the bundle to ask who signed it: counted as the project's")
        return False
    return command(["rauc", f"--keyring={own}", "info", source]).returncode == 0


def main(arguments: list[str]) -> int:
    """Run the command the arguments name."""
    command, rest = (arguments[0], arguments[1:]) if arguments else ("", [])
    if command == "assemble" and len(rest) == len(("factory", "own", "keyring")):
        return assemble(Path(rest[0]), Path(rest[1]), Path(rest[2]))
    if command == "own" and len(rest) == len(("mount point", "keyring")):
        return 0 if signed_by_own(rest[0], Path(rest[1])) else 1
    say("usage: trust.py assemble <factory dir> <own dir> <keyring> | own <mount point> <keyring>")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

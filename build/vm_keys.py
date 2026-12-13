"""Throwaway keys of updates for the VM (build/vm_update.py, build/vm_signature.py).

Made with build/update-keys.sh, as the publisher makes the real ones, and thrown away with the
container of build/vm-check.sh: a root with its CRL and a signing key issued by it. Never the
keys of the project.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

KEYS = "build/update-keys.sh"


@dataclass(frozen=True)
class Keys:
    """A root, its CRL and a signing key, as files."""

    folder: Path
    cert: Path
    key: Path
    keyring: Path


def make_keys(work: Path, name: str) -> Keys:
    """Make a root and a signing key in <work>/keys-<name>. Return where they lie.

    `keyring`: root certificate and CRL in one file, what a device trusts.
    """
    folder = work / f"keys-{name}"
    environment = os.environ | {"ALUDRA_ROOT_PASSPHRASE": f"throwaway {name}"}
    for words in (["root", str(folder), name], ["signing", str(folder), name]):
        subprocess.run(["bash", KEYS, *words], check=True, capture_output=True, env=environment)
    keyring = folder / "keyring.pem"
    keyring.write_text(
        (folder / "root.pem").read_text(encoding="ascii")
        + (folder / "root.crl.pem").read_text(encoding="ascii"),
        encoding="ascii",
    )
    return Keys(folder, folder / f"signing-{name}.pem", folder / f"signing-{name}.key", keyring)

"""The sample tree of the tests of build/rename-project.py, and how to look at it after a run."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

from build.rename_rules import DEVICE_CONTRACT, KEPT_PATHS, LABELS, LOCK_LINE, PRIVATE
from tests.lib.paths import REPO

TOOL = REPO / "build/rename-project.py"
OLD = re.compile("aludra", re.IGNORECASE)

# The sample tree: a few lines of each kind the real tree has.
SAMPLE = {
    "rootfs/usr/local/bin/aludra-mount-card": (
        "#!/bin/sh\n"
        "# Order: 1. the drive named ALUDRA or FOTOS, 2. the first card\n"
        "# The names of a photo volume: ALUDRA, and FOTOS of older sticks.\n"
        "# Exactly these, in capitals: the system partition of the sealed system is named aludra.\n"
        'CARD_LABELS="ALUDRA FOTOS"\n'
        "mkdir -p /run/aludra && echo ALUDRA_TEST=$ALUDRA_TEST > /srv/aludra/x\n"
    ),
    "rootfs/usr/local/bin/aludra-backup": (
        "#!/bin/sh\n"
        'case "$(lsblk -no PARTLABEL "$1")" in ALUDRA|FOTOS) ;; *) exit 1 ;; esac\n'
        'NAME=aludra\nACCOUNTS="aludra aludra-plugin"\nmkdir aludra-backup/\n'
    ),
    "build/sealed.sh": (
        "mke2fs -q -t ext4 -L aludra -U x\n"
        "size=64MiB, name=ALUDRA, uuid=F07A\n"
        "compatible=aludra-baytrail\n"
        "source /boot/grub/aludra.cfg\n"
        "load_env ALUDRA_STICK\n"
        "cp out/aludra-install.img aludra.local\n"
    ),
    "migration/aludra_migrate/layout.py": (
        '"""Old state fotorahmen, new state Aludra."""\n'
        'OLD_HOST, NEW_HOST = "fotorahmen", "aludra"\n'
        'LEGACY = ("Fotablet", "FOTOS", "FRINTERN")\n'
    ),
    "migration/aludra_migrate/__init__.py": "",
    "remote/texts/fr.json": '{"loading": "Chargement d\u2019Aludra…", "x": "Aludra est prêt."}\n',
    "remote/texts/it.json": '{"not_paired": "Non è associato ad Aludra."}\n',
    ".gitignore": "out/\ncard-template/aludra-wifi.txt\n",
    "card-template/README.md": "Put your Wi-Fi file here, named `aludra-wifi.txt`.\n",
    "remote/page.js": "window.aludraErrors = []\nconst x = 'aludraTestFailedInPage'\n",
    "README.md": "# Aludra\n\nThe project is called **Aludra**, after the star.\n"
    "git clone https://github.com/aalmi/Aludra.git\nAludras Fotos\n",
    "package-lock.json": '{"name": "aludra",\n "integrity": "sha512-aludraXYZ"}\n',
    "build/rename_rules.py": 'OLD = "Aludra"\n',
    "rootfs/usr/local/bin/aludra-install": 'efibootmgr -c -d "$TARGET" -p 1 -L Aludra\n',
    "docs/updates.md": "The photo volume was renamed to ALUDRA, sticks before keep FOTOS.\n",
    "notes/history.md": "<!-- rename-project: keep this file -->\nWhy the name is Aludra.\n",
    "pyproject.toml": "[tool.ruff]\nline-length = 100\n",
    ".workdir/settings.json": '{"aludra": 1}\n',
    f"{PRIVATE}/notes.md": "Aludra privat\n",
}
LOGO = b"\x89PNG\r\n\x1a\n\x00Aludra\x00"


def commit(root: Path) -> None:
    """Commit everything in the sample repository, so that it is clean."""
    git(root, "add", "-A")
    git(
        root,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@localhost",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "sample",
    )


def git(root: Path, *words: str) -> str:
    """Run git in the sample repository."""
    command = ["git", "-C", str(root), *words]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def make_tree(folder: Path) -> Path:
    """Write the sample tree into a fresh git repository, committed."""
    root = folder / "tree"
    for path, text in SAMPLE.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    (root / "branding").mkdir()
    (root / "branding/logo.png").write_bytes(LOGO)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    commit(root)
    return root


def run(
    root: Path, *words: str, name: str = "Testname", path: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the tool on the sample tree, with a PATH of its own if `path` is given."""
    command = [sys.executable, "-B", str(TOOL), "--root", str(root), "--name", name]
    environment = {**os.environ, "PATH": path} if path is not None else None
    return subprocess.run(
        [*command, *words], capture_output=True, text=True, check=False, env=environment
    )


def snapshot(root: Path) -> dict[str, bytes]:
    """Return every file below `root` (without .git) with its content."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def unexplained(root: Path, labels_kept: bool) -> list[str]:
    """Return every place of the old name that neither a kept path nor a kept pattern explains."""
    rules = [rule.pattern for rule in DEVICE_CONTRACT]
    rules += (
        [rule.pattern for rule in LABELS] if labels_kept else [r"ALUDRA(?=[| ]FOTOS| or FOTOS)"]
    )
    rules.append(LOCK_LINE.pattern + ".*")
    rules.append(r"(?m)^card-template/aludra-wifi\.txt$")  # kept beside the new pattern
    places = []
    for path, data in snapshot(root).items():
        if path.startswith(f"{PRIVATE}/") or path == "notes/history.md":
            continue
        if any(fnmatch.fnmatchcase(path, rule.pattern) for rule in KEPT_PATHS):
            continue
        if b"\0" in data:
            continue  # binary: the report lists it as manual work
        text = data.decode("utf-8")
        covered = {i for rule in rules for m in re.finditer(rule, text) for i in range(*m.span())}
        places += [f"{path}: {m.group(0)}" for m in OLD.finditer(text) if m.start() not in covered]
    return places

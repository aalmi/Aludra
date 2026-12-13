#!/usr/bin/env python3
"""Builds the bundle that moves an existing device to Aludra (docs/updates.md).

Usage: build/migration_bundle.py [--use-built-display]

Writes out/aludra-migration.tar.gz and out/aludra-migration.tar.gz.sha256. The archive
holds one folder, aludra-migration/, with

  aludra-migrate   the migration tool (migration/aludra_migrate as one zip python3 runs)
  files/             what goes onto the device, laid out as there: rootfs/, the program
                     (build/program.sh), the built display (build/display.sh), the version
  manifest.json      checksum and mode of every file. The tool checks the bundle against it

The display is built first (display/tools/build.sh, needs Docker). --use-built-display takes
the one in display/dist as it is. The same scripts as for the image place the files, so the
device gets exactly what an image of this commit holds. Dates come from the last commit.
"""

from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import json
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NAME = "aludra-migration"
DISPLAY = "display/dist/usr/local/lib/aludra/display/aludra-display"
VERSION_FILE = "usr/local/share/aludra/version"
TOOL, MANIFEST, FILES = "aludra-migrate", "manifest.json", "files"
PACKAGE = "migration/aludra_migrate"
TOOL_MAIN = "import sys\n\nfrom aludra_migrate.cli import main\n\nsys.exit(main())\n"
ZIP_EPOCH = 315_532_800  # 1980-01-01: a zip file cannot say anything earlier
CHUNK = 1024 * 1024


class BundleError(Exception):
    """The bundle cannot be built. The message says why."""


def build_epoch(project: Path) -> int:
    """Return the time of the last commit, or now outside a checkout."""
    done = subprocess.run(
        ["git", "log", "-1", "--format=%ct"],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )
    return (
        int(done.stdout.strip())
        if done.returncode == 0 and done.stdout.strip()
        else int(time.time())
    )


def place_files(project: Path, root: Path, epoch: int) -> None:
    """Put the files of the device below `root` with the scripts of the image build."""
    if not (project / DISPLAY).is_file():
        raise BundleError("the display is not built: run display/tools/build.sh first")
    for script in ("rootfs.sh", "program.sh", "display.sh"):
        done = subprocess.run(
            ["bash", str(project / "build" / script), str(project), str(root)],
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            raise BundleError(f"build/{script} failed: {(done.stderr or done.stdout).strip()}")
    version = time.strftime("%Y-%m-%d", time.gmtime(epoch))
    (root / VERSION_FILE).write_text(version + "\n", encoding="utf-8")


def make_tool(project: Path, target: Path, epoch: int) -> None:
    """Pack the migration tool into one file that python3 runs (the format of zipapp).

    Written here rather than by zipapp, which takes the times of the files: every entry
    carries the time of the commit, so the same commit gives the same bytes.
    """
    stamp = time.gmtime(max(epoch, ZIP_EPOCH))[:6]
    package = project / PACKAGE
    entries = {"__main__.py": TOOL_MAIN.encode()}
    for path in sorted(package.rglob("*.py")):
        if "__pycache__" not in path.parts:
            entries[f"{package.name}/{path.relative_to(package)}"] = path.read_bytes()
    with target.open("wb") as raw:
        raw.write(b"#!/usr/bin/python3\n")
        with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in entries.items():
                entry = zipfile.ZipInfo(name, date_time=stamp)
                entry.external_attr = 0o644 << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(entry, content)
    target.chmod(0o755)


def checksum(path: Path) -> str:
    """Return the SHA-256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def manifest(folder: Path, version: str) -> dict[str, object]:
    """Return the manifest of a bundle folder: checksum and mode of every file."""
    files = {}
    for path in sorted((folder / FILES).rglob("*")):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise BundleError(
                f"{path} is neither a file nor a folder, and the bundle holds no links"
            )
        if path.is_file():
            mode = 0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644
            name = str(path.relative_to(folder / FILES))
            files[name] = {"sha256": checksum(path), "mode": mode}
    return {"format": 1, "version": version, "tool": checksum(folder / TOOL), "files": files}


def _normalised(epoch: int) -> object:
    def normalise(entry: tarfile.TarInfo) -> tarfile.TarInfo:
        entry.uid = entry.gid = 0
        entry.uname = entry.gname = "root"
        entry.mtime = epoch
        executable = entry.isdir() or entry.mode & stat.S_IXUSR
        entry.mode = 0o755 if executable else 0o644
        return entry

    return normalise


def pack(folder: Path, archive: Path, epoch: int) -> None:
    """Write the folder as a .tar.gz whose bytes depend on the content and `epoch` alone."""
    paths = [folder, *sorted(folder.rglob("*"))]
    normalise = _normalised(epoch)
    with contextlib.ExitStack() as stack:
        raw = stack.enter_context(archive.open("wb"))
        packed = stack.enter_context(gzip.GzipFile(fileobj=raw, mode="wb", mtime=epoch))
        tar = stack.enter_context(tarfile.open(fileobj=packed, mode="w", format=tarfile.PAX_FORMAT))
        for path in paths:
            name = str(Path(NAME) / path.relative_to(folder))
            tar.add(path, arcname=name, recursive=False, filter=normalise)  # type: ignore[arg-type]


def build(project: Path, output: Path, epoch: int) -> Path:
    """Build the bundle of `project` into `output`. Return the archive."""
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / NAME
        (folder / FILES).mkdir(parents=True)
        place_files(project, folder / FILES, epoch)
        make_tool(project, folder / TOOL, epoch)
        version = (folder / FILES / VERSION_FILE).read_text(encoding="utf-8").strip()
        content = json.dumps(manifest(folder, version), indent=1, sort_keys=True) + "\n"
        (folder / MANIFEST).write_text(content, encoding="utf-8")
        output.mkdir(parents=True, exist_ok=True)
        archive = output / f"{NAME}.tar.gz"
        pack(folder, archive, epoch)
    sums = output / f"{archive.name}.sha256"
    sums.write_text(f"{checksum(archive)}  {archive.name}\n", encoding="utf-8")
    return archive


def main() -> int:
    """Build the display (unless told not to) and the bundle into out/."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--use-built-display", action="store_true", help="take display/dist as it is"
    )
    arguments = parser.parse_args()
    try:
        if not arguments.use_built_display:
            subprocess.run([str(REPO / "display/tools/build.sh")], check=True)
        archive = build(REPO, REPO / "out", build_epoch(REPO))
    except (BundleError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"DONE: {archive} and {archive.name}.sha256 ({archive.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

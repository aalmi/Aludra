"""`status` and `check`: what the device is, and what the next step would do. Nothing changes."""

from __future__ import annotations

import os
from pathlib import Path

from . import accounts, bundle, cleanup, data, layout, needs, room, survey
from .host import Host, MigrationError

KINDS = {"A": "main before the rename", "V1": "the first version"}
NEXT = {
    survey.FRESH: "nothing to do: the device runs Aludra and has nothing of the old state",
    survey.OLD: "prepare",
    survey.PREPARING: "prepare (again: it was interrupted)",
    survey.PREPARED: "commit",
    survey.SWITCHING: "commit or rollback (or restart: the device finishes the switch at start)",
    survey.NEW: "restart, check the device, then cleanup (rollback is still possible)",
    survey.CLEANING: "cleanup (again: it was interrupted)",
    survey.UNKNOWN: "nothing: this state is unknown to the migration",
}


def status(host: Host) -> int:
    """Print the state of the device. Return 0, or 1 if it is unknown."""
    found = survey.survey(host)
    print(f"state: {found.phase}" + (f" ({found.problem})" if found.problem else ""))
    if found.kind:
        print(f"old state: {found.kind} ({KINDS[found.kind]})")
    print("enabled old units: " + (", ".join(link.unit for link in found.old_links) or "none"))
    print("enabled new units: " + (", ".join(link.unit for link in found.new_links) or "none"))
    if found.intent:
        print(f"a switch to the {found.intent} state has begun and is not finished")
    try:
        print("host name: " + host.path("/etc/hostname").read_text(encoding="utf-8").strip())
    except FileNotFoundError:
        print("host name: (no /etc/hostname)")
    print(f"next: {NEXT[found.phase]}")
    return 1 if found.phase == survey.UNKNOWN else 0


def _plan_prepare(host: Host, folder: Path, found: survey.Survey) -> list[str]:
    files = bundle.load(folder)
    bundle.verify(files)
    print(f"bundle: version {files.version}, {len(files.files)} files, checksums match")
    data = room.counted(host)
    print(f"prepare would: stop {', '.join(layout.OLD_RUNNING)} for the time it works")
    print(f"  install {', '.join(layout.PROGRAM_TREES)} and {len(bundle.early_paths(files))} files")
    print(f"  keep {len(bundle.switched_paths(files))} files for the switch")
    missing = [name for name in layout.NEW_USERS if name not in accounts.users(host)]
    print(f"  add the users {', '.join(missing) or '(all there)'}")
    print(f"  copy the data ({data.files} files, {data.folders} folders: {data.owned} files of")
    print("  old users are copied, the rest linked) and import them")
    print("  start the old state again")
    if found.kind == "V1" and not os.path.ismount(host.path(layout.OLD_CARD)):
        print("note: no card at /fotos: its shrunk copies are renamed at the first card read")
    return room.problems(host, files) + needs.problems(host, files)


def _plan_commit(host: Host, found: survey.Survey) -> list[str]:
    prepared = found.record
    if prepared is None:
        return ["prepare has not been completed"]
    changed = not data.unchanged(host, prepared.fingerprint)
    print(f"commit would: stop {', '.join(layout.OLD_RUNNING)}")
    if changed:
        print("  copy the data again: the old state changed them since they were copied")
        print("  (what the new state stored before a rollback is replaced by that copy)")
    else:
        print("  keep the data copied by prepare (unchanged)")
    print("  disable " + ", ".join(link.unit for link in prepared.old_links))
    print("  enable " + ", ".join(prepared.new_units()))
    print("  not the installer: a card with the install trigger neither installs nor stops it")
    print(f"  host name {prepared.host_name} -> {prepared.new_host_name()}")
    return []


def check(host: Host, folder: Path) -> int:
    """Tell what the next step would do and whether it can. Return 0 if it can."""
    found = survey.survey(host)
    print(f"state: {found.phase}" + (f" ({KINDS[found.kind]})" if found.kind else ""))
    problems = [found.problem] if found.problem else []
    try:
        if found.phase in (survey.OLD, survey.PREPARING):
            problems += _plan_prepare(host, folder, found)
        elif found.phase in (survey.PREPARED, survey.SWITCHING):
            problems += _plan_commit(host, found)
        elif found.phase in (survey.NEW, survey.CLEANING):
            print("cleanup would:\n  " + "\n  ".join(cleanup.describe(host)))
    except MigrationError as error:
        problems.append(str(error))
    for problem in problems:
        print(f"problem: {problem}")
    print(f"next: {NEXT[found.phase]}")
    return 1 if problems else 0

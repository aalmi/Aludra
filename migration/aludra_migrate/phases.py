"""The steps of the migration: prepare, commit, rollback, and the resume at boot.

- **prepare** puts everything of the new state in place that the old state does not use:
  program, scripts, unit files (not enabled), users, the data copied and imported. It can be
  repeated and interrupted. The device keeps booting into the old state.
- **commit** switches to the new state (`switch.py`). **rollback** switches back. Both stop
  what runs, make sure everything for the target state is there, and only then write the
  intent. A failure before that leaves the state the device had and starts it again.
- **resume** runs early at boot when a switch was interrupted, finishes it and restarts.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from . import accounts, bundle, data, layout, needs, record, room, survey, switch, system
from .host import Host, MigrationError
from .record import Record

ABLE_TO_PREPARE = (survey.OLD, survey.PREPARING, survey.PREPARED)


def _host_name(host: Host) -> str:
    try:
        return host.path("/etc/hostname").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def prepare(host: Host, folder: Path) -> None:
    """Put the new state in place beside the old one, without enabling it."""
    found = survey.survey(host)
    if found.phase not in ABLE_TO_PREPARE:
        raise MigrationError(f"prepare is not possible now: the device is {_said(found)}")
    files = bundle.load(folder)
    bundle.verify(files)
    short = room.problems(host, files) + needs.problems(host, files)
    if short:
        raise MigrationError(f"prepare is not possible now: {', '.join(short)}")
    with system.stopped(host, layout.OLD_RUNNING), system.writable(host):
        _prepare_steps(host, files, found)
    print("prepared: the device still runs the old state. Next: commit")


def _prepare_steps(host: Host, files: bundle.Bundle, found: survey.Survey) -> None:
    # A prepare again (a newer bundle, after a rollback) first withdraws the record of the one
    # before: until this one is complete, the device is being prepared, and commit waits.
    host.remove(layout.RECORD)
    host.make_directory(layout.STATE)
    if not host.path(layout.STARTED).exists():
        host.write(layout.STARTED, f"bundle {files.version}\n")
    bundle.install_trees(host, files)
    bundle.compile_program(host)
    bundle.install_files(host, files)
    bundle.store_switched(host, files)
    accounts.add_new(host)
    host.make_directory(layout.NEW_CARD)
    fingerprint = data.fingerprint(host)
    if _data_stand(host, found.record):
        # After a rollback they hold what the new state stored. Commit keeps them the same way.
        print("data kept: the old state did not change them since they were copied")
    else:
        copied = data.build(host)
        print(f"data copied: {copied.linked} files linked, {copied.copied} copied for a new owner")
    old_links = tuple(found.old_links)
    prepared = Record(found.kind, old_links, _host_name(host), fingerprint, files.version)
    switch.keep_host_name(host, prepared.new_host_name())
    switch.keep_installed(host)
    # The record says "complete": what it vouches for has to be on the disk before it is.
    host.sync()
    record.save(host, prepared)
    system.reload(host)


def _said(found: survey.Survey) -> str:
    return found.phase + (f" ({found.problem})" if found.problem else "")


def _data_stand(host: Host, prepared: Record | None) -> bool:
    """Tell whether the new data directories are there and the old ones as they were copied."""
    if prepared is None:
        return False
    complete = all(host.path(new).is_dir() for _, new in layout.DATA_TREES)
    return complete and data.unchanged(host, prepared.fingerprint)


def _fresh_data(host: Host, prepared: Record) -> Record:
    """Copy the data again if the old state changed them since the last copy."""
    if _data_stand(host, prepared):
        return prepared
    print("the old data changed since prepare: copying them again")
    now = data.fingerprint(host)
    data.build(host)
    renewed = replace(prepared, fingerprint=now)
    host.sync()
    record.save(host, renewed)
    return renewed


def _switch(host: Host, found: survey.Survey, towards: str) -> None:
    """Stop what runs, switch towards `towards`, finish. Start it again if nothing was decided."""
    prepared = found.record
    if prepared is None:
        raise MigrationError("prepare has not been completed")
    leaving = layout.OLD_RUNNING if towards == "new" else layout.NEW_RUNNING
    stopped = system.stop(host, leaving)
    decided = found.intent == towards
    try:
        with system.writable(host):
            if not decided and towards == "new":
                prepared = _fresh_data(host, prepared)
            if found.phase == survey.PREPARED and towards == "new":
                # Only with the old state wholly in place: half switched, its files are mixed.
                switch.keep_current(host, prepared.new_host_name())
            if not decided:
                switch.check_ready(host, prepared, towards)
            switch.begin(host, towards)
            switch.apply(host, prepared, towards)
            switch.finish(host)
            _tell_running_system(host, prepared, towards)
    except Exception:
        # Asked of the disk, not remembered: a signal may end the step right after the intent
        # was written, and from then on the state left behind must not be started any more.
        if not decided and not _begun(host, towards):
            system.start(host, stopped)  # the device goes on as it was
        raise


def _begun(host: Host, towards: str) -> bool:
    """Tell whether the intent towards this state is written (unreadable: it is not)."""
    try:
        return switch.intent(host) == towards
    except MigrationError:
        return False


def _tell_running_system(host: Host, prepared: Record, towards: str) -> None:
    """Let systemd and the host name follow the switch now. The restart does it anyway."""
    coming = prepared.new_host_name() if towards == "new" else prepared.host_name
    try:
        system.reload(host)
        system.show_host_name(host, coming)
    except (MigrationError, OSError) as error:
        print(f"note: the running system did not take the switch yet: {error}")


def commit(host: Host) -> None:
    """Switch the device to the new state."""
    found = survey.survey(host)
    if found.phase in (survey.NEW, survey.FRESH):
        print("the new state is already in place. Restart the device if it has not been since")
        return
    if found.phase not in (survey.PREPARED, survey.SWITCHING, survey.UNKNOWN) or not found.record:
        raise MigrationError(f"commit is not possible now: the device is {_said(found)}")
    _switch(host, found, "new")
    print("switched to the new state. Restart the device now: systemctl reboot")


def _old_state_missing(host: Host, prepared: Record) -> list[str]:
    """Return what the old state needs and is no longer there."""
    needed = [link.unit_file() for link in prepared.old_links]
    needed += [old for old, _ in layout.DATA_TREES] + [layout.OLD_PROGRAM]
    return [path for path in needed if not host.path(path).exists()]


def rollback(host: Host) -> None:
    """Switch the device back to the old state, as prepare found it."""
    found = survey.survey(host)
    if found.phase == survey.PREPARED:
        print("the old state is in place, nothing to roll back")
        return
    if found.phase not in (survey.NEW, survey.SWITCHING, survey.UNKNOWN) or not found.record:
        raise MigrationError(f"rollback is not possible now: the device is {_said(found)}")
    missing = _old_state_missing(host, found.record)
    if missing:
        raise MigrationError(f"the old state is incomplete ({missing[0]} is missing)")
    _switch(host, found, "old")
    print("switched back to the old state. Restart the device now: systemctl reboot")


def resume(host: Host) -> None:
    """Finish an interrupted switch early at boot, then restart (run by the resume unit)."""
    towards = switch.intent(host)
    if towards is None:
        print("no switch to finish")
        return
    prepared = record.load(host)
    if prepared is None:
        raise MigrationError(f"{layout.INTENT} is there, {layout.RECORD} is not")
    with system.writable(host):
        switch.apply(host, prepared, towards)
        switch.finish(host)
    print(f"the switch to the {towards} state is finished, restarting")
    host.run("systemctl", "--no-block", "reboot")

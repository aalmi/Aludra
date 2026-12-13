"""The health report of the sealed system (update/health.py): marked good only when healthy.

The programs it asks (systemctl, journalctl, rauc, grub-editenv) answer from the test. The data
area is a temporary folder.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
from pathlib import Path
from unittest import mock

from tests.lib.checks import CheckCase
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir
from tests.system.test_update_grubenv import load

health = load("health")
FIRST_FRAME_LINE = "frame.stats: first frame 2048 ms after the start"


class HealthCase(CheckCase):
    """A device whose data area, service and display the test sets."""

    def setUp(self) -> None:
        self.data = temp_dir(self)
        self.update = self.data / "update"
        self.update.mkdir()
        self.line = self.data / "cmdline"
        self.line.write_text("root=/dev/mapper/root rauc.slot=B quiet\n")
        self.mounted, self.data_failed, self.answering, self.display = True, False, True, True
        self.frame = FIRST_FRAME_LINE
        self.grub = {"A_OK": "1", "A_TRY": "1", "B_OK": "1", "B_TRY": "1"}
        self.refusals = 0
        self.calls: list[str] = []
        patches: dict[str, object] = {"DATA": self.data, "UPDATE": self.update}
        patches |= {"COMMAND_LINE": self.line, "answers": lambda *_: self.answering}
        for name, value in patches.items():
            patch = mock.patch.object(health, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        replaced: tuple[tuple[object, str, object], ...] = (
            (health.os.path, "ismount", lambda _path: self.mounted),
            (health.time, "sleep", lambda _s: None),
        )
        for owner, target, value in replaced:
            patch = mock.patch.object(owner, target, value)
            patch.start()
            self.addCleanup(patch.stop)

    def command(self, words: list[str]) -> subprocess.CompletedProcess[str]:
        """Answer as the programs of the device would."""
        self.calls.append(" ".join(words))
        status, printed = 0, ""
        if words[:2] == ["systemctl", "is-failed"]:
            status = 0 if self.data_failed else 1
        elif words[:2] == ["systemctl", "is-active"]:
            status = 0 if self.display else 3
        elif words[0] == "journalctl":
            printed = f"display: started\n{self.frame}\n"
        elif words[0] == "grub-editenv":
            printed = "".join(f"{name}={value}\n" for name, value in self.grub.items())
        elif words[:3] == ["rauc", "status", "mark-good"]:
            status = 1 if self.refusals else 0
            self.refusals = max(0, self.refusals - 1)
        return subprocess.CompletedProcess(words, status, printed, "rauc: refused")

    def run_main(self) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return int(health.main(self.command))

    def trial(self, slot: str, version: str = "1.3", **more: object) -> None:
        content = {"slot": slot, "version": version, **more}
        (self.update / "trial.json").write_text(json.dumps(content))

    def result(self) -> dict[str, object]:
        return dict(json.loads((self.update / "result.json").read_text()))


class HealthyTest(HealthCase):
    """What counts as healthy."""

    def missing(self) -> list[str]:
        return list(health.missing(self.command))

    def test_all_there(self) -> None:
        self.check("healthy", self.missing() == [], self.missing())

    def test_each_criterion_of_the_plan(self) -> None:
        cases = (
            ("mounted", False, "the data area is not mounted"),
            ("data_failed", True, "moving the data failed"),
            ("answering", False, "the service does not answer"),
            ("display", False, "the display does not run"),
            ("frame", "display: waiting for the service", "the display has not drawn yet"),
        )
        for name, value, told in cases:
            before = getattr(self, name)
            setattr(self, name, value)
            self.check(f"{name}: {told}", self.missing() == [told], self.missing())
            setattr(self, name, before)

    def test_the_line_the_display_writes(self) -> None:
        source = (REPO / "display/src/frame_stats.cpp").read_text(encoding="utf-8")
        self.check(
            "frame_stats.cpp still logs the first frame as health.py looks for it",
            f'"{health.FIRST_FRAME} %lld ms after the start"' in source,
        )


class MarkTest(HealthCase):
    """Marking good, and what happens to a start that does not get there."""

    def test_a_healthy_start_is_marked_good(self) -> None:
        self.check("done", self.run_main() == 0)
        self.check("marked good", "rauc status mark-good booted" in self.calls, self.calls)
        self.check("no restart", "systemctl reboot" not in self.calls, self.calls)
        self.check(
            "proven from now on: GRUB gives it three starts",
            f"grub-editenv {health.GRUBENV} set B_PROVEN=1" in self.calls,
            self.calls,
        )

    def test_a_proven_slot_is_not_noted_again(self) -> None:
        self.grub["B_PROVEN"] = "1"
        self.run_main()
        self.check("no write", not any("set B_PROVEN" in call for call in self.calls), self.calls)

    def test_the_first_start_after_an_update_has_three_minutes(self) -> None:
        self.trial("B")
        self.answering = False
        ticks = iter(range(0, 1000, 5))
        with mock.patch.object(health.time, "monotonic", lambda: float(next(ticks))):
            status = self.run_main()
        self.check(
            "restarted, back to the other slot",
            status == 1 and self.calls[-1] == "systemctl reboot",
        )
        self.check(
            "not marked good", not any("mark-good" in call for call in self.calls), self.calls
        )
        trial = json.loads((self.update / "trial.json").read_text())
        self.check("noted as unhealthy: no second try", trial.get("unhealthy") is True, trial)

    def test_another_start_waits_as_long_as_it_takes(self) -> None:
        checks = iter([["the service does not answer"]] * 50 + [[]])
        ticks = iter(range(0, 10000, 60))
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(health, "missing", lambda: next(checks)))
            stack.enter_context(
                mock.patch.object(health.time, "monotonic", lambda: float(next(ticks)))
            )
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            healthy = health.wait_until_healthy(False)
        self.check("healthy at last, never given up", healthy)

    def test_rauc_refusing_is_asked_again_until_it_marks(self) -> None:
        self.refusals = 5
        self.check("marked in the end", self.run_main() == 0)
        self.check("asked six times", sum("mark-good" in call for call in self.calls) == 6)
        self.check("then proven", any("set B_PROVEN=1" in call for call in self.calls))

    def test_without_a_slot_nothing_is_marked(self) -> None:
        self.line.write_text("root=/dev/sda2\n")
        self.check("nothing to do", self.run_main() == 0 and self.calls == [], self.calls)


class OutcomeTest(HealthCase):
    """What becomes of an update after its try."""

    def test_the_update_runs(self) -> None:
        self.trial("B")
        (self.update / "pending.json").write_text('{"slot": "B"}')
        self.run_main()
        self.check(
            "updated", self.result()["result"] == "updated" and self.result()["version"] == "1.3"
        )
        self.check(
            "the try is over",
            not (self.update / "trial.json").exists()
            and not (self.update / "pending.json").exists(),
        )
        self.check("an own build raises no floor", not (self.update / "highest-version").exists())

    def test_a_version_of_the_project_becomes_the_floor(self) -> None:
        self.trial("B", project=True)
        self.run_main()
        self.check(
            "no update of the project may be older from now on",
            (self.update / "highest-version").read_text() == "1.3\n",
        )
        (self.update / "highest-version").write_text("2.0\n")
        self.trial("B", project=True)
        self.run_main()
        self.check("never lowered", (self.update / "highest-version").read_text() == "2.0\n")

    def test_a_first_failed_start_gets_a_second_try(self) -> None:
        self.line.write_text("rauc.slot=A\n")
        self.trial("B")
        self.run_main()
        self.check("tries again", self.result()["result"] == "try_again", self.result())
        pending = json.loads((self.update / "pending.json").read_text())
        self.check(
            "waits again for the night, one try counted",
            pending == {"slot": "B", "version": "1.3", "tries": 1},
            pending,
        )
        self.check("its slot is not marked bad", not any("mark-bad" in c for c in self.calls))
        self.check("nothing failed yet", not (self.update / "failed-versions").exists())
        self.check("the try is over", not (self.update / "trial.json").exists())

    def test_the_second_try_keeps_who_signed_it(self) -> None:
        self.line.write_text("rauc.slot=A\n")
        self.trial("B", project=True)
        self.run_main()
        pending = json.loads((self.update / "pending.json").read_text())
        self.check("still of the project", pending.get("project") is True, pending)

    def test_an_unhealthy_start_gets_no_second_try(self) -> None:
        self.line.write_text("rauc.slot=A\n")
        self.trial("B", unhealthy=True)
        self.run_main()
        self.check("fell back at once", self.result()["result"] == "fell_back", self.result())
        self.check("nothing waits", not (self.update / "pending.json").exists())

    def test_the_update_did_not_get_there(self) -> None:
        self.line.write_text("rauc.slot=A\n")
        self.trial("B", tries=1)
        self.run_main()
        self.check("fell back", self.result()["result"] == "fell_back", self.result())
        self.check("its slot marked bad", "rauc status mark-bad other" in self.calls, self.calls)
        self.check(
            "its version noted as failed",
            (self.update / "failed-versions").read_text() == "1.3\n",
        )
        self.check("the try is over", not (self.update / "trial.json").exists())

    def test_the_switch_never_happened(self) -> None:
        self.line.write_text("rauc.slot=A\n")
        self.trial("B")
        self.grub["B_OK"] = "0"
        self.run_main()
        self.check(
            "nothing failed, the update still waits",
            not (self.update / "result.json").exists()
            and not (self.update / "failed-versions").exists()
            and "rauc status mark-bad other" not in self.calls,
        )
        self.check("the note of the try goes", not (self.update / "trial.json").exists())

    def test_switched_but_not_tried_yet_is_left_alone(self) -> None:
        self.line.write_text("rauc.slot=A\n")
        self.trial("B")
        self.grub["B_TRY"] = "0"
        self.run_main()
        self.check("trial kept", Path(self.update / "trial.json").exists())

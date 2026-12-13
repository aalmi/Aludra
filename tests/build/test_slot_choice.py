"""Which slot GRUB starts (build/grub.sh --sealed): one try each, then back to the one before.

The embedded configuration runs in tests/build/grub_script.py, through whole lives of a device.
RAUC's side is modelled as its GRUB backend writes grubenv (install, mark-active, mark-good), the
health report as marking good or not.
"""

from __future__ import annotations

from tests.build.grub_script import Machine, start, uuid_of
from tests.build.script_case import ScriptCase
from tests.build.test_grub import GRUB, MKSTANDALONE

ENV = "(hd0,gpt1)/EFI/BOOT/grubenv"
OLD = ENV + ".old"
HASH_A, HASH_B = "a" * 64, "b" * 64
SLOT_A, SLOT_B = "(hd0,gpt2)", "(hd0,gpt3)"


def installed() -> dict[str, str]:
    """Return grubenv as the installer writes it: slot A good, slot B empty."""
    return {
        "ORDER": "A B",
        "A_OK": "1",
        "A_TRY": "0",
        "B_OK": "0",
        "B_TRY": "0",
        "A_ROOTHASH": HASH_A,
    }


def written(env: dict[str, str], slot: str, roothash: str) -> None:
    """RAUC wrote a bundle into the slot (bad while writing) and the handler its root hash."""
    env.update({f"{slot}_OK": "0", f"{slot}_TRY": "0", f"{slot}_ROOTHASH": roothash})
    env[f"{slot}_PROVEN"] = "0"


def activated(env: dict[str, str], slot: str) -> None:
    """Mark active as RAUC does it: the slot first in ORDER, good, no try yet."""
    env["ORDER"] = " ".join([slot, *(other for other in env["ORDER"].split() if other != slot)])
    env.update({f"{slot}_OK": "1", f"{slot}_TRY": "0"})


def good(env: dict[str, str], slot: str) -> None:
    """Mark good as RAUC does it, after a healthy start, and note it proven (update/health.py)."""
    env.update({f"{slot}_OK": "1", f"{slot}_TRY": "0", f"{slot}_PROVEN": "1"})


class SlotChoiceTest(ScriptCase):
    """The configuration GRUB carries, started on environment blocks the test prepares."""

    def setUp(self) -> None:
        super().setUp()
        self.stand_in("grub-mkstandalone", MKSTANDALONE)
        efi, boot = self.work / "efi", self.work / "boot"
        status = self.run_bash(GRUB, "--sealed", str(efi), str(boot), "3221225472")
        self.check("grub.sh succeeds", status == 0, self.output)
        self.script = (efi / "bootia32.efi").read_text()

    def boot(self, env: dict[str, str] | None, old: dict[str, str] | None = None) -> Machine:
        """Start once. The blocks are changed in place, as save_env does."""
        return start(self.script, {ENV: env, OLD: old})

    def started(self, env: dict[str, str]) -> str:
        """Start once and return the slot that runs: A or B."""
        machine = self.boot(env)
        slot = machine.variables["chosen"]
        self.check(
            f"slot {slot}: its partition, its root hash, every UUID for the kernel",
            machine.sourced == {"A": SLOT_A, "B": SLOT_B}[slot]
            and machine.variables["roothash"] == env.get(f"{slot}_ROOTHASH")
            and machine.variables["slot"] == uuid_of(machine.sourced)
            and machine.variables["efi"] == uuid_of("(hd0,gpt1)")
            and machine.variables["slot_b"] == uuid_of(SLOT_B)
            and machine.variables["data"] == uuid_of("(hd0,gpt4)"),
            machine.variables,
        )
        return slot

    def test_a_fresh_device_starts_a_and_notes_its_try(self) -> None:
        env = installed()
        self.check("A", self.started(env) == "A")
        self.check("the try is noted before the start", env["A_TRY"] == "1", env)
        good(env, "A")
        self.check("marked good, A starts again", self.started(env) == "A" and env["A_TRY"] == "1")

    def test_a_start_never_marked_good_still_starts_a(self) -> None:
        env = installed()
        self.started(env)
        self.check("A without a mark, B empty: A again", self.started(env) == "A", env)
        self.check("... without a new try noted", self.boot(env).saved == [], env)

    def test_a_written_update_waits_until_it_is_switched_to(self) -> None:
        env = installed()
        written(env, "B", HASH_B)
        self.check("written, not switched: A", self.started(env) == "A", env)
        activated(env, "B")
        self.check("switched: B gets its try", self.started(env) == "B" and env["B_TRY"] == "1")
        good(env, "B")
        self.check("healthy: B from now on", self.started(env) == "B", env)
        good(env, "B")
        written(env, "A", HASH_A)
        activated(env, "A")
        self.check("the next update goes to A", self.started(env) == "A", env)

    def test_an_update_that_does_not_get_there_falls_back(self) -> None:
        env = installed()
        good(env, "A")
        written(env, "B", HASH_B)
        activated(env, "B")
        self.check("B gets its one try", self.started(env) == "B", env)
        self.check("not marked good (hang, broken): back to A", self.started(env) == "A", env)
        for _ in range(3):
            good(env, "A")
            self.check("and A stays, B is passed over", self.started(env) == "A", env)

    def test_when_every_slot_had_its_try_the_one_before_starts(self) -> None:
        env = installed()
        written(env, "B", HASH_B)
        activated(env, "B")
        self.started(env)
        self.started(env)
        self.check(
            "B failed, A cut off before its mark: A, the one before", self.started(env) == "A"
        )
        env.update(ORDER="A B", A_TRY="1", B_TRY="1", B_OK="1")
        self.check("the other way round: B", self.started(env) == "B", env)

    def test_a_slot_without_root_hash_is_passed_over(self) -> None:
        env = installed()
        env.update(ORDER="B A", B_OK="1")
        self.check("B good but without a root hash: A", self.started(env) == "A", env)

    def test_grubenv_of_step_2_starts_a(self) -> None:
        self.check("only the root hash of A", self.started({"A_ROOTHASH": HASH_A}) == "A")

    def test_a_broken_grubenv_takes_the_copy_from_before(self) -> None:
        old = installed()
        written(old, "B", HASH_B)
        activated(old, "B")
        machine = self.boot({}, old)
        self.check(
            "grubenv without root hashes: grubenv.old, and the try is noted there",
            machine.variables["chosen"] == "B" and machine.saved == [OLD] and old["B_TRY"] == "1",
            (machine.variables, machine.saved),
        )
        machine = self.boot(None, None)
        self.check("nothing at all to read: A, nothing written", machine.sourced == SLOT_A)

    def test_a_proven_slot_that_hangs_once_starts_again(self) -> None:
        env = installed()
        self.started(env)
        good(env, "A")
        written(env, "B", HASH_B)
        activated(env, "B")
        self.started(env)
        good(env, "B")
        self.check("B proven, starts", self.started(env) == "B" and env["B_TRY"] == "1", env)
        self.check("one hang: B again, its second start", self.started(env) == "B", env)
        self.check("... noted as such", env["B_TRY"] == "2", env)
        good(env, "B")
        self.check(
            "healthy again: nothing changed", self.started(env) == "B" and env["B_TRY"] == "1"
        )

    def test_a_proven_slot_gets_three_starts_then_the_one_before(self) -> None:
        env = installed()
        self.started(env)
        good(env, "A")
        written(env, "B", HASH_B)
        activated(env, "B")
        self.started(env)
        good(env, "B")
        starts = [self.started(env) for _ in range(4)]
        self.check(
            "three starts of B without health, then A", starts == ["B", "B", "B", "A"], starts
        )
        self.check("B stays passed over", self.started(env) == "A" and env["B_TRY"] == "3", env)

    def test_a_new_slot_still_has_one_try(self) -> None:
        env = installed()
        self.started(env)
        good(env, "A")
        written(env, "B", HASH_B)
        activated(env, "B")
        starts = [self.started(env) for _ in range(2)]
        self.check("not proven: B once, then A", starts == ["B", "A"], starts)
        activated(env, "B")
        self.check("switched again (its second try): B", self.started(env) == "B", env)

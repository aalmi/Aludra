"""build/rename-project.py where a rename could go wrong.

Links, paths in the way, a checkout with changes, a wrong root, lines that grow too long, and
what the report has to name.
"""

from __future__ import annotations

import os

from tests.build.rename_sample import commit, git, make_tree, run, snapshot
from tests.lib.checks import CheckCase
from tests.lib.temp import temp_dir


class RenameSafetyTest(CheckCase):
    """Nothing is written outside the tree, nor over anything in the way."""

    def setUp(self) -> None:
        self.folder = temp_dir(self)
        self.root = make_tree(self.folder)

    def add(self, path: str, text: str) -> None:
        """Add a file to the sample tree and commit it."""
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")
        commit(self.root)

    def text(self, path: str) -> str:
        return (self.root / path).read_text(encoding="utf-8")

    def test_a_link_is_moved_but_never_written_through(self) -> None:
        outside = self.folder / "outside"
        outside.mkdir()
        (outside / "o.txt").write_text("Aludra outside\n", encoding="utf-8")
        (self.root / "a.txt").symlink_to("../outside/o.txt")
        (self.root / "aludra-link.txt").symlink_to("../outside/o.txt")
        commit(self.root)
        result = run(self.root, "--apply")
        self.check("the rename succeeds", result.returncode == 0, result.stdout + result.stderr)
        foreign = (outside / "o.txt").read_text(encoding="utf-8")
        self.check("the file outside stays as it was", foreign == "Aludra outside\n", foreign)
        self.check("the link stays a link", (self.root / "a.txt").is_symlink())
        moved = self.root / "testname-link.txt"
        self.check("a link with the name is moved", moved.is_symlink(), result.stdout)

    def test_a_path_in_the_way_stops_before_anything_is_written(self) -> None:
        self.add("migration/testname_migrate", "a file where a folder has to go\n")
        self.add("rootfs/usr/local/bin/testname-backup", "there already\n")
        before = snapshot(self.root)
        dry = run(self.root, "--dry-run")
        self.check("the dry run fails", dry.returncode == 1, dry.stdout)
        for conflict in ("migration/testname_migrate is in the way", "exists already"):
            self.check(f"it names: {conflict}", conflict in dry.stdout, dry.stdout)
        applied = run(self.root, "--apply")
        self.check("the rename fails", applied.returncode == 1, applied.stdout)
        self.check("nothing is written", snapshot(self.root) == before)

    def test_changes_not_committed_stop_the_rename(self) -> None:
        (self.root / "README.md").write_text("# Aludra, changed\n", encoding="utf-8")
        before = snapshot(self.root)
        refused = run(self.root, "--apply")
        self.check("it refuses", refused.returncode == 1, refused.stdout + refused.stderr)
        self.check("it says why", "commit or stash" in refused.stderr, refused.stderr)
        self.check("nothing is written", snapshot(self.root) == before)
        forced = run(self.root, "--apply", "--force")
        self.check("--force renames all the same", forced.returncode == 0, forced.stderr)
        self.check("with the change", self.text("README.md") == "# Testname, changed\n")

    def test_a_wrong_root_is_refused_without_a_traceback(self) -> None:
        plain = self.folder / "plain"
        plain.mkdir()
        for root, why in ((self.root / "rootfs", "not the top"), (plain, "git rev-parse")):
            result = run(root, "--dry-run")
            self.check(f"{root.name}: refused", result.returncode == 2, result.stderr)
            self.check(f"{root.name}: {why}", why in result.stderr, result.stderr)
            self.check(f"{root.name}: no traceback", "Traceback" not in result.stderr)

    def test_a_line_grown_too_long_is_named(self) -> None:
        # A stand-in for ruff, so that the test needs none: format does nothing, check names a line.
        tools = temp_dir(self) / "tools"
        tools.mkdir()
        stand_in = tools / "ruff"
        stand_in.write_text(
            "#!/bin/sh\n"
            '[ "$1" = check ] && echo "service/long.py:1:95: E501 Line too long"\n'
            "exit 0\n",
            encoding="utf-8",
        )
        stand_in.chmod(0o755)
        self.add("service/long.py", f"# {'x' * 92}aludra\n")
        result = run(self.root, "--apply", path=f"{tools}{os.pathsep}{os.environ['PATH']}")
        self.check("the run says what is left", result.returncode == 1, result.stdout)
        self.check(
            "it names the line", "too long now: service/long.py:1" in result.stdout, result.stdout
        )

    def test_a_missing_ruff_is_a_note_and_no_failure(self) -> None:
        result = run(self.root, "--apply", path="/bin:/usr/bin")
        self.check("the rename succeeds", result.returncode == 0, result.stdout + result.stderr)
        self.check("it says that ruff is missing", "ruff is not installed" in result.stdout)

    def test_the_report_names_what_installed_tablets_know(self) -> None:
        result = run(self.root, "--dry-run")
        for expected in ("data area and settings", "UEFI boot entries", "OLD_ENTRY"):
            self.check(f"it names {expected}", expected in result.stdout, result.stdout)
        history = self.text("notes/history.md")
        self.check("a file with the marker stays", "Why the name is Aludra." in history)

    def test_renamed_labels_name_history_and_tests_of_the_old_label(self) -> None:
        self.add("tests/system/test_photo_mount.py", 'LABELS = ("ALUDRA", "FOTOS")\n')
        result = run(self.root, "--apply", "--rename-labels")
        card = self.text("rootfs/usr/local/bin/testname-mount-card")
        self.check("the sentence keeps the old names", "named TESTNAME, ALUDRA or FOTOS" in card)
        for expected in (
            "docs/updates.md:1: history of a rename",
            "test of the old labels",
            "does not find a stick with the new label",
        ):
            self.check(f"it names: {expected}", expected in result.stdout, result.stdout)

    def test_a_name_that_stands_in_the_tree_already_is_noted(self) -> None:
        self.add("notes/stars.md", "Vesper is another star.\n")
        result = run(self.root, "--dry-run", name="Vesper")
        self.check("it notes it", "Vesper stands 1 times" in result.stdout, result.stdout)
        self.check("git sees no change", git(self.root, "status", "--porcelain") == "")

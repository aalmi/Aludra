"""build/rename-project.py on a small sample tree, never on the checkout itself.

Nothing of the old name is left but what the rules keep, a second run changes nothing, and the
labels stay recognized when they change.
"""

from __future__ import annotations

import subprocess
import sys

from build.rename_rules import PRIVATE
from tests.build.rename_sample import (
    LOGO,
    TOOL,
    commit,
    git,
    make_tree,
    run,
    snapshot,
    unexplained,
)
from tests.lib.checks import CheckCase
from tests.lib.temp import temp_dir


class RenameProjectTest(CheckCase):
    """The tool on a copy of a small tree, never on the checkout itself."""

    def setUp(self) -> None:
        self.root = make_tree(temp_dir(self))

    def text(self, path: str) -> str:
        return (self.root / path).read_text(encoding="utf-8")

    def test_dry_run_writes_nothing_and_names_the_doubtful_places(self) -> None:
        before = snapshot(self.root)
        result = run(self.root, "--dry-run")
        self.check("the dry run succeeds", result.returncode == 0, result.stderr)
        self.check("nothing is written", snapshot(self.root) == before)
        for expected in (
            "remote/texts/fr.json:1: elision",
            "remote/texts/it.json:1: Italian ad/ed",
            "README.md:5: an ending glued",
            "README.md:3: the name explained by the star",
            "Binary file that holds the old name: branding/logo.png",
            ".json",
        ):
            self.check(f"the report names {expected}", expected in result.stdout, result.stdout)

    def test_apply_leaves_only_what_the_rules_keep(self) -> None:
        result = run(self.root, "--apply")
        self.check("the rename succeeds", result.returncode == 0, result.stdout + result.stderr)
        left = unexplained(self.root, labels_kept=True)
        self.check("no old name is left outside the rules", not left, left)
        files = git(self.root, "ls-files").split()
        for path in (
            "rootfs/usr/local/bin/testname-backup",
            "migration/testname_migrate/layout.py",
        ):
            self.check(f"git knows {path}", path in files, files)
        self.check("the old folder is gone", not (self.root / "migration/aludra_migrate").exists())
        layout = self.text("migration/testname_migrate/layout.py")
        self.check("old names of migrations stay", '"fotorahmen", "testname"' in layout, layout)
        self.check("Fotablet and FOTOS stay", '("Fotablet", "FOTOS", "FRINTERN")' in layout)
        card = self.text("rootfs/usr/local/bin/testname-mount-card")
        self.check("the labels stay by default", 'CARD_LABELS="ALUDRA FOTOS"' in card, card)
        self.check("variables are renamed", "TESTNAME_TEST=$TESTNAME_TEST" in card, card)
        sealed = self.text("build/sealed.sh")
        for kept in ("-L aludra", "aludra-baytrail", "aludra.cfg", "ALUDRA_STICK", "name=ALUDRA"):
            self.check(f"{kept} stays", kept in sealed, sealed)
        self.check("file names are renamed", "out/testname-install.img testname.local" in sealed)

    def test_apply_keeps_grammar_history_and_private_files(self) -> None:
        result = run(self.root, "--apply")
        self.check("the rename succeeds", result.returncode == 0, result.stdout + result.stderr)
        ignored = self.text(".gitignore")
        both = "card-template/aludra-wifi.txt\ncard-template/testname-wifi.txt\n"
        self.check("the old Wi-Fi file stays ignored", ignored == "out/\n" + both, ignored)
        readme = self.text("card-template/README.md")
        self.check("a file name after 'named' is no label", "`testname-wifi.txt`" in readme, readme)
        french = self.text("remote/texts/fr.json")
        self.check("grammar around the name stays", "Chargement d\u2019Testname…" in french, french)
        self.check("the URL is renamed", "github.com/aalmi/Testname.git" in self.text("README.md"))
        lock = self.text("package-lock.json")
        self.check(
            "lock: name renamed, checksum kept", '"testname"' in lock and "aludraXYZ" in lock
        )
        self.check(
            "the tool is not touched", self.text("build/rename_rules.py") == 'OLD = "Aludra"\n'
        )
        self.check(
            "the private notes are not touched",
            self.text(f"{PRIVATE}/notes.md") == "Aludra privat\n",
        )
        self.check(".workdir/ is not touched", "aludra" in self.text(".workdir/settings.json"))
        self.check(
            "the logo is not touched", (self.root / "branding/logo.png").read_bytes() == LOGO
        )

    def test_private_notes_are_renamed_on_request(self) -> None:
        result = run(self.root, "--apply", "--with-internal")
        self.check("the rename succeeds", result.returncode == 0, result.stdout + result.stderr)
        note = self.text(f"{PRIVATE}/notes.md")
        self.check("the private note is renamed", note == "Testname privat\n", note)

    def test_a_second_run_changes_nothing(self) -> None:
        for words in ((), ("--rename-labels",)):
            with self.subTest(words=words):
                self.root = make_tree(temp_dir(self))
                first = run(self.root, "--apply", *words)
                commit(self.root)
                after = snapshot(self.root)
                second = run(self.root, "--apply", *words)
                self.check(
                    f"{words}: both runs succeed",
                    first.returncode == second.returncode == 0,
                    first.stdout + second.stdout,
                )
                self.check(
                    f"{words}: the second run writes nothing",
                    "Written: 0 files, moved: 0." in second.stdout,
                    second.stdout,
                )
                self.check(f"{words}: the tree is the same", snapshot(self.root) == after)

    def test_renamed_labels_keep_the_old_ones_recognized(self) -> None:
        result = run(self.root, "--apply", "--rename-labels")
        self.check("the rename succeeds", result.returncode == 0, result.stdout + result.stderr)
        self.check("it warns", "WARNING: the labels are renamed" in result.stdout, result.stdout)
        card = self.text("rootfs/usr/local/bin/testname-mount-card")
        self.check("new label first, old ones after", 'CARD_LABELS="TESTNAME ALUDRA FOTOS"' in card)
        self.check("the comment names the new label", "is named testname." in card, card)
        backup = self.text("rootfs/usr/local/bin/testname-backup")
        self.check("the case knows all three", "in TESTNAME|ALUDRA|FOTOS)" in backup, backup)
        sealed = self.text("build/sealed.sh")
        self.check(
            "producers get the new label", "-L testname" in sealed and "name=TESTNAME" in sealed
        )
        self.check("the RAUC kind stays even so", "aludra-baytrail" in sealed, sealed)
        left = unexplained(self.root, labels_kept=False)
        self.check("no old name is left outside the rules", not left, left)

    def test_unusual_spelling_is_reported_not_guessed(self) -> None:
        (self.root / "docs.md").write_text("ALudra\n", encoding="utf-8")
        commit(self.root)
        result = run(self.root, "--apply")
        self.check("the run fails while it is left", result.returncode == 1, result.stdout)
        self.check("it is named", "unusual spelling 'ALudra'" in result.stdout, result.stdout)
        self.check("it stays", self.text("docs.md") == "ALudra\n")

    def test_names_that_would_break_the_rules_are_refused(self) -> None:
        before = snapshot(self.root)
        for name in ("Aludra2", "Fotos", "x", "Neu-Name", "Twelveletter", "Root", "Data"):
            command = [sys.executable, "-B", str(TOOL), "--root", str(self.root), "--name", name]
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            self.check(f"{name} is refused", result.returncode == 2, result.stdout + result.stderr)
        self.check("nothing is written", snapshot(self.root) == before)

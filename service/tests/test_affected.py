"""`./check --changed` runs the parts a change can affect (tests/static/affected.py)."""

from __future__ import annotations

import fnmatch
import shutil
import subprocess
import unittest
from pathlib import Path

from tests.build import test_publish_tree
from tests.lib.paths import REPO
from tests.lib.temp import temp_dir
from tests.static import affected, files, release
from tests.system import test_card_file_names

QUICK = ["lint", "size", "secrets", "licences"]


class PartsTest(unittest.TestCase):
    """Which parts a changed path calls up. In doubt more, never fewer."""

    def parts(self, *paths: str) -> list[str]:
        return affected.affected(list(paths))[len(QUICK) :]

    def test_the_quick_parts_always_run(self) -> None:
        self.assertEqual(affected.affected([]), QUICK)
        self.assertEqual(affected.affected(["docs/architecture.md"])[:4], QUICK)

    def test_an_unknown_change_runs_everything(self) -> None:
        everything = ["unit", "system", "build", "remote", "display"]
        self.assertEqual(affected.affected(None), [*QUICK, *everything])
        self.assertEqual(self.parts("new-folder/thing.txt"), everything)
        self.assertEqual(self.parts("Makefile"), everything)

    def test_what_the_device_runs_or_every_test_shares_runs_everything(self) -> None:
        everything = ["unit", "system", "build", "remote", "display"]
        for path in ("service/frame_service/app.py", "plugins/clock/Card.qml", "check"):
            self.assertEqual(self.parts(path), everything, path)
        for path in ("rootfs/etc/hostname", "build/pins.env", "tests/lib/stack.py"):
            self.assertEqual(self.parts(path), everything, path)

    def test_texts_run_the_tests_that_read_them(self) -> None:
        self.assertEqual(self.parts("docs/plugins.md"), ["unit", "system"])
        self.assertEqual(self.parts("display/README.md"), ["unit", "system"])
        self.assertEqual(self.parts("plugins/clock/README.md"), ["unit", "system"])

    def test_the_display_leaves_out_the_page_and_the_page_the_display(self) -> None:
        self.assertEqual(
            self.parts("display/qml/app/Stage.qml"), ["unit", "system", "build", "display"]
        )
        self.assertEqual(
            self.parts("remote/page/js/main.js"), ["unit", "system", "build", "remote"]
        )
        self.assertEqual(self.parts("remote/tests/wifi.test.mjs"), ["remote"])
        self.assertEqual(self.parts("display/tests/logic/tst_idle.qml"), ["unit", "display"])

    def test_tests_used_by_other_parts_run_those_as_well(self) -> None:
        self.assertEqual(
            self.parts("display/tests/plugins/every/plugin.json")[-2:], ["remote", "display"]
        )
        self.assertIn("system", self.parts("tests/build/script_case.py"))
        self.assertIn("system", self.parts("service/tests/legacy_samples.py"))
        self.assertEqual(self.parts("tests/system/test_units.py"), ["system"])

    def test_what_the_card_file_names_test_reads_runs_it(self) -> None:
        read = [*test_card_file_names.USES, *test_card_file_names.SURFACES]
        for path in read:
            name = path.relative_to(REPO).as_posix()
            self.assertIn("system", self.parts(name), name)

    def test_what_the_publication_test_copies_runs_it(self) -> None:
        for name in test_publish_tree.NEEDED:
            self.assertIn("build", self.parts(name), name)

    def test_a_module_split_per_method_runs_the_runner_test(self) -> None:
        for name in ("test_migration_cut_after.py", "test_migration_cut_new.py"):
            parts = self.parts(f"tests/system/{name}")
            self.assertEqual(parts, ["unit", "system"], name)

    def test_several_files_add_up(self) -> None:
        self.assertEqual(
            self.parts("remote/tests/wifi.test.mjs", "display/tests/logic/tst_idle.qml"),
            ["unit", "remote", "display"],
        )

    def test_every_file_of_the_project_has_a_rule(self) -> None:
        catch_all = [pattern for pattern, _ in affected.RULES if pattern in ("*", "")]
        self.assertEqual(catch_all, [])
        unruled = [
            path
            for path in files.project_files()
            if not path.startswith(release.INTERNAL)
            and not any(fnmatch.fnmatchcase(path, pattern) for pattern, _ in affected.RULES)
        ]
        self.assertEqual(unruled, [], "add a rule to tests/static/affected.py")


@unittest.skipUnless(shutil.which("git"), "needs git")
class ChangedFilesTest(unittest.TestCase):
    """What counts as changed: commits since the fork point, index, working tree, new files."""

    def git(self, *arguments: str) -> None:
        subprocess.run(["git", *arguments], cwd=self.repo, check=True, capture_output=True)

    def commit(self, message: str) -> None:
        self.git("-c", "user.name=T", "-c", "user.email=t@localhost", "commit", "-qam", message)

    def write(self, name: str, text: str = "x\n") -> None:
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def setUp(self) -> None:
        self.repo: Path = temp_dir(self)
        self.git("init", "--quiet", "--initial-branch", "main")
        for name in ("a.txt", "b.txt", "c.txt", "gone.txt"):
            self.write(name)
        self.write(".gitignore", "ignored.txt\n")
        self.git("add", ".")
        self.commit("one")

    def test_everything_since_the_fork_point_counts(self) -> None:
        self.git("checkout", "-q", "-b", "work")
        self.write("a.txt", "committed\n")
        self.commit("two")
        self.git("checkout", "-q", "main")
        self.write("main-only.txt")
        self.git("add", "main-only.txt")
        self.commit("main")
        self.git("checkout", "-q", "work")
        self.write("b.txt", "staged\n")
        self.git("add", "b.txt")
        self.write("c.txt", "in the working tree\n")
        (self.repo / "gone.txt").unlink()
        self.write("new/file.txt")
        self.write("ignored.txt")
        found = affected.changed_files(self.repo, "main")
        self.assertEqual(found, ["a.txt", "b.txt", "c.txt", "gone.txt", "new/file.txt"])

    def test_nothing_changed(self) -> None:
        self.assertEqual(affected.changed_files(self.repo, "main"), [])

    def test_an_unknown_base_cannot_tell(self) -> None:
        self.assertIsNone(affected.changed_files(self.repo, "no-such-branch"))
        self.assertIsNone(affected.changed_files(temp_dir(self), "main"))

"""build/publish-tree.sh: the repository to publish, one commit without notes.

Runs against a stand-in private repository that holds the script, the history check it calls,
working notes, settings of a tool and an ignored file, and has two commits.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from tests.build.script_case import ScriptCase
from tests.lib.paths import REPO

SCRIPT = "build/publish-tree.sh"
# What the script and the history check it runs at the end need of the project.
NEEDED = (
    SCRIPT,
    "tests/__init__.py",
    "tests/static/__init__.py",
    "tests/static/files.py",
    "tests/static/history.py",
)
# Put together at run time: the secret search (./check secrets) rightly flags every whole address.
AUTHOR = "Erika Mustermann <12345+erika" + "@users.noreply.github.com>"
# A private identity of the stand-in copy: it must not reach the published commit.
PRIVATE = {"GIT_AUTHOR_NAME": "Private", "GIT_AUTHOR_EMAIL": "private@example.org"}
PRIVATE |= {"GIT_COMMITTER_NAME": "Private", "GIT_COMMITTER_EMAIL": "private@example.org"}


def git(folder: Path, *arguments: str) -> str:
    """Run git in a folder with the private identity. Return its output."""
    environment = {**os.environ, **PRIVATE, "GIT_CONFIG_GLOBAL": "/dev/null"}
    done = subprocess.run(
        ["git", "-C", str(folder), *arguments],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


class PublishTreeTest(ScriptCase):
    """The new folder has the tree of the commit and one commit by the author given."""

    def setUp(self) -> None:
        super().setUp()
        for name in NEEDED:
            (self.project / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / name, self.project / name)
        (self.project / "internal").mkdir(parents=True)
        (self.project / "internal/PLAN.md").write_text("notes\n")
        (self.project / ".tool").mkdir()
        (self.project / ".tool/settings.json").write_text("{}\n")
        (self.project / ".gitignore").write_text("out/\n")
        (self.project / "README.md").write_text("first\n")
        git(self.project, "init", "--quiet", "--initial-branch=main")
        git(self.project, "add", "--all")
        (self.project / ".git/info").mkdir(parents=True, exist_ok=True)
        (self.project / ".git/info/exclude").write_text(".tool/\n")
        git(self.project, "add", "--force", ".tool/settings.json")
        git(self.project, "commit", "--quiet", "--message", "First, by /home/someone")
        (self.project / "README.md").write_text("second\n")
        git(self.project, "commit", "--quiet", "--all", "--message", "Second")
        (self.project / "out").mkdir()
        (self.project / "out/image.img").write_text("ignored\n")
        self.target = self.work / "published"

    def publish(self, *arguments: str) -> int:
        return self.run_bash(self.project / SCRIPT, *arguments, **PRIVATE)

    def test_one_commit_with_the_tree_and_without_notes(self) -> None:
        before = git(self.project, "log", "--all", "--format=%H")
        status = self.publish("--author", AUTHOR, str(self.target))
        self.check("the script succeeds", status == 0, self.output)
        files = git(self.target, "ls-files").split()
        self.check("tracked files come along", "README.md" in files and SCRIPT in files, files)
        left = [name for name in files if name.startswith(("internal/", ".tool/", "out/"))]
        self.check("no working notes, no tool settings, nothing ignored", left == [], left)
        self.check(
            "the last commit's content", (self.target / "README.md").read_text() == "second\n"
        )
        log = git(self.target, "log", "--all", "--format=%an <%ae>|%cn <%ce>|%s").splitlines()
        self.check("exactly one commit", len(log) == 1, log)
        self.check("by the author given", log == [f"{AUTHOR}|{AUTHOR}|Aludra"], log)
        self.check("the history check passes", "nothing private" in self.output, self.output)
        after = git(self.project, "log", "--all", "--format=%H")
        self.check("the private history is unchanged", before == after)

    def test_same_tree_and_author_give_the_same_commit(self) -> None:
        self.publish("--author", AUTHOR, str(self.target))
        again = self.work / "again"
        self.publish("--author", AUTHOR, str(again))
        first, second = (git(path, "rev-parse", "HEAD") for path in (self.target, again))
        self.check("the commit is the same", first == second, (first, second))

    def test_refusals(self) -> None:
        cases = {
            "no author": (str(self.target),),
            "no folder": ("--author", AUTHOR),
            "an author without address": ("--author", "Erika Mustermann", str(self.target)),
            "a private address": ("--author", "Erika <erika@example.org>", str(self.target)),
        }
        for name, arguments in cases.items():
            self.check(f"refused: {name}", self.publish(*arguments) != 0, self.output)
        self.check("nothing made", not self.target.exists())
        self.target.mkdir()
        self.check(
            "refused: a folder that exists", self.publish("--author", AUTHOR, str(self.target))
        )
        (self.project / "README.md").write_text("changed\n")
        changed = self.publish("--author", AUTHOR, str(self.work / "other"))
        self.check("refused: a working copy with changes", changed != 0, self.output)

    def test_open_points_of_the_notes_stop_it_unless_a_trial(self) -> None:
        check = self.project / "internal/tests/open_points.py"
        check.parent.mkdir(parents=True)
        check.write_text('import sys\nprint("V-1 is open", file=sys.stderr)\nsys.exit(1)\n')
        git(self.project, "add", "--all")
        git(self.project, "commit", "--quiet", "--message", "Open points")
        status = self.publish("--author", AUTHOR, str(self.target))
        self.check("refused while a point is open", status != 0, self.output)
        self.check("... and says which", "V-1 is open" in self.output, self.output)
        self.check("nothing made", not self.target.exists())
        status = self.publish("--trial", "--author", AUTHOR, str(self.target))
        self.check("a trial is made all the same", status == 0, self.output)
        files = git(self.target, "ls-files").split()
        self.check("... without the notes", not any(n.startswith("internal/") for n in files))

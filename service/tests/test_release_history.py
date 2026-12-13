"""The history check of `./check --release` (tests/static/history.py).

That build/publish-tree.sh makes a repository the check accepts: tests/build/test_publish_tree.py.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.static import history

NAME = "Erika Mustermann"
# Put together at run time: the secret search (./check secrets) rightly flags every whole address.
NEUTRAL = "12345+erika" + "@users.noreply.github.com"


def git(repo: Path, *arguments: str) -> None:
    """Run git in `repo` as the neutral author, without the settings of the person running it."""
    identity = {"GIT_AUTHOR_NAME": NAME, "GIT_AUTHOR_EMAIL": NEUTRAL}
    identity |= {"GIT_COMMITTER_NAME": NAME, "GIT_COMMITTER_EMAIL": NEUTRAL}
    environment = {**os.environ, **identity, "GIT_CONFIG_GLOBAL": "/dev/null"}
    subprocess.run(["git", "-C", str(repo), *arguments], env=environment, check=True)


def fields(address: str = NEUTRAL, message: str = "Aludra") -> list[str]:
    """Return the fields of one commit as the check reads them from `git log`."""
    return ["0123456789abcdef", NAME, address, NAME, address, message]


class CommitTest(unittest.TestCase):
    """One commit names nobody private."""

    def test_a_neutral_commit_passes(self) -> None:
        for address in (NEUTRAL, "aludra@localhost", "frame@example.invalid"):
            self.assertEqual(history.commit_problems(fields(address)), [], address)

    def test_what_is_private_is_reported(self) -> None:
        cases = {
            "a private address": fields("erika@example.org"),
            "an address in the message": fields(message="Thanks to erika@example.org"),
            "a session": fields(message="Tool-Session: https://example.invalid/code/session_1"),
            "a home directory": fields(message="fixed in /Users/" + "erika/aludra"),
            "a home directory on Linux": fields(message="see /home/erika/notes"),
        }
        for case, commit in cases.items():
            self.assertNotEqual(history.commit_problems(commit), [], case)


class HistoryTest(unittest.TestCase):
    """The repository has exactly one commit."""

    def test_two_commits_are_one_too_many(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            git(repo, "init", "--quiet")
            for text in ("first", "second"):
                (repo / "README.md").write_text(text)
                git(repo, "add", "README.md")
                git(repo, "commit", "--quiet", "--message", text)
            problems = history.history_problems(repo)
            self.assertEqual(len(problems), 1, problems)
            self.assertTrue(problems[0].startswith("history: 2 commits"), problems)
            git(repo, "reset", "--quiet", "--hard", "HEAD~1")  # the second is no longer reachable
            self.assertEqual(history.history_problems(repo), [])

    def test_a_folder_that_is_no_repository(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            problems = history.history_problems(Path(folder))
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("not a git repository", problems[0])

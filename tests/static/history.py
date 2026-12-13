"""The history that is published with the project: one commit that names nobody private.

The project is published as a fresh repository without the history of the private copy.
`build/publish-tree.sh` makes it: the tree of the current commit
without the working notes, in one commit with an author given on the command line.
`./check --release` runs `history_problems` and fails in every other repository, the private
copy with its hundreds of commits included.

Looked for in author, committer and message of every commit (no values in messages, only the kind):
an e-mail address other than a neutral one, the address of a tool's session, a home directory.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from tests.static.files import REPO

# Separates the fields of one commit and the commits in the output of `git log`.
FIELD = "\x1f"
RECORD = "\x1e"
LOG_FORMAT = FIELD.join(("%H", "%an", "%ae", "%cn", "%ce", "%B")) + RECORD
# Addresses that reach nobody: GitHub's private addresses, local names, reserved domains.
NEUTRAL_ADDRESS = re.compile(
    r"^(?:[^@\s]+@users\.noreply\.github\.com|no-?reply@[^@\s]+"
    r"|[^@\s]+@localhost|[^@\s]+@[^@\s]+\.invalid)$",
    re.IGNORECASE,
)
ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PRIVATE = {
    "the address of a tool's session": re.compile(
        r"^[A-Za-z]+-Session:|/session_[A-Za-z0-9]", re.M
    ),
    "a home directory": re.compile(r"(?:/Users|/home)/[A-Za-z0-9._-]+"),
}


def git_log(repo: Path) -> list[list[str]] | None:
    """Return the fields of every commit reachable from any ref. None outside a repository."""
    try:
        done = subprocess.run(
            ["git", "log", "--all", f"--format={LOG_FORMAT}"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    records = [record.strip("\n") for record in done.stdout.split(RECORD)]
    return [record.split(FIELD) for record in records if record]


def commit_problems(fields: list[str]) -> list[str]:
    """Return what keeps one commit (hash, names, addresses, message) from being published."""
    commit, author, author_address, committer, committer_address, message = fields
    short = commit[:10]
    problems = [
        f"commit {short}: the {role} address is not a neutral one"
        for role, address in (("author", author_address), ("committer", committer_address))
        if not NEUTRAL_ADDRESS.match(address)
    ]
    texts = {"names": f"{author}\n{committer}", "message": message}
    problems += [
        f"commit {short}: the {where} hold an e-mail address"
        for where, text in texts.items()
        if ADDRESS.search(text)
    ]
    problems += [
        f"commit {short}: the {where} hold {kind}"
        for where, text in texts.items()
        for kind, pattern in PRIVATE.items()
        if pattern.search(text)
    ]
    return problems


def history_problems(repo: Path = REPO) -> list[str]:
    """Return what keeps the history of `repo` from being published (module docstring)."""
    commits = git_log(repo)
    if commits is None:
        return [f"{repo}: not a git repository. Publish the one build/publish-tree.sh makes"]
    problems = []
    if len(commits) != 1:
        problems.append(
            f"history: {len(commits)} commits, but the published repository has exactly one "
            "(build/publish-tree.sh)"
        )
    if len(commits) <= 1:
        problems += [problem for fields in commits for problem in commit_problems(fields)]
    return problems


def main() -> int:
    """Print the problems of the history of the repository this file is in. Return 1 if any."""
    problems = history_problems()
    print("\n".join(problems or ["history: one commit, nothing private"]))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

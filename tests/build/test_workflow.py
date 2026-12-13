"""The workflows on GitHub: check.yml pinned, read-only, strict. pages.yml pinned.

pages.yml is the only one that writes, and only to Pages, from its deploy job, and only when started
by hand (the project starts without a website). The shell of a step (`run:`) runs here against
stand-ins. What GitHub itself reads (jobs, containers, rights, actions) can only be read as text and
is marked as a text check.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.build.script_case import ScriptCase
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO

WORKFLOW = REPO / ".github/workflows/check.yml"
PAGES = REPO / ".github/workflows/pages.yml"
PINS = REPO / "build/pins.env"
USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)", re.MULTILINE)
PINNED_ACTION = re.compile(r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")
# Why a check reads the workflow: GitHub reads it. Of it only the shell of a step runs here.
GITHUB = "only GitHub reads it"
NOTE = 'printf "%s\\n" "$(basename "$0") $*" >> "$CALLS"\n'
CONFINEMENT = "Confinement of data parts and data mounts by the kernel (as root)"
INSTALL = "Install the programs the tests need (pinned state of the Debian archive)"


def pinned(name: str) -> str:
    """Return a value of build/pins.env."""
    lines = PINS.read_text(encoding="utf-8").splitlines()
    return next(line.split("=", 1)[1] for line in lines if line.startswith(f"{name}="))


def step(text: str, name: str) -> str:
    """Return the shell of the step of the test job of this name (its `run: |` block)."""
    lines = text.splitlines()
    job = lines.index("  tests:")
    start = next(i for i in range(job, len(lines)) if lines[i].strip() == f"- name: {name}")
    run = start + 1
    if lines[run].strip() != "run: |":
        raise AssertionError(f"the step {name!r} has no block of shell")
    indent = len(lines[run + 1]) - len(lines[run + 1].lstrip())
    block = []
    for line in lines[run + 1 :]:
        if line.strip() and len(line) - len(line.lstrip()) < indent:
            break
        block.append(line[indent:])
    return "\n".join(block).strip() + "\n"


class WorkflowTest(CheckCase):
    """Actions by commit, no write permission, the device's container, every part of ./check."""

    def setUp(self) -> None:
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_the_workflows_are_known(self) -> None:
        names = sorted(path.name for path in WORKFLOW.parent.iterdir())
        expected = ["check.yml", "pages.yml", "release.yml", "security-updates.yml"]
        self.check("only the four known workflows", names == expected, names)

    def test_actions_are_pinned_by_commit(self) -> None:
        actions = USES.findall(self.text)
        loose = [action for action in actions if not PINNED_ACTION.match(action)]
        self.check_text(
            "there are actions, each pinned by its commit", actions and not loose, loose, why=GITHUB
        )

    def test_permissions_are_read_only(self) -> None:
        self.check_text(
            "the token may only read", "permissions:\n  contents: read\n" in self.text, why=GITHUB
        )
        self.check_text(
            "no step writes or uses a secret",
            "write" not in self.text.replace("--write", "") and "secrets." not in self.text,
            why=GITHUB,
        )
        self.check_text(
            "checkout keeps no credentials",
            self.text.count("persist-credentials: false") == self.text.count("actions/checkout@"),
            why=GITHUB,
        )

    def test_tests_run_in_the_pinned_container(self) -> None:
        image = pinned("DEBIAN_IMAGE")
        self.check_text(
            "the tests run in the container of build/pins.env",
            f"image: {image}\n" in self.text,
            image,
            why=GITHUB,
        )
        self.check_text(
            "... with the state of the Debian archive of build/pins.env",
            f"DEBIAN_SNAPSHOT: {pinned('DEBIAN_SNAPSHOT')}\n" in self.text,
            why=GITHUB,
        )

    def test_what_a_step_leaves_out_runs_strictly_in_another(self) -> None:
        left_out = set(re.findall(r"\./check .*--except (\S+)", self.text))
        strict_alone = set(re.findall(r"\./check [a-z ]+ --only (\S+) --strict$", self.text, re.M))
        self.check_text(
            "the confinement is left out of the ordinary run", left_out, left_out, why=GITHUB
        )
        self.check_text(
            "... and runs strictly on its own", left_out <= strict_alone, strict_alone, why=GITHUB
        )
        self.check_text(
            "... with the right to create namespaces",
            "options: --cap-add SYS_ADMIN --security-opt seccomp=unconfined" in self.text,
            why=GITHUB,
        )

    def test_reuse_is_installed_as_check_asks_for_it(self) -> None:
        asked = re.search(r'"reuse": \'pipx install "(reuse[^=]*)==', (REPO / "check").read_text())
        wanted = f'"{asked.group(1)}==$(./check --pinned reuse)"' if asked else "reuse in ./check"
        self.check_text(
            "the lint job installs reuse with the extra that ./check names",
            wanted in self.text,
            wanted,
            why=GITHUB,
        )

    def test_every_part_of_check_runs(self) -> None:
        commands = re.findall(r"\./check ([a-z ]+?)(?: --.*)?$", self.text, re.MULTILINE)
        parts = {part for command in commands for part in command.split()}
        declared = re.search(r"^PARTS = \(([^)]*)\)", (REPO / "check").read_text(), re.MULTILINE)
        known = set(re.findall(r'"(\w+)"', declared.group(1))) if declared else set()
        self.check_text(
            "every part of ./check runs on GitHub",
            parts == known,
            (sorted(parts), sorted(known)),
            why=GITHUB,
        )


class WorkflowStepsTest(ScriptCase):
    """The shell of the steps of the test job, run with stand-ins for what it calls."""

    def setUp(self) -> None:
        super().setUp()
        self.text = WORKFLOW.read_text(encoding="utf-8")
        for name in ("apt-get", "useradd", "chown", "git", "runuser", "check"):
            self.stand_in(name, "#!/bin/sh\n" + NOTE)

    def run_step(self, name: str, **variables: str) -> int:
        """Run the shell of a step. ./check is the stand-in, /etc/apt a folder of the test."""
        shell = step(self.text, name).replace("/etc/apt", str(self.work / "apt"))
        shell = shell.replace("./check ", f"{self.work}/bin/check ")
        script = self.work / "step.sh"
        script.write_text("set -e\n" + shell)
        return self.run_bash(script, GITHUB_WORKSPACE=str(self.project), **variables)

    def test_the_programs_of_the_tests_come_from_the_pinned_archive(self) -> None:
        apt = self.work / "apt"
        (apt / "sources.list.d").mkdir(parents=True)
        (apt / "sources.list.d/debian.sources").write_text("the live archive\n")
        snapshot = pinned("DEBIAN_SNAPSHOT")
        status = self.run_step(INSTALL, DEBIAN_SNAPSHOT=snapshot)
        lines = (apt / "sources.list").read_text().splitlines() if status == 0 else []
        self.check(
            "the archive, its updates and its security updates, each at the pinned state",
            len(lines) == 3
            and all("http://snapshot.debian.org/archive/" in line for line in lines)
            and all(f"/{snapshot} trixie" in line for line in lines),
            (status, self.output, lines),
        )
        self.check("... the live one removed", not (apt / "sources.list.d/debian.sources").exists())

    def test_the_tests_run_strict_as_an_ordinary_user(self) -> None:
        self.check("the step runs", self.run_step("Check") == 0, self.output)
        as_tester = [w for w in self.called("runuser") if w[:3] == ["-u", "tester", "--"]]
        commands = [w[3:] for w in as_tester]
        started = [
            [Path(words[4]).name, *words[5:]]
            for words in commands
            if words[:1] == ["env"] and len(words) > 4
        ]
        expected = ["check", "unit", "system", "build", "remote", "--strict", "--except"]
        self.check(
            "./check runs as the user tester, strict, all but the confinement",
            [words for words in started if words[0] == "check"] == [[*expected, "_confinement"]],
            as_tester,
        )
        self.check(
            "... who owns the checkout",
            ["-R", "tester", str(self.project)] in self.called("chown"),
            self.called("chown"),
        )

    def test_the_confinement_runs_strict_as_root(self) -> None:
        status = self.run_step(CONFINEMENT)
        self.check(
            "./check of the confinement alone, strict, without another user",
            status == 0
            and self.called("check") == [["unit", "system", "--only", "_confinement", "--strict"]]
            and self.called("runuser") == [],
            (self.recorded(), self.output),
        )


class PagesWorkflowTest(CheckCase):
    """Publishes website/ only: pinned, current pages, the two rights of Pages in the deploy job."""

    def setUp(self) -> None:
        # Without the lines of comments, which may name what the workflow does not do.
        self.text = re.sub(r"^\s*#.*\n", "", PAGES.read_text(encoding="utf-8"), flags=re.MULTILINE)
        head, _, jobs = self.text.partition("\njobs:\n")
        self.head = head
        self.jobs = {
            match.group(1): match.group(2)
            for match in re.finditer(r"^  ([\w-]+):\n((?:    .*\n|\n)*)", jobs, re.MULTILINE)
        }

    def check(self, name: str, passed: object, detail: object = "") -> None:
        """Every check of this workflow reads it: nothing of it runs here (no shell step)."""
        self.check_text(name, passed, detail, why=GITHUB)

    def test_actions_are_pinned_by_commit(self) -> None:
        actions = USES.findall(self.text)
        loose = [action for action in actions if not PINNED_ACTION.match(action)]
        self.check("there are actions, each pinned by its commit", actions and not loose, loose)

    def test_runs_only_by_hand(self) -> None:
        # The project starts without a website: no push publishes it (tests/static/release.py,
        # WEBSITE_PUBLISHED).
        trigger = self.head.partition("\non:\n")[2].partition("\n\n")[0]
        self.check("only by hand, no push", trigger == "  workflow_dispatch:", trigger)

    def test_only_the_deploy_job_may_write_and_only_to_pages(self) -> None:
        self.check("the token may only read", "\npermissions:\n  contents: read\n" in self.head)
        self.check(
            "two jobs, build and deploy", sorted(self.jobs) == ["build", "deploy"], self.jobs
        )
        build, deploy = self.jobs.get("build", ""), self.jobs.get("deploy", "")
        self.check(
            "the build job keeps the rights of the workflow",
            "permissions:" not in build and "write" not in build,
        )
        self.check(
            "the deploy job: pages: write and id-token: write, nothing else",
            "    permissions:\n      pages: write\n      id-token: write\n    environment:"
            in deploy
            and deploy.count("write") == 2,
        )
        self.check("no other write in the workflow", self.text.count("write") == 2)
        self.check("no secret", "secrets." not in self.text)
        self.check(
            "checkout keeps no credentials",
            self.text.count("persist-credentials: false") == self.text.count("actions/checkout@"),
        )

    def test_publishes_current_pages_without_sources_and_tools(self) -> None:
        build = self.jobs.get("build", "")
        steps = [
            "python3 website/tools/build.py --check",
            "--exclude=/src/ --exclude=/tools/ --exclude=/README.md website/ _site/",
            "actions/configure-pages@",
            "actions/upload-pages-artifact@",
        ]
        places = [build.find(step) for step in steps]
        self.check(
            "pages checked, then gathered, then uploaded",
            -1 not in places and places == sorted(places),
            places,
        )
        self.check("... the gathered folder", "path: _site\n" in build)
        self.check("deployed after the build", "needs: build" in self.jobs.get("deploy", ""))
        self.check("one deployment at a time", "concurrency:\n  group: pages\n" in self.head)

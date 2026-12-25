"""Checks the release workflows (.github/workflows/release.yml, security-updates.yml) and helper.

Verifies YAML syntax, full-SHA pinning of every action, least-privilege permissions per job,
protected environments for signing keys, absence of untrusted input interpolation in shell steps,
and the behavior of build/release_github.sh against stand-ins.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from tests.build.script_case import ScriptCase
from tests.lib.checks import CheckCase
from tests.lib.paths import REPO

WORKFLOWS_DIR = REPO / ".github/workflows"
RELEASE_WF = WORKFLOWS_DIR / "release.yml"
SECURITY_WF = WORKFLOWS_DIR / "security-updates.yml"
HELPER = REPO / "build/release_github.sh"
USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)", re.MULTILINE)
PINNED_ACTION = re.compile(r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")
TOP_JOB = re.compile(r"^  ([\w-]+):\n((?:    .*\n|\n)*)", re.MULTILINE)
GITHUB = "only GitHub reads it"
NOTE = 'printf "%s\\n" "$(basename "$0") $*" >> "$CALLS"\n'


def strip_comments(text: str) -> str:
    """Remove full-line YAML comments so checks match active workflow lines."""
    return re.sub(r"^\s*#.*\n", "", text, flags=re.MULTILINE)


def split_jobs(text: str) -> tuple[str, dict[str, str]]:
    """Split a workflow file into header and `{job_name: job_body}`."""
    head, _, jobs_part = strip_comments(text).partition("\njobs:\n")
    jobs = {match.group(1): match.group(2) for match in TOP_JOB.finditer(jobs_part)}
    return head, jobs


def _check_job_needs(name: str, jobs: dict[str, str]) -> list[str]:
    problems: list[str] = []
    for job_name, body in jobs.items():
        for match in re.finditer(r"^\s+needs:\s*(.+)$", body, re.MULTILINE):
            raw = match.group(1).strip().strip("[]")
            problems.extend(
                f"{name}: job {job_name} needs unknown job {dep}"
                for dep in (item.strip() for item in raw.split(",") if item.strip())
                if dep not in jobs
            )
    return problems


def parse_yaml_check(path: Path) -> list[str]:
    """Validate workflow YAML with Ruby's YAML parser when available plus pure-Python checks."""
    text = path.read_text(encoding="utf-8")
    problems = [
        f"{path.name}:{lineno}: tab character in YAML"
        for lineno, line in enumerate(text.splitlines(), start=1)
        if "\t" in line
    ]
    head, jobs = split_jobs(text)
    problems.extend(
        f"{path.name}: missing top-level {key}"
        for key in ("name:", "on:", "permissions:")
        if not re.search(rf"^{key}", head, re.MULTILINE)
    )
    if not jobs:
        problems.append(f"{path.name}: no jobs defined")
    problems.extend(_check_job_needs(path.name, jobs))
    ruby = shutil.which("ruby")
    if ruby:
        cmd = [ruby, "-ryaml", "-e", "YAML.load_file(ARGV[0])", str(path)]
        done = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            problems.append(f"{path.name}: YAML parse error: {done.stderr.strip()}")
    return problems


class ReleaseWorkflowsTest(CheckCase):
    """Pinning, least permissions, protected environments and YAML lint of release workflows."""

    def test_all_workflow_yaml_files_are_valid(self) -> None:
        files = sorted(WORKFLOWS_DIR.glob("*.yml"))
        problems = [msg for path in files for msg in parse_yaml_check(path)]
        self.check("all workflow YAML files parse cleanly", files and not problems, problems)

    def test_every_action_is_pinned_by_full_sha_and_no_credentials_persisted(self) -> None:
        for path in (RELEASE_WF, SECURITY_WF):
            text = strip_comments(path.read_text(encoding="utf-8"))
            actions = USES.findall(text)
            loose = [action for action in actions if not PINNED_ACTION.match(action)]
            self.check_text(
                f"{path.name}: all actions pinned to 40-hex commit SHA",
                actions and not loose,
                loose,
                why=GITHUB,
            )
            self.check_text(
                f"{path.name}: checkout never persists credentials",
                text.count("persist-credentials: false") == text.count("actions/checkout@"),
                why=GITHUB,
            )

    def test_release_workflow_permissions_and_environments(self) -> None:
        head, jobs = split_jobs(RELEASE_WF.read_text(encoding="utf-8"))
        self.check_text(
            "top-level read only", "\npermissions:\n  contents: read\n" in head, why=GITHUB
        )
        expected = ["notify-failure", "prepare", "promote-stable", "publish-beta", "verify"]
        self.check_text("expected jobs", sorted(jobs) == expected, sorted(jobs), why=GITHUB)
        for name in ("prepare", "verify"):
            self.check_text(
                f"{name}: read-only and no secrets",
                "write" not in jobs[name] and "secrets." not in jobs[name],
                why=GITHUB,
            )
        pub, prom = jobs["publish-beta"], jobs["promote-stable"]
        self.check_text(
            "publish-beta uses environment release, contents: write, signing secrets",
            "environment:\n      name: release\n" in pub
            and "permissions:\n      contents: write\n" in pub
            and "secrets.UPDATE_SIGNING_KEY" in pub
            and "secrets.UPDATE_SIGNING_CERT" in pub,
            why=GITHUB,
        )
        self.check_text(
            "promote-stable uses release-stable without signing secrets",
            "environment:\n      name: release-stable\n" in prom
            and "permissions:\n      contents: write\n" in prom
            and "secrets." not in prom,
            why=GITHUB,
        )
        self.check_text(
            "notify-failure only has issues: write and no secrets",
            "permissions:\n      issues: write\n" in jobs["notify-failure"]
            and "secrets." not in jobs["notify-failure"],
            why=GITHUB,
        )

    def test_security_workflow_permissions_triggers_and_environment(self) -> None:
        head, jobs = split_jobs(SECURITY_WF.read_text(encoding="utf-8"))
        self.check_text(
            "top-level read only", "\npermissions:\n  contents: read\n" in head, why=GITHUB
        )
        self.check_text(
            "runs only on schedule and workflow_dispatch (never pull_request)",
            "schedule:" in head and "workflow_dispatch:" in head and "pull_request" not in head,
            why=GITHUB,
        )
        for name in ("assess", "verify-security"):
            self.check_text(
                f"{name}: read-only and no secrets",
                "write" not in jobs[name] and "secrets." not in jobs[name],
                why=GITHUB,
            )
        pub = jobs["publish-security"]
        self.check_text(
            "publish-security uses environment release-security and signing secrets",
            "environment:\n      name: release-security\n" in pub
            and "permissions:\n      contents: write\n" in pub
            and "secrets.UPDATE_SIGNING_KEY" in pub
            and "secrets.UPDATE_SIGNING_CERT" in pub,
            why=GITHUB,
        )
        self.check_text(
            "refresh-and-promote needs no signing secrets",
            "permissions:\n      contents: write\n" in jobs["refresh-and-promote"]
            and "secrets." not in jobs["refresh-and-promote"],
            why=GITHUB,
        )
        self.check_text(
            "notify only has issues: write",
            "permissions:\n      issues: write\n" in jobs["notify"]
            and "secrets." not in jobs["notify"],
            why=GITHUB,
        )

    def test_security_update_is_built_from_the_released_branch(self) -> None:
        jobs = split_jobs(SECURITY_WF.read_text(encoding="utf-8"))[1]
        verify, publish = jobs["verify-security"], jobs["publish-security"]
        guard = verify.find('check-released-line "$TAG" "$MAIN"')
        self.check_text(
            "verify-security checks out released with its tags and looks at it before the build",
            "ref: refs/heads/released\n          fetch-depth: 0\n" in verify
            and 0 < guard < verify.find("build/run.sh"),
            why=GITHUB,
        )
        verified = "${{ needs.verify-security.outputs.commit }}\n"
        self.check_text(
            "publish-security builds and tags the commit that was verified, not main",
            f"ref: {verified}" in publish
            and f"RELEASE_TARGET: {verified}" in publish
            and '"$(git rev-parse HEAD)" = "$VERIFIED"' in publish
            and "github.sha" not in publish,
            why=GITHUB,
        )

    def test_no_untrusted_expression_interpolation_in_shell(self) -> None:
        bad = re.compile(r"\$\{\{\s*(?:inputs\.|github\.ref_name|github\.event\.)")
        for path in (RELEASE_WF, SECURITY_WF):
            lines = path.read_text(encoding="utf-8").splitlines()
            in_run = False
            run_indent = 0
            hits: list[str] = []
            for lineno, line in enumerate(lines, start=1):
                stripped = line.lstrip()
                indent = len(line) - len(stripped)
                if stripped.startswith("run:"):
                    in_run = stripped == "run: |"
                    run_indent = indent
                    if not in_run and bad.search(stripped):
                        hits.append(f"{path.name}:{lineno}")
                    continue
                if in_run and stripped and indent <= run_indent:
                    in_run = False
                if in_run and bad.search(line):
                    hits.append(f"{path.name}:{lineno}")
            self.check_text(
                f"{path.name}: inputs and refs passed via env, not interpolated in run:",
                not hits,
                hits,
                why=GITHUB,
            )


class ReleasedLineTest(ScriptCase):
    """check-released-line of build/release_github.sh in a repository of its own."""

    def setUp(self) -> None:
        super().setUp()
        shutil.copy(REPO / "build/pins.env", self.project / "build/pins.env")
        shutil.copy(HELPER, self.project / "build/release_github.sh")
        self.workflow = self.project / ".github/workflows/a.yml"
        self.workflow.parent.mkdir(parents=True)
        self.workflow.write_text("name: a\n")
        self.git("init", "--quiet", "--initial-branch=main")
        self.commit("release")
        self.git("tag", "v1.3")
        self.git("branch", "released")

    def git(self, *arguments: str) -> None:
        """Run git in the project, without the settings of the person running the tests."""
        settings = ("user.name=T", "user.email=t@localhost", "commit.gpgsign=false")
        options = [part for setting in settings for part in ("-c", setting)]
        nowhere = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
        command = ["git", "-C", str(self.project), *options, *arguments]
        subprocess.run(command, check=True, capture_output=True, env=nowhere)

    def commit(self, message: str) -> None:
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "--message", message)

    def status(self, tag: str) -> int:
        """Run the check on released, as the workflow does."""
        self.git("checkout", "--quiet", "released")
        script = self.project / "build/release_github.sh"
        return self.run_bash(script, "check-released-line", tag, "main")

    def test_the_line_of_the_release_passes(self) -> None:
        self.commit("feature on main")
        self.git("checkout", "--quiet", "released")
        self.commit("repair")
        self.git("tag", "v1.3-sec20261201")
        self.git("tag", "channels")
        self.check("a later update of the same release", self.status("v1.3-sec20261208.2") == 0)

    def test_another_release_is_refused(self) -> None:
        self.commit("feature on main")
        self.git("tag", "v1.4-beta1")
        status = self.status("v1.4-beta1-sec20261208")
        self.check("released was not moved", status != 0 and "holds v1.3" in self.output)
        self.git("reset", "--quiet", "--hard", "v1.4-beta1")
        self.check("... passes once it was", self.status("v1.4-beta1-sec20261208") == 0)
        self.check("... and no longer for the old one", self.status("v1.3-sec20261208") != 0)
        self.check("only the tag of a security update", self.status("v1.4-beta1") != 0)

    def test_other_workflow_files_than_main_are_refused(self) -> None:
        self.workflow.write_text("name: b\n")
        self.commit("workflow on main")
        status = self.status("v1.3-sec20261208")
        self.check("they differ", status != 0 and "workflow files" in self.output, self.output)


class ReleaseGithubHelperTest(ScriptCase):
    """Tests build/release_github.sh channel upload and release publishing with stand-ins."""

    def setUp(self) -> None:
        super().setUp()
        shutil.copy(REPO / "build/pins.env", self.project / "build/pins.env")
        shutil.copy(HELPER, self.project / "build/release_github.sh")
        gh = (
            "#!/bin/sh\n"
            + NOTE
            + 'if [ "$1" = release ] && [ "$2" = view ]; then exit "${GH_VIEW_EXIT:-0}"; fi\n'
        )
        self.stand_in("gh", gh)
        self.stand_in("xz", "#!/bin/sh\n" + NOTE + 'cat "$4"\n')

    def test_upload_channels_creates_release_when_missing_and_uploads(self) -> None:
        channels = self.work / "channels"
        channels.mkdir()
        (channels / "beta.json").write_text(json.dumps({"version": "1.3"}) + "\n")
        (channels / "stable.json").write_text(json.dumps({"version": "1.3"}) + "\n")
        status = self.run_bash(
            self.project / "build/release_github.sh",
            "upload-channels",
            str(channels),
            GH_VIEW_EXIT="1",
        )
        self.check("upload succeeds", status == 0, self.output)
        gh_calls = self.called("gh")
        self.check(
            "creates prerelease channels then uploads files with --clobber",
            any(c[:3] == ["release", "create", "channels"] for c in gh_calls)
            and any(c[:4] == ["release", "upload", "channels", "--clobber"] for c in gh_calls),
            gh_calls,
        )

    def test_after_a_stop_the_package_list_is_the_one_of_the_release(self) -> None:
        channels = self.work / "channels"
        channels.mkdir()
        url = "https://github.com/example/aludra/releases/download/v1.3/aludra-1.3.raucb"
        (channels / "beta.json").write_text(json.dumps({"version": "1.3", "url": url}) + "\n")
        script = self.project / "build/release_github.sh"
        missing = self.run_bash(script, "released-packages", str(channels))
        self.check("without a list it fails", missing != 0, self.output)
        (channels / "packages.txt").write_text("# pkg\n")
        status = self.run_bash(script, "released-packages", str(channels))
        wanted = ["release", "download", "v1.3", "--pattern", "packages.txt"]
        calls = self.called("gh")
        self.check("it comes from the release beta names", status == 0, self.output)
        self.check("by its tag", any(call[:5] == wanted for call in calls), calls)
        stop = split_jobs(SECURITY_WF.read_text(encoding="utf-8"))[1]["stop-beta"]
        steps = re.findall(r"^ +\S+ (?:-B )?build/release_\w+\.\w+ ([\w-]+)", stop, re.MULTILINE)
        wanted_steps = ["fetch-channels", "stop", "upload-channels"]
        wanted_steps += ["released-packages", "upload-channels"]
        self.check("the stop goes out before the list is fetched", steps == wanted_steps, steps)

    def test_the_state_goes_up_first_and_every_file_by_itself(self) -> None:
        channels = self.work / "channels"
        channels.mkdir()
        order = ["channel-state.json", "stopped-packages.txt", "stable.json", "beta.json"]
        order.append("packages.txt")
        for name in order:
            (channels / name).write_text("{}\n")
        status = self.run_bash(
            self.project / "build/release_github.sh", "upload-channels", str(channels)
        )
        sent = [call[4:] for call in self.called("gh") if call[:2] == ["release", "upload"]]
        self.check("upload succeeds", status == 0, self.output)
        self.check("in this order", sent == [[str(channels / name)] for name in order], sent)
        before = len(self.called("gh"))
        self.run_bash(
            self.project / "build/release_github.sh", "upload-channels", str(channels), "beta.json"
        )
        named = [call[4:] for call in self.called("gh")[before:] if call[1] == "upload"]
        self.check("only what is named", named == [[str(channels / "beta.json")]], named)

    def test_publish_release_compresses_install_image_and_creates_release(self) -> None:
        assets = self.work / "assets"
        assets.mkdir()
        for name, body in (
            ("notes.md", "Release 1.3\n"),
            ("aludra-1.3.raucb", "bundle"),
            ("aludra-install.img", "install"),
            ("packages.txt", "# pkg\n"),
            ("debian-sources.tar", "tar"),
            ("pins.env", "DEBIAN_SNAPSHOT=20261124T000000Z\n"),
        ):
            (assets / name).write_text(body)
        status = self.run_bash(
            self.project / "build/release_github.sh",
            "publish-release",
            "v1.3",
            "1.3",
            str(assets / "notes.md"),
            str(assets / "aludra-1.3.raucb"),
            str(assets / "aludra-install.img"),
            str(assets / "packages.txt"),
            str(assets / "debian-sources.tar"),
            str(assets / "pins.env"),
            RELEASE_TARGET="abcdef123456",
        )
        self.check("publish succeeds", status == 0, self.output)
        creates = [c for c in self.called("gh") if c[:3] == ["release", "create", "v1.3"]]
        self.check(
            "gh release create uploads bundle, compressed install image, sources and SHA256SUMS",
            len(creates) == 1
            and "--target" in creates[0]
            and any(arg.endswith("aludra-1.3.raucb") for arg in creates[0])
            and any(arg.endswith("aludra-install-1.3.img.xz") for arg in creates[0])
            and any(arg.endswith("debian-sources.tar") for arg in creates[0])
            and any(arg.endswith("SHA256SUMS") for arg in creates[0]),
            creates,
        )

"""aludra-ssh-host-keys: the host keys of the first start, also after a power cut during it."""

from __future__ import annotations

from tests.lib.checks import CheckCase
from tests.system.shell_case import ShellCase
from tests.system.test_units import UNITS, unit

UNIT = "aludra-ssh-host-keys.service"
KINDS = ("rsa", "ecdsa", "ed25519")
# Makes the pair named after -f, and refuses to overwrite one, as ssh-keygen does.
FAKE_SSH_KEYGEN = """#!/bin/sh
echo "ssh-keygen $*" >> CALLS
while [ $# -gt 1 ]; do [ "$1" = -f ] && key=$2; shift; done
[ ! -e "$key" ] || exit 1
echo new > "$key" && echo new > "$key.pub"
"""


class HostKeysTest(ShellCase):
    """Missing keys are made, empty ones made anew, good ones kept."""

    def setUp(self) -> None:
        super().setUp()
        self.keys = self.root / "etc/ssh"
        self.keys.mkdir(parents=True)
        fake = FAKE_SSH_KEYGEN.replace("CALLS", str(self.calls))
        self.executable("bin/ssh-keygen", fake)
        self.executable("bin/sync", "#!/bin/sh\n" + self.log)
        self.script = self.device_script("aludra-ssh-host-keys", **{"/etc/ssh": "etc/ssh"})

    def key(self, kind: str, private: str, public: str) -> None:
        (self.keys / f"ssh_host_{kind}_key").write_text(private)
        (self.keys / f"ssh_host_{kind}_key.pub").write_text(public)

    def content(self, kind: str) -> tuple[str, str]:
        private = self.keys / f"ssh_host_{kind}_key"
        return private.read_text(), private.with_name(private.name + ".pub").read_text()

    def test_first_start_makes_every_key_and_syncs(self) -> None:
        result = self.run_script(self.script)
        self.check("the script succeeds", result.returncode == 0, result)
        self.check("every pair is made", all(self.content(k) == ("new\n", "new\n") for k in KINDS))
        self.check("... and on the drive", self.recorded()[-1:] == ["sync "], self.recorded())

    def test_a_power_cut_left_keys_empty(self) -> None:
        self.key("rsa", "old\n", "old\n")
        self.key("ecdsa", "", "")
        self.key("ed25519", "old\n", "")
        result = self.run_script(self.script)
        self.check("the script succeeds", result.returncode == 0, result)
        self.check("a good pair stays", self.content("rsa") == ("old\n", "old\n"))
        self.check("an empty pair is made anew", self.content("ecdsa") == ("new\n", "new\n"))
        self.check(
            "a pair with an empty half is made anew as a whole",
            self.content("ed25519") == ("new\n", "new\n"),
            self.content("ed25519"),
        )

    def test_keys_of_a_sealed_system_are_made_where_their_links_point(self) -> None:
        """The links stay as the image brought them, the keys go into the data area."""
        data = self.root / "srv/aludra/ssh"
        for kind in KINDS:
            (self.keys / f"ssh_host_{kind}_key").symlink_to(data / f"ssh_host_{kind}_key")
            (self.keys / f"ssh_host_{kind}_key.pub").symlink_to(data / f"ssh_host_{kind}_key.pub")
        result = self.run_script(self.script)
        self.check("the script succeeds", result.returncode == 0, result)
        self.check("every pair is made", all(self.content(k) == ("new\n", "new\n") for k in KINDS))
        self.check(
            "... on the data area, behind the links",
            all((self.keys / f"ssh_host_{k}_key").is_symlink() for k in KINDS)
            and sorted(p.name for p in data.iterdir())
            == sorted(f"ssh_host_{k}_key{end}" for k in KINDS for end in ("", ".pub")),
        )
        self.check("the folder is root's alone", data.stat().st_mode & 0o777 == 0o700)
        before = self.recorded()
        self.run_script(self.script)
        self.check("a second start makes nothing", self.recorded() == [*before, "sync "])

    def test_a_failing_ssh_keygen_fails_the_unit(self) -> None:
        self.executable("bin/ssh-keygen", "#!/bin/sh\nexit 1\n")
        result = self.run_script(self.script)
        self.check("the failure is the unit's", result.returncode != 0, result)


class HostKeysUnitTest(CheckCase):
    """The unit looks again while a key is empty, not only while it is missing."""

    def test_conditions(self) -> None:
        conditions = [
            line.split("=", 1)[1]
            for line in unit_lines()
            if line.startswith("ConditionFileNotEmpty=")
        ]
        self.check(
            "runs while any key is missing or empty",
            sorted(conditions) == sorted(f"|!/etc/ssh/ssh_host_{kind}_key" for kind in KINDS),
            conditions,
        )
        self.check(
            "no condition on existence alone",
            not any(line.startswith("ConditionPathExists") for line in unit_lines()),
        )
        self.check(
            "the script is what it starts",
            unit(UNIT)["Service"]["ExecStart"] == "/usr/local/bin/aludra-ssh-host-keys",
        )


def unit_lines() -> list[str]:
    """Return the lines of the unit (repeated keys included, which the parser of units folds)."""
    return (UNITS / UNIT).read_text(encoding="utf-8").splitlines()

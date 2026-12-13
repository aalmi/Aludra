# Testing

One command runs every check a change has to pass:

```sh
npm ci     # once: installs eslint into node_modules
./check    # everything
```

It has to finish without a single message. GitHub runs the same checks on every pull request and
on every push to `main` (`.github/workflows/check.yml`), the tests in a container with the Debian
release of the device.

Tests need no internet access and no tablet. Network sources are replaced by recorded answers,
data lives in temporary directories and system programs are stand-ins.

## The parts of ./check

`./check` runs these parts in this order. Name one or more to run only those, for example
`./check lint unit`.

| Part | What it checks |
|---|---|
| `lint` | `ruff` (rules and format), `mypy`, `shellcheck`, `eslint` |
| `size` | a file has at most 400 lines, a function at most 40 |
| `secrets` | no keys, passwords or tokens in the files of the project |
| `licences` | every file names its copyright and licence (`reuse lint`, `REUSE.toml`) |
| `unit` | the service and the data parts of the plugins |
| `system` | the scripts and units of the device, the migration tool |
| `build` | the image build and the stick script |
| `remote` | the page for phone and computer in a headless browser |
| `display` | the native display: `qmlformat`, `qmllint`, build and tests |

## Options

| Option | Effect |
|---|---|
| `--changed` | run the four quick parts (`lint`, `size`, `secrets`, `licences`) and only those test parts that read a file changed since the fork point from `main` |
| `--base <ref>` | the commit or branch `--changed` compares with, instead of `main` |
| `--strict` | a skipped test fails the run, as on GitHub |
| `--only <text>` | run only test jobs whose name contains the text |
| `--except <text>` | leave out test jobs whose name contains the text |
| `--jobs <n>` | how many test jobs run side by side |
| `--verbose` | show the output of passing tests too |
| `--pinned <tool>` | print the pinned version of `ruff`, `mypy`, `shellcheck` or `reuse` |

`--changed` counts commits, the index, the working tree and new files. Which part reads which
path is listed in `tests/static/affected.py`. A path the table does not know runs everything.
Use it while you work and run the whole `./check` once before the pull request. GitHub always
runs all parts.

The parts `unit`, `system`, `build` and `remote` split into jobs that run side by side. `--only`,
`--except` and `--jobs` apply to them, for example `./check unit --only upload`. A single test
module also runs on its own:

```sh
python3 -B -m tests.lib.unit_job service.tests.test_settings
```

`./check-plugin <id>` checks one plugin alone: its description, its data part, its tests and
pictures of every view.

## Tools

`./check` stops with an installation hint when a tool is missing.

| Tool | Version | Needed for |
|---|---|---|
| Python | 3.9 or newer | everything |
| git | any | the list of files, `--changed` |
| ruff | 0.17.6 | `lint` |
| mypy | 2.4.1 | `lint` |
| shellcheck | 0.11.0 | `lint` |
| eslint | 10.14.0, from `package-lock.json` | `lint` |
| Node.js | 22 or newer | eslint, `remote` |
| reuse | 6.3.0 | `licences` |
| Chrome or Chromium | any | `remote` (set `CHROME` if it is not found) |
| ffmpeg | any | photo tests (on macOS the built-in `sips` does) |
| Docker | any | `display`, which builds with Qt 6.8 in a Debian container |

The versions of ruff, mypy, shellcheck and reuse are pinned in the `check` script, and GitHub
installs exactly these. A different version may report other findings.

## Where the tests live

Each part of the project keeps its tests next to its code: `service/tests`, `plugins/<id>/tests`,
`remote/tests` and `display/tests`. The folder `tests/` holds what belongs to no single part, that
is the tests of the device scripts (`tests/system`), of the image build (`tests/build`), the
shared helpers (`tests/lib`) and the checks that only read files (`tests/static`).
[`tests/README.md`](../tests/README.md) has the full table and explains the helpers.

## What ./check does not cover

**Safari.** `./check` tests the page for phone and computer in Chrome only, but most people open
it in Safari on an iPhone. After a change to the page, run this once on a Mac:

```sh
python3 -m remote.tools.safari_check
```

It drives Safari on the Mac and on an iPhone of the iOS Simulator. It needs `safaridriver --enable`
once and Xcode for the simulator. See [`remote/README.md`](../remote/README.md#safari).

**The sealed system in a VM.** After a change to the image build, to how the device starts or to
updates, build the sealed system with a serial console and start it in a VM with 32-bit UEFI like
the tablet's:

```sh
ROOT_PW=<password> KERNEL_EXTRA="console=ttyS0,115200 systemd.default_device_timeout_sec=600" build/run.sh sealed
VM_PASSWORD=<password> build/vm-check.sh
```

It runs QEMU in a container, takes about two hours and writes its findings to
`out/vm/vm-report.json`. Names after the command run only some of its checks:

| Name | What it checks | Takes about |
|---|---|---|
| `sealed`, `plain`, `corrupt` | the start with and without dm-verity, a changed byte of the system is a read error | half an hour together |
| `update` | updates with RAUC: good, broken, hanging, with power cuts (needs about 6 GB of room in Docker) | an hour |
| `signature` | signed updates: whom the system trusts, the update channel, what it refuses | half an hour |
| `migration` | the move of a tablet of the old layout to the sealed system with `aludra-backup`. Runs only when named, and needs a second image (`DISK_BYTES=4294967296 build/run.sh test`) | more than an hour |

After a change to updates, GRUB or the health report run at least `update`. After a change to
keys, versions or the channel run `signature`. The head of `build/vm-check.sh` says more.

**The device.** Touch, brightness and behaviour under load can only be checked on the tablet.
Anything that moves for longer than a second needs a measurement there. Say in the pull request
what you ran and what you could not check.

## Before publishing

`./check --release` runs the usual parts and a release check on top (`tests/static/release.py`).
The release check fails while a value that is set only on publication (contact, copyright holder,
imprint) is still a placeholder. It also fails unless the repository has exactly one commit and
that commit carries no private data. `build/publish-tree.sh --author "Name <address>" <new folder>`
makes the repository to publish from the current commit, a new folder with a fresh git and one
commit, and `./check --release` is meant to run there.

# Tests

Everything runs without internet access and without a tablet. Network sources are replaced by a
local mock, data live in temporary directories, system programs are stand-ins.

Each part of the project keeps its tests next to its code. This folder holds what belongs to no
single part: the tests of the device scripts and of the image build, the shared helpers and the
checks that only read files.

| What is tested | Where | Run with |
|---|---|---|
| service (`service/frame_service`) | `service/tests/test_*.py` | `./check unit` |
| data parts of the plugins | `plugins/<id>/tests/test_*.py` | `./check unit`, `./check-plugin <id>` |
| scripts and units of the device (`rootfs/`) | `tests/system/test_*.py` | `./check system` |
| migration of existing devices (`migration/`, `build/migration_bundle.py`) | `tests/system/test_migration_*.py` | `./check system` |
| image build and stick script (`build/`, `write-stick.sh`) | `tests/build/test_*.py` | `./check build` |
| page for phone and computer (`remote/page`) | `remote/tests/*.test.mjs` | `./check remote` |
| display (`display/`) and display parts of the plugins | `display/tests`, `plugins/<id>/tests/*.qml` | `./check display` (needs Docker) |
| every file: lint, size rule, secret search | `tests/static/` | `./check lint size secrets` |

## Running

```sh
./check                       # everything, in the order of ./check --help
./check unit system build     # the Python test groups
./check unit --only upload    # jobs whose name contains "upload"
./check unit --except upload  # all jobs but those
./check remote --verbose      # show the output of passing jobs too
./check --strict              # a skipped test fails the run (as on GitHub)
./check --help
```

Needed: Python 3.9 or newer, `git`, Node.js 22 or newer, Google Chrome or Chromium (set `CHROME` to the
binary if it is not found), `ffmpeg` (on macOS the built-in `sips` is used instead), for
`./check lint` the tools `ruff`, `mypy`, `shellcheck` and eslint (`npm ci`), for `./check licences`
the tool `reuse`, and for `./check display` Docker (or Qt 6.8
on a Debian trixie machine). `./check` stops with an installation hint when something is missing.

A single test module also runs on its own:

```sh
python3 -B -m tests.lib.unit_job service.tests.test_settings
python3 -B -m tests.lib.unit_job tests.system.test_installer
```

## Layout of this folder

| Path | Content |
|---|---|
| `system/` | `unittest` modules that run the scripts under `rootfs/usr/local/bin` in an imitated device (`shell_case.py`: their fixed paths point into a temporary directory, system programs are stand-ins that note their call, and what a script asks the service package is answered by the real package), and that read the units and the names of the files on the photo card (`test_card_file_names.py`) |
| `build/` | `unittest` modules for `build/*.sh` and the stick script against a stand-in project and image root (`script_case.py`). The image build itself (Docker, about twenty minutes) is not run as a whole. Its parts run against a stand-in container (`build_parts.py`: /src and /out point into the test, chroot, debootstrap and the scripts it calls are stand-ins), the shell of the steps of the workflow as well |
| `lib/` | shared helpers, see below |
| `static/` | the checks of `./check` that only read files: size rule, secret search, and the rules for QML no tool of Qt checks: what `qmlformat` must not get to see, no test function Qt Quick Test would never run, and no time of day read in the frame past `Device.now()` (`qml_rules.py`, run by the display part and by `./check-plugin`). Also the check before publishing (`release.py`, `./check --release`) |

There is no `fixtures/` directory: test data is generated at run time by `lib/fixtures.py`
(synthetic photos, settings for Berlin, invented names and keys).
`service/tests/legacy_samples.py` builds a device of the first version the same way. The
exceptions are `service/tests/data/mosaic-640x480.heic`, a synthetic mosaic in the format of an
iPhone, `capture-640x480.heic`, the same mosaic with invented capture data, and
`quadrants-1200x900.heic`, four plain quarters stored in tiles as an iPhone stores
its photos: no tool on Linux can write HEIC. Nothing from a real installation belongs into this
repository.

Helpers in `lib/`:

| File | Purpose |
|---|---|
| `runner.py` | turns every test module and every browser test file (and variant) into a job, runs the jobs side by side and sums up their check points |
| `unit_job.py` | runs one `unittest` module as a job |
| `fixtures.py` | generates photos and what the service expects below `ALUDRA_TEST`: `etc/settings.json` (core settings under their API names, the choices of the plugins), `etc/secrets.json`, photos in `card/` |
| `mock_sources.py` | one local HTTP server standing in for weather, news, stocks, waste collection, place names and place search. Sources can be broken, slowed down or answered differently |
| `network_guard.py`, `service_launcher.py` | start the service behind a guard that refuses any request that would leave the machine. `unit_job.py` installs the same guard (urllib and sockets, so also the broker of the data parts) unless `ALUDRA_CONTRACT` is set |
| `stack.py` | starts mock + service on free ports in a fresh temporary directory and waits for `/api/v2/state`. Removes everything afterwards |
| `service_case.py`, `client.py`, `checks.py` | `ServiceCase` (a running service per test class), a small HTTP client, `CheckCase.check()` (counted check points) |
| `chrome.py`, `cdp.mjs`, `checks.mjs` | headless Chrome with a profile of its own, the page driver over the DevTools protocol and the check points of the browser tests |
| `safari.py`, `webdriver.mjs` | safaridriver on a port of its own and a small WebDriver client, for the Safari check of the page (macOS only, not part of `./check`, `remote/README.md`) |
| `plugin_testing.py` | for the tests of a plugin's data part: `SourceCase` (network that answers from the test, standing clock, folder for files), `run_in_starter` (docs/plugins.md) |
| `plugin_check.py` | the checks of `./check-plugin <id>` that need no Qt |
| `temp.py`, `waiting.py`, `jpeg.py`, `paths.py` | temporary directories, waiting for a condition, the size of a JPEG, places in the repository |

## Skipped tests

A test that cannot run on this machine (HEIC needs ffmpeg 7 or macOS `sips`, memory limits need
Linux, some access tests a second network address) is skipped by `unittest`. A skip proves
nothing, so it is never silently green: the runner lists every skipped test with its reason
and counts them in the summary, and `./check --strict` fails on any. GitHub runs strict, in
Debian trixie like the device, as an ordinary user. The modules that need root, the confinement
of data parts, of their files and of the image converter by the kernel (`test_*_confinement.py`,
for example `service/tests/test_plugin_confinement.py`), run there in a step of their own as
root, strict as well. Anywhere else each starts itself in the tools container through Docker,
and only without Docker is it skipped. A new module of this kind needs `_confinement` in its
name: that is how the workflow picks the ones to run as root.

## How a run works

Every job is a process of its own with its own mock sources, service, browser and temporary data
directory, so jobs neither share state nor depend on their order, and they run side by side. All
temporary data lives below one directory that the runner deletes at the end. Left-over processes of
a job are killed with its process group.

A browser test file can declare variants in its header (`// variants: phone desktop`). It then runs
once per variant.

## Adding a test

Through the API of the running service (`service/tests/test_<topic>.py`):

```python
from service.tests.api_support import ApiCase


class BrightnessTest(ApiCase):
    """Brightness is stored and limited to 5..100."""

    def test_brightness(self) -> None:
        status, state = self.post("/api/v2/settings", {"brightness": 40})
        self.assertEqual((status, state["device"]["brightness"]), (200, 40))
```

`self.stack.mock` gives access to the mock sources (`broken`, `slow`, `replaced`, `requests()`),
`self.stack.data_dir` to the data of the service (`etc/`, `data/`, `card/`, `run/`), `stored_settings()`
and `stored_secrets()` to what it wrote. A new source of a plugin needs an answer in
`mock_sources.py` and its variable in `MockSources.environment()`. Most tests of the service need no
running service at all: they build the part they test with a temporary directory.

A script of the device (`tests/system/test_<script>.py`):

```python
from tests.system.shell_case import ShellCase


class MountTest(ShellCase):
    def test_card(self) -> None:
        script = self.device_script("aludra-mount-card", **{"/proc/uptime": "uptime"})
        result = self.run_script(script)
        self.check(
            "the card is mounted read-only", "mount -o ro" in "\n".join(self.recorded()), result
        )
```

Rules of thumb:

- Wait for a condition, not for a duration (`wait_until()`, a polled `check()` in the browser tests,
  `steady()` there when everything that was going to happen has to have happened. In the tests of
  the display `made()`, `arranged()` and `rested()` of `FrameTestCase.qml`). A fixed sleep
  is only right when the test has to show that something does *not* happen.
- A press of the browser tests reaches the browser as one message (`tapXY`, `clickXY`), so it is
  as short on a busy machine as on an idle one. A test that counts requests of one moment makes
  the moment long (`page.timing({ saveDelay: ... })`). Before it reads or changes what an action
  of the page left behind, it waits until the page has shown the answer.
- No fixed ports or paths. Ask `lib` for them.
- A test leaves nothing behind: use `temp_dir(self)` or the data directory of the stack.
- Every fixed bug gets a test that fails without the fix (CONTRIBUTING.md).
- A test of a script runs it (or the part it tests) and checks what it did, not its text. Where only
  the text can show something (a word that must stand nowhere, a file only GitHub reads), the
  check is `check_text(..., why=...)`: it says that it reads text, and why.

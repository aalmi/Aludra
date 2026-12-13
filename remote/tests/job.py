"""Runs one test file of the remote page as a job of the runner.

Usage: python -m remote.tests.job <file in remote/tests> [variant]

Starts mock sources, the service in test mode and a headless Chrome, hands their
addresses to the Node script through ALUDRA_TEST_* variables and removes everything afterwards.
The service also knows the test plugins of the display (display/tests/plugins: `every` with
a setting of every type, `abroad` for another country, `broken` without a description,
`declared` with everything the user can allow, a revealed secret and licences, `faraway` for
another part of the world, `suggesting` with a search that suggests before anything is typed,
`feeding` with own feeds that are checked before they are stored), linked in as plugins of the
user.

A test file may ask for more in its header:
    // photos: 2000                      that many photos in the device before the start
    // environment: ALUDRA_UPLOAD_MAX=1048576  variables for the service
    // language: ask                     the frame asks for its language (a first start).
                                         Otherwise the language counts as chosen
    // country: ask                      the frame asks for its country (a first start).
                                         Otherwise the country counts as chosen
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from service.frame_service import settings_format
from tests.lib import fixtures
from tests.lib.chrome import REMOTE_ADDRESS, REMOTE_NAME, Chrome
from tests.lib.paths import REPO
from tests.lib.stack import TIME_ZONE, ServiceStack

TESTS = REPO / "remote/tests"
TEST_PLUGINS = REPO / "display/tests/plugins"
SHARED_PLUGINS = ("every", "abroad", "broken", "declared", "faraway", "suggesting", "feeding")
PHOTOS = re.compile(r"^// photos: (\d+)$", re.MULTILINE)
ENVIRONMENT = re.compile(r"^// environment: (.+)$", re.MULTILINE)
ASK_LANGUAGE = re.compile(r"^// language: ask$", re.MULTILINE)
ASK_COUNTRY = re.compile(r"^// country: ask$", re.MULTILINE)
# The language counts as chosen: no question about it stands in front of the page.
LANGUAGE_CHOSEN = {"language_decided": True}
SMALL_PHOTO = (320, 240)


def _add_photos(data_dir: Path, count: int) -> None:
    """Put `count` small photos with their thumbnails into the device, as uploads leave them."""
    photos, thumbnails = data_dir / "data/photos", data_dir / "data/thumbs"
    photos.mkdir(parents=True)
    thumbnails.mkdir(parents=True)
    original = data_dir / "small.jpg"
    fixtures.write_jpeg(original, *SMALL_PHOTO, seed=11)
    for number in range(count):
        name = f"20260101-120000-{number:04d}-photo.jpg"
        shutil.copyfile(original, photos / name)
        os.link(photos / name, thumbnails / name)


def _ask_for_country(data_dir: Path) -> None:
    """Write the settings in the format of the service, so that it keeps the country undecided.

    In an older format the service takes a device that was set up as having chosen its country.
    """
    path = data_dir / fixtures.CONFIGURATION / "settings.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["format"] = settings_format.FORMAT
    document["core"]["country_decided"] = False
    path.write_text(json.dumps(document), encoding="utf-8")


def _prepare(data_dir: Path, photos: int, ask_country: bool) -> None:
    if ask_country:
        _ask_for_country(data_dir)
    plugins = data_dir / "data/plugins"
    plugins.mkdir(parents=True)
    for name in SHARED_PLUGINS:
        (plugins / name).symlink_to(TEST_PLUGINS / name, target_is_directory=True)
    if photos:
        _add_photos(data_dir, photos)


def _service_environment(header: str) -> dict[str, str]:
    environment: dict[str, str] = {}
    for line in ENVIRONMENT.findall(header):
        name, _, value = line.partition("=")
        environment[name.strip()] = value.strip()
    return environment


def service_for(script: Path) -> ServiceStack:
    """Start mock sources and the service the way the header of a test file asks for."""
    header = script.read_text(encoding="utf-8")
    wanted = PHOTOS.search(header)
    photos = int(wanted.group(1)) if wanted else 0
    return ServiceStack(
        settings=None if ASK_LANGUAGE.search(header) else LANGUAGE_CHOSEN,
        environment=_service_environment(header),
        prepare=lambda data_dir: _prepare(data_dir, photos, bool(ASK_COUNTRY.search(header))),
    )


def test_environment(stack: ServiceStack, variant: str, browser: dict[str, str]) -> dict[str, str]:
    """Return the ALUDRA_TEST_* variables of a test file. `browser` adds those of its driver."""
    scratch = stack.data_dir / "scratch"
    scratch.mkdir(exist_ok=True)
    return {
        **os.environ,
        "TZ": TIME_ZONE,
        "ALUDRA_TEST_PORT": str(stack.port),
        "ALUDRA_TEST_DATA": str(stack.data_dir),
        "ALUDRA_TEST_PHOTOS": str(fixtures.photo_cache()),
        "ALUDRA_TEST_SCRATCH": str(scratch),
        "ALUDRA_TEST_VARIANT": variant,
        "ALUDRA_TEST_REMOTE_NAME": REMOTE_NAME,
        "ALUDRA_TEST_REMOTE_ADDRESS": REMOTE_ADDRESS,
        "ALUDRA_TEST_SERVICE_PID": str(stack.process.pid if stack.process else 0),
        **stack.browser_environment(),
        **browser,
    }


def service_failures(stack: ServiceStack) -> bool:
    """Print what the service did wrong besides the test: reaching out, an unexpected error."""
    blocked = stack.blocked_requests()
    log = stack.log()
    if blocked:
        print("FAIL the service tried to reach the internet:", *blocked, sep="\n  ")
    if "Traceback" in log:
        print("FAIL the service reported an unexpected error:\n" + log)
    return bool(blocked) or "Traceback" in log


def node_program() -> str:
    """Return the path of Node.js, or stop with what to install."""
    node = shutil.which("node")
    if node is None:
        raise fixtures.MissingToolError("Node.js 22 or newer is needed for the browser tests.")
    return node


def main() -> int:
    """Run the Node script and return its exit status."""
    script = TESTS / sys.argv[1]
    variant = "".join(sys.argv[2:3])
    node = node_program()
    with service_for(script) as stack, Chrome() as chrome:
        environment = test_environment(stack, variant, {"ALUDRA_TEST_CDP_PORT": str(chrome.port)})
        status = subprocess.run([node, str(script)], cwd=REPO, env=environment, check=False)
        failed = service_failures(stack)
    return 1 if failed else status.returncode


if __name__ == "__main__":
    sys.exit(main())

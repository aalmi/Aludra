"""Takes pictures of the settings page the page for phone and computer generates for a plugin.

Usage (from the project directory): python3 -m remote.tools.plugin_shots <id> --out DIR

The step "remote page" of `./check-plugin <id>`. Starts a headless Chrome and the service
in test mode (mock sources, nothing is fetched from the internet), switches the plugin on and
lets plugin_shots.mjs open its page at 390 x 844 and at 1280 x 800. In DIR it leaves
`phone-remote-plugin-<id>-settings.png` and `desktop-remote-plugin-<id>-settings.png`, and for a
plugin with a `date` or a `list` setting `…-date.png` (the page of the day) and `…-entry.png`
(the page of a new entry).
The page is generated from the description of the plugin alone, as on the tablet.
Needs what the browser tests need (tests/README.md). Exits with
status 2 if Node.js or Chrome is missing.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from tests.lib import fixtures
from tests.lib.chrome import REMOTE_ADDRESS, REMOTE_NAME, Chrome, find_chrome
from tests.lib.paths import REPO
from tests.lib.stack import TIME_ZONE, ServiceStack

EXIT_MISSING_TOOL = 2
SCRIPT = REPO / "remote/tools/plugin_shots.mjs"
# The language counts as chosen: no question about it stands in front of the page.
LANGUAGE_CHOSEN = {"language_decided": True}


def take(identifier: str, out: Path, node: str) -> int:
    """Run service, browser and the Node script. Return the exit status of the script."""
    with Chrome() as chrome, ServiceStack(LANGUAGE_CHOSEN, wait_for_sources=False) as stack:
        handed = {
            **os.environ,
            "TZ": TIME_ZONE,
            "ALUDRA_TEST_PORT": str(stack.port),
            "ALUDRA_TEST_CDP_PORT": str(chrome.port),
            "ALUDRA_TEST_DATA": str(stack.data_dir),
            "ALUDRA_TEST_PHOTOS": str(fixtures.photo_cache()),
            "ALUDRA_TEST_SCRATCH": str(stack.data_dir),
            "ALUDRA_TEST_REMOTE_NAME": REMOTE_NAME,
            "ALUDRA_TEST_REMOTE_ADDRESS": REMOTE_ADDRESS,
            "SHOTS_OUT": str(out.resolve()),
            "SHOTS_PLUGIN": identifier,
            **stack.browser_environment(),
        }
        return subprocess.run([node, str(SCRIPT)], cwd=REPO, env=handed, check=False).returncode


def main() -> int:
    """Take the two pictures of one plugin."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("id", help="name of the folder in plugins/")
    parser.add_argument("--out", type=Path, required=True, help="directory for the pictures")
    options = parser.parse_args()
    node = shutil.which("node")
    try:
        find_chrome()
        fixtures.image_converter()
    except fixtures.MissingToolError as error:
        print(f"not taken: {error}")
        return EXIT_MISSING_TOOL
    if node is None:
        print("not taken: Node.js 22 or newer is needed.")
        return EXIT_MISSING_TOOL
    options.out.mkdir(parents=True, exist_ok=True)
    return take(options.id, options.out, node)


if __name__ == "__main__":
    sys.exit(main())

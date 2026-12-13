"""The service of the photo frame: photos, plugins, settings, system and the API for the surfaces.

Start it with `python3 -m frame_service`. The parts and their borders are described in
docs/architecture.md, `app` wires them together.
"""

from __future__ import annotations

import sys
from pathlib import Path

# The kit for data parts is a package of its own (`frame_kit`), importable without the
# service. What both share (the identity of their requests) the service takes from there,
# under the same name a data part uses, so the module exists once.
KIT = str(Path(__file__).resolve().parent / "kit")
# The same holds for the parts of the starter of data parts (`frame_runner`): the broker of
# the service and the guard in the data part speak through `frame_runner.wire`.
RUNNER_PARTS = str(Path(__file__).resolve().parent / "runner")
for _directory in (KIT, RUNNER_PARTS):
    if _directory not in sys.path:
        sys.path.append(_directory)

API_VERSION = 2
PLUGIN_API_VERSION = 1

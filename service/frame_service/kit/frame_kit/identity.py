"""How the frame names itself to the sources it asks: the one place for it.

Every request of a data part (`frame_kit.net`) and of the service carries this identity as
its `User-Agent`. It says honestly what program is asking and where its makers can be
reached, so that an operator with a problem can ask instead of blocking
(docs/data-sources.md). A plugin cannot choose another one.
"""

from __future__ import annotations

# The project's name.
PROJECT = "Aludra"
# Scheme year.month.number.
VERSION = "2026.11.0"
# The address of the project (docs/data-sources.md): the contact of the project, never
# of the person who owns a frame. This is its one place. The website takes it from here
# (website/tools/build.py) and NOTICE names it. A copy without an address of its own sets a
# placeholder that cannot be mistaken for a real one (`.invalid`, RFC 2606), and
# `./check --release` fails while it is (tests/static/release.py).
PROJECT_URL = "https://github.com/aalmi/Aludra"
# The ending of an address that is none (RFC 2606): such a placeholder.
NO_ADDRESS = ".invalid"


def user_agent() -> str:
    """Return the identity for requests: project, version and the address of the project.

    While the address is still the placeholder, project and version stand alone: an address
    nobody can open tells the operator of a source nothing and only looks like a mistake.
    """
    if PROJECT_URL.endswith(NO_ADDRESS):
        return f"{PROJECT}/{VERSION}"
    return f"{PROJECT}/{VERSION} (+{PROJECT_URL})"

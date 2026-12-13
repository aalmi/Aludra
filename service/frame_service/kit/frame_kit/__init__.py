"""The kit for data parts of plugins: what every `source.py` would otherwise solve again.

The starter of the data parts (`plugin_runner.py`) makes this package importable, and only
this one. A data part needs nothing but the standard library and the kit. The kit belongs to
the plugin interface (`api` in plugin.json, docs/plugins.md): within a version it is only
added to. It is self-contained and uses the standard library only.

    from frame_kit import astro, net

`net` asks sources, `astro` calculates sun and moon, `inputs` checks the place and the age of
what was fetched, `qr` makes a QR code from bytes, `identity` is how every request names the
frame. `hosts` reads the entries
of `network` and `timed` keeps the time limit of a request. `net` is the way to both.
"""

from __future__ import annotations

# The version of the plugin interface this kit belongs to.
API = 1

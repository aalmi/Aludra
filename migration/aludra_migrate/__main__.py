"""Start the migration as `python3 -m aludra_migrate <step>` (the bundle has it as one zip)."""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())

"""Allow ``python -m bib_curator <subcommand> ...`` (same as the ``bib-curator`` script)."""

from __future__ import annotations

import sys

from .cli import main

if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

"""The ``bib-curator`` command line: one subparser per subcommand.

Each module in :mod:`bib_curator.commands` listed in :data:`COMMANDS` exposes
``add_parser(subparsers)`` (which registers the subcommand and sets
``func=run`` on it) and ``run(args) -> int``. Adding a subcommand means
adding a module and one line here.
"""

from __future__ import annotations

import argparse
import sys

from . import BibCuratorError, __version__
from .commands import (
    abstracts,
    add,
    cite_order,
    config_cmd,
    find,
    guard,
    key_names,
    keys,
    prune,
    references,
    review,
    verify,
    verify_links,
    verify_metadata,
)

COMMANDS = (prune, cite_order, verify_links, verify_metadata, key_names, guard, verify, abstracts, find, add, keys, config_cmd, references, review)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bib-curator",
        description=(
            "Curate the bibliography of a LaTeX manuscript: find, add, verify, "
            "enrich, and prune BibTeX entries."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="<subcommand>")
    for module in COMMANDS:
        module.add_parser(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        return 2
    try:
        return int(args.func(args) or 0)
    except BibCuratorError as exc:
        print(f"bib-curator: error: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        where = f": {exc.filename}" if getattr(exc, "filename", None) else ""
        print(f"bib-curator: error: {exc.strerror or exc}{where}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("bib-curator: interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

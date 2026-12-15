"""``verify``: run the enabled checks on every manuscript of the project.

The checks come from ``checks`` in ``.bib-curator.json`` (default: all of
``verify-links``, ``verify-metadata``, ``key-names``, ``cite-order`` and
``guard``, in that order); ``--only`` narrows them for one run. The
manuscripts are those of ``manuscripts`` in the configuration, or the
``.tex`` and ``.bib`` given on the command line. Prints one section per
check and exits with 1 if any check failed.
"""

from __future__ import annotations

import argparse
import os
import sys

from .. import BibCuratorError
from ..config import KNOWN_CHECKS
from . import _common, cite_order, guard, key_names, verify_links, verify_metadata

HELP = "run every enabled check (see 'checks' in .bib-curator.json)"


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "verify", help=HELP, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _common.add_files(parser)
    _common.add_timeout(parser)
    parser.add_argument("--only", nargs="+", choices=KNOWN_CHECKS, metavar="CHECK",
                        help=f"run only these checks ({', '.join(KNOWN_CHECKS)})")
    parser.add_argument("--ref", help="git ref for guard")
    parser.set_defaults(func=run)
    return parser


def run_check(name: str, manuscript, config, args) -> int:
    timeout = _common.timeout(args, config)
    if name == "verify-links":
        return verify_links.check(manuscript.tex, manuscript.bib, timeout)
    if name == "verify-metadata":
        return verify_metadata.check(manuscript.tex, manuscript.bib, timeout)
    if name == "key-names":
        return key_names.check(manuscript.bib, config.key_pattern)
    if name == "cite-order":
        return cite_order.check(manuscript.tex, manuscript.bib)
    if name == "guard":
        return guard.check(manuscript.bib, getattr(args, "ref", None), config.guard_ref)
    raise ValueError(name)


def _shown(path) -> str:
    """``path`` relative to the working directory when it is below it.

    The configuration resolves manuscripts to absolute paths, which made the
    section headers unreadable on a real project (review fix-1).
    """
    if not path:
        return ""
    rel = os.path.relpath(path)
    return str(path) if rel.startswith("..") else rel


def run(args) -> int:
    config = _common.load(args)
    checks = list(args.only or config.checks or KNOWN_CHECKS)
    checks = [c for c in KNOWN_CHECKS if c in checks]
    failed = []
    for manuscript in _common.manuscripts(args, config):
        for name in checks:
            print(f"== {name}: {_shown(manuscript.tex)} {_shown(manuscript.bib)} ==".replace("  ", " "))
            sys.stdout.flush()
            try:
                code = run_check(name, manuscript, config, args)
            except (BibCuratorError, OSError) as exc:
                print(f"error: {exc}")
                code = 1
            if code:
                failed.append(f"{name} ({_shown(manuscript.bib)})")
            print()
    if failed:
        print(f"FAILED: {', '.join(failed)}")
        return 1
    print(f"all checks passed: {', '.join(checks)}")
    return 0

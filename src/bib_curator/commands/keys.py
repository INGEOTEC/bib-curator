"""``keys``: manage the API keys and contact address of the current user.

Values are read from the environment variable of each name first, then from
the user's credentials file (``bib-curator keys path`` shows where it is).
``keys set NAME`` reads the value from standard input, never from the command
line, so it does not end up in shell history or in an agent's transcript::

    bib-curator keys set OPENALEX_API_KEY          # hidden prompt
    printf %s "$VALUE" | bib-curator keys set S2_API_KEY

Keys never go in ``.bib-curator.json`` or anywhere inside a project.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from .. import UsageError
from .. import credentials

HELP = "manage API keys and the contact e-mail (stored outside any project)"


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "keys",
        help=HELP,
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    actions = parser.add_subparsers(dest="keys_action", metavar="<action>")
    names = ", ".join(credentials.KNOWN_NAMES)

    p_set = actions.add_parser(
        "set", help="store a value read from standard input (hidden prompt on a terminal)"
    )
    p_set.add_argument("name", metavar="NAME", help=f"one of: {names}")
    p_set.set_defaults(func=run_set)

    p_list = actions.add_parser("list", help="show every known name, where it comes from, and its masked value")
    p_list.set_defaults(func=run_list)

    p_unset = actions.add_parser("unset", help="remove a value from the credentials file")
    p_unset.add_argument("name", metavar="NAME", help=f"one of: {names}")
    p_unset.set_defaults(func=run_unset)

    p_path = actions.add_parser("path", help="print the path of the credentials file")
    p_path.set_defaults(func=run_path)

    parser.set_defaults(func=lambda args: _usage(parser))
    return parser


def _usage(parser) -> int:
    parser.print_help(sys.stderr)
    return 2


def read_value(name: str, stdin=None) -> str:
    """The value for ``name`` from standard input: a hidden prompt on a terminal."""
    stdin = sys.stdin if stdin is None else stdin
    if stdin.isatty():
        value = getpass.getpass(f"{name}: ")
    else:
        value = stdin.read()
    return value.strip()


def run_set(args) -> int:
    name = credentials.check_name(args.name)
    value = read_value(name)
    if not value:
        raise UsageError(f"no value read from standard input for {name}; nothing stored")
    path = credentials.set_value(name, value)
    print(f"{name} stored in {path}")
    if os.environ.get(name):
        print(
            f"note: the environment variable {name} is set and takes precedence over the file",
            file=sys.stderr,
        )
    return 0


def run_list(args) -> int:
    file_values = credentials.read_file()
    rows = []
    for name, description in credentials.KNOWN_NAMES.items():
        value, source = credentials.lookup(name, file_values)
        rows.append((name, source, credentials.mask(name, value) or "-", description))
    width_name = max(len(r[0]) for r in rows)
    width_source = max(len("source"), *(len(r[1]) for r in rows))
    width_value = max(len("value"), *(len(r[2]) for r in rows))
    print(f"{'name':<{width_name}}  {'source':<{width_source}}  {'value':<{width_value}}  unlocks")
    for name, source, shown, description in rows:
        print(f"{name:<{width_name}}  {source:<{width_source}}  {shown:<{width_value}}  {description}")
    print(f"credentials file: {credentials.credentials_path()}")
    return 0


def run_unset(args) -> int:
    name = credentials.check_name(args.name)
    path = credentials.credentials_path()
    if credentials.unset_value(name, path):
        print(f"{name} removed from {path}")
    else:
        print(f"{name} was not in {path}")
    if os.environ.get(name):
        print(f"note: the environment variable {name} is still set", file=sys.stderr)
    return 0


def run_path(args) -> int:
    print(credentials.credentials_path())
    return 0

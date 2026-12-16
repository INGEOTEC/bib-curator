"""``config``: the script half of ``/bib-curator:init``.

Actions:

- ``detect``: print a JSON proposal of ``.bib-curator.json`` for the project
  (manuscripts, unresolved references, unreferenced .bib files, guard_ref, checks);
- ``current``: the fields the existing file contains (``{}`` without one), without
  the obsolete ones (``key_pattern``, the ``key-names`` check);
- ``write --values-file FILE``: merge the JSON object in FILE over the file
  (``null`` removes a field; fields not given stay as they are), validated and
  written atomically; prints one line per change (obsolete entries are removed);
- ``check``: exit 0 when the file is valid and its manuscripts' files exist,
  exit 2 with a message otherwise;
- ``show``: the effective configuration, defaults included;
- ``exclude PATH``: add PATH to ``.git/info/exclude``;
- ``tracking PATH``: print ``versioned``, ``ignored`` or ``untracked``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .. import config as cfg
from ..config import KNOWN_CHECKS, ConfigError

HELP = "detect, write and check the project's .bib-curator.json (what /bib-curator:init uses)"


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "config", help=HELP, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    actions = parser.add_subparsers(dest="action", metavar="<action>")
    for name, text in (
        ("detect", "print a JSON proposal of the configuration for this project"),
        ("current", "print the fields the existing .bib-curator.json contains"),
        ("check", "exit 0 when the project is configured and its files exist; exit 2 otherwise"),
        ("show", "print the effective configuration, defaults included"),
    ):
        actions.add_parser(name, help=text).set_defaults(func=run)
    write = actions.add_parser("write", help="merge a JSON values file over .bib-curator.json")
    write.add_argument("--values-file", required=True, metavar="FILE",
                       help="JSON object of the fields to set (null removes a field)")
    write.set_defaults(func=run)
    for name, text in (("exclude", "add PATH to .git/info/exclude"),
                       ("tracking", "print versioned, ignored or untracked for PATH")):
        sub = actions.add_parser(name, help=text)
        sub.add_argument("path", metavar="PATH")
        sub.set_defaults(func=run)
    parser.set_defaults(func=run)
    return parser


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _show() -> dict:
    loaded = cfg.load_config()
    return {
        "file": str(loaded.path) if loaded.path else None,
        "manuscripts": [{"tex": _relative(m.tex, loaded.root), "bib": _relative(m.bib, loaded.root)}
                        for m in loaded.manuscripts],
        "checks": list(loaded.checks if loaded.checks is not None else KNOWN_CHECKS),
        "guard_ref": loaded.guard_ref,
        "sources": list(loaded.sources) if loaded.sources is not None else None,
        "timeout": loaded.timeout,
    }


def _read_values(name: str):
    try:
        text = Path(name).read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read {name}: {exc.strerror or exc}") from None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{name}: invalid JSON: {exc}") from None


def run(args) -> int:
    action = getattr(args, "action", None)
    if action is None:
        print("bib-curator config: choose an action: detect, current, write, check, show, exclude, tracking",
              file=sys.stderr)
        return 2
    here = Path(os.getcwd()).resolve()
    if action in ("show", "check", "current"):
        found = cfg.find_config(here)
        if found is not None:
            cfg.warn_obsolete(cfg.load_config(found))
    if action == "detect":
        print(json.dumps(cfg.detect(cfg.project_root(here)), indent=2, ensure_ascii=False))
    elif action == "current":
        print(json.dumps(cfg.current(here), indent=2, ensure_ascii=False))
    elif action == "show":
        print(json.dumps(_show(), indent=2, ensure_ascii=False))
    elif action == "check":
        print(f"ok: {cfg.check(here)}")
    elif action == "write":
        target = cfg.find_config(here) or here / cfg.CONFIG_FILENAME
        for line in cfg.write_values(target, _read_values(args.values_file)):
            print(line)
    elif action == "exclude":
        print(cfg.exclude(args.path, cfg.project_root(here)))
    elif action == "tracking":
        print(cfg.tracking(args.path, cfg.project_root(here)))
    return 0

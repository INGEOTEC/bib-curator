"""Helpers shared by the check subcommands: which files to check, timeout."""

from __future__ import annotations

from pathlib import Path

from .. import UsageError
from ..config import Config, Manuscript, load_config, warn_obsolete


NOT_CONFIGURED = (
    "bib-curator is not configured for this project: run /bib-curator:init in your agent, "
    "or 'bib-curator config detect' to see what it would propose "
    "(or pass the .tex and .bib explicitly)"
)


def add_files(parser, tex: bool = True) -> None:
    """Optional positional ``[tex_file] bib_file``; without them, the manuscripts
    of ``.bib-curator.json`` are used. ``tex_file`` may be a ``.tex`` or a
    Pandoc/Quarto document (``.qmd``, ``.md``, ``.markdown``, ``.Rmd``)."""
    if tex:
        parser.add_argument("tex_file", nargs="?", help=".tex, .qmd/.md or _quarto.yml with the citations "
                            "(default: every manuscript of .bib-curator.json)")
    parser.add_argument("bib_file", nargs="?", help=".bib file with the entries")


def add_timeout(parser) -> None:
    parser.add_argument("--timeout", type=float, default=None,
                        help="seconds per request (default: 'timeout' of .bib-curator.json, else 20)")


def load(args) -> Config:
    config = load_config()
    warn_obsolete(config)
    return config


def manuscripts(args, config: Config, tex: bool = True) -> list[Manuscript]:
    """The files to check: the command line's, else the configuration's."""
    tex_file = getattr(args, "tex_file", None) if tex else None
    bib_file = getattr(args, "bib_file", None)
    if tex and tex_file and not bib_file:
        raise UsageError("give both the .tex and the .bib, or neither (to use .bib-curator.json)")
    if bib_file:
        return [Manuscript(tex=Path(tex_file) if tex_file else None, bib=Path(bib_file))]
    if not config.manuscripts:
        raise UsageError(NOT_CONFIGURED)
    return list(config.manuscripts)


def timeout(args, config: Config) -> float:
    value = getattr(args, "timeout", None)
    return float(value) if value is not None else config.timeout

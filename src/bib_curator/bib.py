"""The bibliography core: the only module that parses BibTeX.

Ported from ``extract_bibliography.py`` (INGEOTEC/LegalIA-overleaf,
``scripts/`` at d4e955b). Every subcommand reads and writes ``.bib`` files
through :func:`load_bibliography` and :func:`write_bibliography`, and finds
the cited keys of a ``.tex`` through :func:`extract_cited_keys` and
:func:`extract_cited_keys_in_order`.
"""

from __future__ import annotations

import re
from typing import Iterator, NamedTuple

import bibtexparser
from bibtexparser.bibdatabase import BibDatabase
from bibtexparser.bparser import BibTexParser
from bibtexparser.bwriter import BibTexWriter

# Any natbib/biblatex citation command: \cite, \citep, \Citet*, \parencite,
# \textcite, \autocite, \footcite, \nocite, ... with optional arguments such
# as \citep[see][p. 3]{key}.
CITE_COMMAND_RE = re.compile(
    r"\\[A-Za-z]*[Cc]ite[A-Za-z]*\*?"  # \cite, \citep, \Citet*, \parencite, ...
    r"(?:\[[^\]\[]*\])*"  # optional arguments [pre][post]
    r"\{([^}]*)\}"
)

# Only \citep and \citet (and their starred forms): the commands whose
# multi-key lists must be in chronological order in author-year styles.
PARENTHETICAL_CITE_RE = re.compile(r"\\cite[pt]\*?(?:\[[^\]]*\])*\{([^}]*)\}")

_YEAR_RE = re.compile(r"\s*[{\"]?(\d{4})")


def _read_text(path) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def cited_keys_in_text(text: str) -> list[str]:
    """Keys cited in LaTeX source, without repetition, in order of first citation."""
    keys: dict[str, None] = {}
    for match in CITE_COMMAND_RE.finditer(text):
        for key in match.group(1).split(","):
            key = key.strip()
            if key and key != "*":
                keys.setdefault(key, None)
    return list(keys)


def extract_cited_keys_in_order(tex_path) -> list[str]:
    """Keys cited in a ``.tex`` file, without repetition, in order of first citation."""
    return cited_keys_in_text(_read_text(tex_path))


def extract_cited_keys(tex_path) -> set[str]:
    """The set of keys cited in a ``.tex`` file."""
    return set(extract_cited_keys_in_order(tex_path))


class Citation(NamedTuple):
    """One ``\\citep``/``\\citet`` command: its line (1-based) and its keys."""

    line: int
    keys: list[str]


def parenthetical_citations(text: str) -> Iterator[Citation]:
    """Every ``\\citep``/``\\citet`` in LaTeX source, with its line and keys."""
    for match in PARENTHETICAL_CITE_RE.finditer(text):
        keys = [k.strip() for k in match.group(1).split(",") if k.strip()]
        line = text.count("\n", 0, match.start()) + 1
        yield Citation(line, keys)


def load_bibliography(bib_path) -> BibDatabase:
    """Read a ``.bib`` with the parser settings every subcommand shares.

    ``common_strings=True`` (month macros), and non-standard entry types are
    kept rather than dropped.
    """
    parser = BibTexParser(common_strings=True)
    parser.ignore_nonstandard_types = False
    with open(bib_path, encoding="utf-8") as f:
        return bibtexparser.load(f, parser=parser)


def dumps_bibliography(bib_database: BibDatabase) -> str:
    """Serialise a database: 2-space indent, entries in their current order."""
    writer = BibTexWriter()
    writer.indent = "  "
    writer.order_entries_by = None
    return bibtexparser.dumps(bib_database, writer)


def write_bibliography(bib_database: BibDatabase, output_path) -> None:
    """Write a database to ``output_path`` (see :func:`dumps_bibliography`)."""
    text = dumps_bibliography(bib_database)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(text)


def filter_bibliography(bib_path, cited_keys):
    """Keep only the cited entries of a ``.bib``.

    If ``cited_keys`` is a list, the output follows its order; otherwise (a
    set) it follows the order of the ``.bib``. Returns ``(database, missing)``
    where ``missing`` is the set of cited keys not found in the ``.bib``.
    """
    bib_database = load_bibliography(bib_path)

    if isinstance(cited_keys, list):
        by_key = bib_database.entries_dict
        used = [by_key[key] for key in cited_keys if key in by_key]
    else:
        used = [entry for entry in bib_database.entries if entry["ID"] in cited_keys]
    missing = set(cited_keys) - {entry["ID"] for entry in used}

    filtered = BibDatabase()
    filtered.entries = used
    return filtered, missing


def year_of(entry: dict) -> int:
    """The year of an entry as an integer, or 0 when it has none.

    Like the original ``check_cite_order.py``, only a year field that starts
    with four digits counts (``2015``, ``{2015}``, ``2015a``).
    """
    match = _YEAR_RE.match(str(entry.get("year", "")))
    return int(match.group(1)) if match else 0


def years_by_key(bib_path) -> dict[str, int]:
    """``{key: year}`` for every entry of a ``.bib`` (0 when it has no year)."""
    return {entry["ID"]: year_of(entry) for entry in load_bibliography(bib_path).entries}

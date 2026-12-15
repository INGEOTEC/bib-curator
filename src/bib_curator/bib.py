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
#
# natbib's \setcitestyle{authoryear,round,...} and \citestyle{...} also match
# the pattern but take style options, not keys; they are excluded (a review
# fix found on a real manuscript after the fact, review fix-1: the original
# script read "authoryear", "round", ... as cited keys).
CITE_COMMAND_RE = re.compile(
    r"\\(?!(?:set)?citestyle\b)"  # not \setcitestyle / \citestyle
    r"[A-Za-z]*[Cc]ite[A-Za-z]*\*?"  # \cite, \citep, \Citet*, \parencite, ...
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


def loads_bibliography(text: str) -> BibDatabase:
    """Parse BibTeX source (e.g. a ``.bib`` at a git ref) like :func:`load_bibliography`."""
    parser = BibTexParser(common_strings=True)
    parser.ignore_nonstandard_types = False
    return bibtexparser.loads(text, parser=parser)


def clean_field(value) -> str:
    """A ``doi``/``url``/``eprint`` value without LaTeX markup (``\\_``, braces)."""
    return str(value or "").replace("\\_", "_").replace("{", "").replace("}", "").strip()


def split_authors(field: str | None) -> list[str]:
    """The names of a BibTeX ``author`` field, split on ``and`` outside braces."""
    if not field:
        return []
    names, depth, current = [], 0, []
    tokens = re.split(r"(\s+and\s+|[{}])", " ".join(str(field).split()))
    for token in tokens:
        if token == "{":
            depth += 1
        elif token == "}":
            depth -= 1
        elif depth == 0 and re.fullmatch(r"\s+and\s+", token or ""):
            names.append("".join(current).strip())
            current = []
            continue
        current.append(token)
    names.append("".join(current).strip())
    return [n for n in names if n]


def family_name(name: str) -> str:
    """The family name (``von`` part included) of one BibTeX name, as written."""
    from bibtexparser.customization import splitname

    try:
        parts = splitname(name, strict_mode=False)
    except Exception:  # noqa: BLE001 - malformed names fall back to the last word
        return name.split(",")[0].split()[-1] if name.split() else name
    family = " ".join(parts.get("von", []) + parts.get("last", []))
    if family.startswith("{") and family.endswith("}") and family.count("{") == 1:
        family = family[1:-1]
    return family


def bibtex_name(name: str) -> str:
    """``Given Family`` (as arXiv writes names) as ``von Family, Jr, Given``."""
    from bibtexparser.customization import splitname

    if "," in name:
        return name.strip()
    try:
        parts = splitname(name, strict_mode=False)
    except Exception:  # noqa: BLE001
        return name.strip()
    family = " ".join(parts.get("von", []) + parts.get("last", []))
    given = " ".join(parts.get("first", []))
    jr = " ".join(parts.get("jr", []))
    return ", ".join(p for p in (family, jr, given) if p)


def family_names(entry: dict) -> list[str]:
    """Family names of the authors of an entry, in order (``others`` kept as is)."""
    return [family_name(name) for name in split_authors(entry.get("author"))]


_ARXIV_ID = r"(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})"
_ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/" + _ARXIV_ID, re.IGNORECASE)
_ARXIV_DOI_RE = re.compile(r"^10\.48550/arxiv\." + _ARXIV_ID + "$", re.IGNORECASE)
_ARXIV_BARE_RE = re.compile(r"^(?:arxiv:)?" + _ARXIV_ID + r"(?:v\d+)?$", re.IGNORECASE)


def doi_of(entry: dict) -> str:
    """The entry's DOI without markup or a ``https://doi.org/`` prefix, or ``""``."""
    doi = clean_field(entry.get("doi"))
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", doi, flags=re.IGNORECASE)


def arxiv_id_of(entry: dict) -> str:
    """The arXiv id of an entry (from ``eprint``, an arXiv ``url``, or a
    ``10.48550/arXiv.*`` DOI), without version, or ``""``."""
    eprint = clean_field(entry.get("eprint"))
    if eprint:
        prefix = clean_field(entry.get("archiveprefix") or entry.get("eprinttype") or "arxiv").lower()
        match = _ARXIV_BARE_RE.match(eprint)
        if match and prefix == "arxiv":
            return match.group(1)
    match = _ARXIV_DOI_RE.match(doi_of(entry))
    if match:
        return match.group(1)
    match = _ARXIV_URL_RE.search(clean_field(entry.get("url")))
    if match:
        return match.group(1)
    return ""


def format_entry(entry: dict) -> str:
    """One entry in BibTeX, formatted like :func:`write_bibliography`."""
    database = BibDatabase()
    database.entries = [entry]
    return dumps_bibliography(database)


def append_entries(bib_path, blocks: list[tuple[str, dict]]) -> None:
    """Append ``(comment, entry)`` blocks at the end of a ``.bib`` without
    touching anything already in it. Each comment becomes a ``% `` line just
    above its entry."""
    try:
        with open(bib_path, encoding="utf-8") as f:
            existing = f.read()
    except FileNotFoundError:
        existing = ""
    parts = []
    if existing and not existing.endswith("\n"):
        parts.append("\n")
    for comment, entry in blocks:
        if existing or parts:
            parts.append("\n")
        parts.append(f"% {comment}\n")
        parts.append(format_entry(entry).strip("\n") + "\n")
    with open(bib_path, "a", encoding="utf-8") as f:
        f.write("".join(parts))

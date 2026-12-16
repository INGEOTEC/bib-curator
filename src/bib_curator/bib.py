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
import yaml
from bibtexparser.bibdatabase import BibDatabase
from bibtexparser.bparser import BibTexParser
from bibtexparser.bwriter import BibTexWriter

from . import quarto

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


class Citation(NamedTuple):
    """One citation group: its line (1-based) and its keys.

    A ``\\citep``/``\\citet`` command in LaTeX, a ``[@a; @b]`` in Pandoc.
    """

    line: int
    keys: list[str]


class FileCitation(NamedTuple):
    """A :class:`Citation` of a document of a Quarto project: it also says which one."""

    line: int
    keys: list[str]
    file: str


def parenthetical_citations(text: str) -> Iterator[Citation]:
    """Every ``\\citep``/``\\citet`` in LaTeX source, with its line and keys."""
    for match in PARENTHETICAL_CITE_RE.finditer(text):
        keys = [k.strip() for k in match.group(1).split(",") if k.strip()]
        line = text.count("\n", 0, match.start()) + 1
        yield Citation(line, keys)


# ---------------------------------------------------------------------------
# Pandoc / Quarto citations (.qmd, .md, .markdown, .Rmd)
# ---------------------------------------------------------------------------

# The documents read with the Pandoc syntax; any other extension is LaTeX.
PANDOC_SUFFIXES = (".qmd", ".md", ".markdown", ".rmd")

# Quarto's cross-reference prefixes: ``@sec-intro``, ``@fig-plot``, ... are
# references to sections, figures, etc., not citations.
QUARTO_CROSSREF_PREFIXES = frozenset(
    "sec fig tbl eq lst thm lem cor prp cnj def exm exr sol rem alg".split()
)

# Pandoc's citation key: starts with a letter, digit or ``_`` and may have
# internal punctuation ``:.#$%&-+?<>~/`` (never trailing: ``@key.`` is
# ``key``). ``@{key}`` allows anything but braces. An ``@`` preceded by a
# word character (an e-mail) or by a backslash (escaped) is not a citation.
_PANDOC_KEY = r"\w+(?:[:.#$%&+?<>~/\-]\w+)*"
PANDOC_CITE_RE = re.compile(r"(?<![\w\\])@(?:\{([^{}\s][^{}]*)\}|(" + _PANDOC_KEY + "))")

_FENCE_OPEN_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"(?<!`)(`+)(?!`)(?:(?!\n[ \t]*\n).)*?(?<!`)\1(?!`)", re.DOTALL)
_DISPLAY_MATH_RE = re.compile(r"(?<!\\)\$\$.*?(?<!\\)\$\$", re.DOTALL)
# Pandoc's rule for ``$...$``: the opening ``$`` is followed by a non-space,
# the closing one is preceded by a non-space and not followed by a digit
# (so that "costs $5 and $10" is not math).
_INLINE_MATH_RE = re.compile(r"(?<![\\$])\$(?![\s$])(?:(?!\n[ \t]*\n)[^$])*?(?<![\s\\])\$(?![\d$])")
_URL_RE = re.compile(r"https?://[^\s)>\]]+")
_BRACKET_RE = re.compile(r"\[[^\[\]]*\]")
_NOCITE_RE = re.compile(r"^nocite[ \t]*:[ \t]*(.*)$", re.MULTILINE)


def _blank(text: str) -> str:
    """``text`` with everything but line breaks replaced by spaces (same length)."""
    return re.sub(r"[^\r\n]", " ", text)


def _blank_fenced_code(text: str) -> str:
    """``text`` without the fenced code blocks (`````` and ``~~~``, with or
    without a ``{python}``/``{r}`` header)."""
    out, fence = [], None  # fence: (character, length) while inside a block
    for line in text.splitlines(keepends=True):
        stripped = line.rstrip("\r\n")
        if fence is None:
            match = _FENCE_OPEN_RE.match(stripped)
            if match and not (match.group(1)[0] == "`" and "`" in match.group(2)):
                fence = (match.group(1)[0], len(match.group(1)))
                out.append(_blank(line))
            else:
                out.append(line)
        else:
            close = re.match(r"^[ \t]*(" + re.escape(fence[0]) + "{" + str(fence[1]) + r",})[ \t]*$", stripped)
            if close:
                fence = None
            out.append(_blank(line))
    return "".join(out)


def _blank_matches(regex: re.Pattern, text: str) -> str:
    return regex.sub(lambda m: _blank(m.group(0)), text)


def _pandoc_keys_in(text: str) -> list[str]:
    """The citation keys of ``text`` in order (cross-references left out)."""
    keys = []
    for match in PANDOC_CITE_RE.finditer(text):
        key = (match.group(1) or match.group(2)).strip()
        if key.split("-", 1)[0] in QUARTO_CROSSREF_PREFIXES and "-" in key:
            continue
        keys.append(key)
    return keys


def _pandoc_body(text: str) -> tuple[str, str]:
    """``(front_matter, body)`` where the body has no code, math or comments
    but keeps every line break, so the line numbers are those of ``text``."""
    front, rest = quarto.split_front_matter(text)
    body = _blank(front) + _blank_fenced_code(rest)
    for regex in (_HTML_COMMENT_RE, _INLINE_CODE_RE, _DISPLAY_MATH_RE, _INLINE_MATH_RE, _URL_RE):
        body = _blank_matches(regex, body)
    return front, body


def _nocite_keys_in_text(text: str) -> list[str]:
    keys = []
    for found in re.finditer(r"(?<![\w\\])@\*|" + PANDOC_CITE_RE.pattern, text):
        if found.group(0) == "@*":
            keys.append("*")
            continue
        keys.extend(_pandoc_keys_in(found.group(0)))
    return keys


def _nocite_keys(front_matter: str) -> list[str]:
    """The keys of the ``nocite`` field of a YAML front matter (``*`` for ``@*``).

    Read with PyYAML. Pandoc itself rejects a ``nocite`` that is not valid YAML
    (an unquoted ``@a`` cannot start a plain scalar); rather than lose its keys,
    the ``nocite:`` line and its continuation lines are then read as text.
    """
    if not front_matter:
        return []
    try:
        value = quarto.parse_front_matter(front_matter).get("nocite")
    except yaml.YAMLError:
        return _nocite_keys_in_text(_nocite_block(front_matter))
    if isinstance(value, list):
        value = "\n".join(v for v in value if isinstance(v, str))
    return _nocite_keys_in_text(value) if isinstance(value, str) else []


def _nocite_block(front_matter: str) -> str:
    """The ``nocite:`` line of a front matter and its continuation lines, as text."""
    match = _NOCITE_RE.search(front_matter)
    if not match:
        return ""
    lines = [match.group(1)]
    for line in front_matter[match.end():].splitlines()[1:]:
        if line.strip() in ("---", "...") or (line.strip() and not line[0].isspace() and not line.startswith("-")):
            break
        lines.append(line)
    return "\n".join(lines)


def pandoc_cited_keys_in_text(text: str) -> list[str]:
    """Keys cited in Pandoc/Quarto markdown, without repetition, in order.

    The ``nocite`` keys of the front matter come first; ``@*`` there is the
    special key ``*`` ("every entry"), which the caller interprets. Code
    (fenced and inline), math, HTML comments, e-mail addresses and Quarto's
    cross-references (``@sec-...``, ``@fig-...``) are not citations.
    """
    front, body = _pandoc_body(text)
    keys: dict[str, None] = {}
    for key in _nocite_keys(front) + _pandoc_keys_in(body):
        keys.setdefault(key, None)
    return list(keys)


def pandoc_citation_groups(text: str) -> Iterator[Citation]:
    """Every bracketed citation ``[@a; @b]`` with two or more keys, with its
    line (of the original text) and its keys in order."""
    _, body = _pandoc_body(text)
    for match in _BRACKET_RE.finditer(body):
        keys = []
        for part in match.group(0)[1:-1].split(";"):  # one citation per ``;``
            found = _pandoc_keys_in(part)
            if found:
                keys.append(found[0])
        if len(keys) >= 2:
            yield Citation(body.count("\n", 0, match.start()) + 1, keys)


def is_pandoc_file(path) -> bool:
    """Whether ``path`` is read with the Pandoc syntax (by its extension, any case)."""
    return str(path).lower().endswith(PANDOC_SUFFIXES)


def _project_documents(project_path, bib_path):
    """``(project, documents)``: the documents of a Quarto project that use ``bib_path``
    (all of them without one)."""
    project = quarto.load_project(project_path)
    documents = [
        d for d in project.documents
        if bib_path is None or quarto.uses_bibliography(project, d, bib_path)
    ]
    return project, documents


def cited_keys_in_file(path, bib_path=None) -> list[str]:
    """Keys cited in a document, in order of first citation, ``*`` included.

    Pandoc syntax for ``.qmd``, ``.md``, ``.markdown`` and ``.Rmd``; LaTeX for
    everything else. ``*`` (``nocite: @*``) is only ever returned for Pandoc.

    A Quarto project (``_quarto.yml``) is the union of its documents, in their
    order, restricted to those that use ``bib_path`` when it is given (a
    document with its own ``bibliography:`` does not count for the project's).
    """
    if quarto.is_project_file(path):
        keys: dict[str, None] = {}
        for document in _project_documents(path, bib_path)[1]:
            for key in pandoc_cited_keys_in_text(_read_text(document)):
                keys.setdefault(key, None)
        return list(keys)
    text = _read_text(path)
    return pandoc_cited_keys_in_text(text) if is_pandoc_file(path) else cited_keys_in_text(text)


def extract_cited_keys_in_order(path, bib_path=None) -> list[str]:
    """Keys cited in a document (``.tex``, Pandoc/Quarto or a Quarto project),
    without repetition, in order of first citation. Like LaTeX's
    ``\\nocite{*}``, a ``nocite: @*`` adds no key (see :func:`cited_keys_in_file`)."""
    return [key for key in cited_keys_in_file(path, bib_path) if key != "*"]


def extract_cited_keys(path, bib_path=None) -> set[str]:
    """The set of keys cited in a document (see :func:`extract_cited_keys_in_order`)."""
    return set(extract_cited_keys_in_order(path, bib_path))


def citation_groups_in_file(path, bib_path=None) -> list[Citation | FileCitation]:
    """The multi-key citations of a document, with their lines: ``\\citep``/
    ``\\citet`` for LaTeX, ``[@a; @b]`` for Pandoc/Quarto. For a Quarto project,
    those of each of its documents (see :func:`cited_keys_in_file`), as :class:`FileCitation`."""
    if quarto.is_project_file(path):
        groups = []
        for document in _project_documents(path, bib_path)[1]:
            for group in pandoc_citation_groups(_read_text(document)):
                groups.append(FileCitation(group.line, group.keys, str(document)))
        return groups
    text = _read_text(path)
    groups = pandoc_citation_groups(text) if is_pandoc_file(path) else parenthetical_citations(text)
    return list(groups)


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


_ENTRY_START_RE = re.compile(r"^[ \t]*@[ \t]*([A-Za-z]+)[ \t]*([{(])[ \t\r\n]*([^,\s]*)", re.MULTILINE)


def entry_spans(text: str) -> dict[str, list[tuple[int, int]]]:
    """``{key: [(start, end), ...]}``: where each entry is written in ``text``.

    ``start`` is the ``@`` and ``end`` is just past the closing brace (or
    parenthesis). ``@comment``, ``@string`` and ``@preamble`` are skipped.
    """
    spans: dict[str, list[tuple[int, int]]] = {}
    for match in _ENTRY_START_RE.finditer(text):
        if match.group(1).lower() in ("comment", "string", "preamble"):
            continue
        at = text.index("@", match.start())
        closing = "}" if match.group(2) == "{" else ")"
        depth = 0  # braces, counted as BibTeX does (a backslash does not escape them)
        for i in range(match.end(2), len(text)):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}" and depth > 0:
                depth -= 1
            elif ch == closing and depth == 0:
                spans.setdefault(match.group(3), []).append((at, i + 1))
                break
    return spans


def splice_entries(text: str, entries: list[dict]) -> str | None:
    """``text`` with only ``entries`` re-written (see :func:`format_entry`).

    Everything else, comments, other entries and their spacing, stays byte
    for byte. Returns ``None`` when an entry cannot be found exactly once.
    (Review fix-1: rewriting the whole file through bibtexparser moved every
    ``%`` comment, including the blocks ``add`` writes, to the top of the
    file as ``@comment{...}``; found on a real project after the fact.)
    """
    spans = entry_spans(text)
    edits = []
    for entry in entries:
        where = spans.get(entry["ID"], [])
        if len(where) != 1:
            return None
        edits.append((*where[0], format_entry(entry).strip()))
    for start, end, new in sorted(edits, reverse=True):
        text = text[:start] + new + text[end:]
    return text


def update_bibliography(bib_path, entries: list[dict], output_path=None) -> None:
    """Write ``bib_path`` (or ``output_path``) with only ``entries`` changed.

    Falls back to :func:`write_bibliography` of the whole database when an
    entry cannot be located in the text (e.g. a duplicate key).
    """
    with open(bib_path, encoding="utf-8") as f:
        text = f.read()
    spliced = splice_entries(text, entries)
    if spliced is None:
        database = load_bibliography(bib_path)
        by_key = {e["ID"]: e for e in entries}
        database.entries = [by_key.get(e["ID"], e) for e in database.entries]
        write_bibliography(database, output_path or bib_path)
        return
    if spliced != text or (output_path and str(output_path) != str(bib_path)):
        with open(output_path or bib_path, "w", encoding="utf-8") as f:
            f.write(spliced)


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

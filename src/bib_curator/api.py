"""The public Python API of bib-curator.

This module and the ``bib-curator`` command line are the only public surface of
the package: everything else (``bib_curator.bib``, ``bib_curator.commands``,
``bib_curator.sources``, ...) is internal and may change in any release.

Every function returns data and never prints or exits. The failures it reports
are :class:`BibCuratorError` subclasses (:class:`UsageError` for a request that
makes no sense, :class:`RateLimitError` when a service answers 429), a missing or
unreadable file included. A service that cannot answer is, where the question
allows it, a field of the result and not an exception (``Resolution.status ==
"error"``, ``MetadataReport.errors``, ``SearchResult.notes``).

Network requests go through :mod:`bib_curator.http`, so the redaction of secrets,
the retries and the User-Agent are the ones the command line has. The API keys
and the contact e-mail come from the environment or from the user's credentials
file (``bib-curator keys``), never from an argument.

Documents may be LaTeX (``.tex``), Pandoc/Quarto (``.qmd``, ``.md``,
``.markdown``, ``.Rmd``) or a Quarto project (``_quarto.yml``). Bibliography
entries are plain dicts: ``ID`` (the key), ``ENTRYTYPE`` and the fields as strings.

Example::

    from bib_curator import api

    keys = api.cited_keys("paper.tex")
    report = api.verify_metadata("paper.tex", "refs.bib")
    for finding in report.findings:
        print(finding.key, finding.field, finding.ours, finding.theirs)
"""

from __future__ import annotations

import functools
from argparse import Namespace
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Sequence, TypeVar

from . import BibCuratorError, UsageError, bib, entry_builder
from .commands import abstracts as _abstracts
from .commands import add as _add
from .commands import cite_order as _cite_order
from .commands import find as _find
from .commands import guard as _guard
from .commands import verify_links as _verify_links
from .commands import verify_metadata as _verify_metadata
from .commands.verify_metadata import Finding, Note
from .config import DEFAULT_TIMEOUT
from .http import RateLimitError
from .references import Extraction, Reference, Section
from .references import extract as _extract
from .resolve import Resolution
from .resolve import resolve as _resolve
from .sources import Record

__all__ = [
    # exceptions
    "BibCuratorError",
    "UsageError",
    "RateLimitError",
    # result types
    "Record",
    "Reference",
    "Section",
    "Extraction",
    "Resolution",
    "Finding",
    "Note",
    "MetadataReport",
    "LinkResult",
    "OutOfOrder",
    "GuardResult",
    "AbstractResult",
    "Candidate",
    "SearchResult",
    "PruneResult",
    # constants and functions
    "DEFAULT_TIMEOUT",
    "read_bibliography",
    "cited_keys",
    "prune",
    "resolve",
    "build_entry",
    "find_references",
    "verify_links",
    "verify_metadata",
    "check_citation_order",
    "guard",
    "find_abstract",
    "extract_references",
]

PathLike = str | Path
Entry = dict
MetadataReport = _verify_metadata.Report
GuardResult = _guard.Result

_F = TypeVar("_F", bound=Callable)


def _public(function: _F) -> _F:
    """An :class:`OSError` (a missing file, say) is reported as a :class:`BibCuratorError`."""

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except OSError as exc:
            where = f": {exc.filename}" if getattr(exc, "filename", None) else ""
            raise BibCuratorError(f"{exc.strerror or exc}{where}") from exc

    return wrapper  # type: ignore[return-value]


# --- the bibliography ---------------------------------------------------------


@_public
def read_bibliography(bibliography: PathLike) -> list[Entry]:
    """The entries of a ``.bib`` file, in the order they are written.

    Each entry is a dict with ``ID`` (the key), ``ENTRYTYPE`` and the fields as
    strings. Month macros are expanded and non-standard entry types are kept.
    """
    return list(bib.load_bibliography(bibliography).entries)


@_public
def cited_keys(document: PathLike, bibliography: PathLike | None = None) -> list[str]:
    """The keys a document cites, without repetition, in order of first citation.

    ``document`` is a ``.tex`` file (natbib/biblatex commands), a Pandoc/Quarto
    document (``@key``) or a ``_quarto.yml`` project, which is the union of its
    documents. With a Quarto project, ``bibliography`` restricts it to the
    documents that use that ``.bib``. A ``nocite: @*`` adds no key (see
    :func:`prune`).
    """
    return bib.extract_cited_keys_in_order(document, bibliography)


@dataclass
class PruneResult:
    """What :func:`prune` kept."""

    entries: list[Entry]  # the entries that are cited, in the order asked for
    cited: list[str]  # the keys the document cites, in order of first citation
    missing: list[str]  # cited keys that are not in the .bib, sorted
    keep_all: bool = False  # the document says ``nocite: @*``: every entry is kept
    output: Path | None = None  # where the entries were written, if they were


@_public
def prune(document: PathLike, bibliography: PathLike, output: PathLike | None = None,
          order: str = "bib") -> PruneResult:
    """The entries of ``bibliography`` that ``document`` cites.

    ``order`` is ``"bib"`` (the order of the ``.bib``, the default) or
    ``"appearance"`` (the order of the first citation). With ``output`` the
    entries are also written there (it may be ``bibliography`` itself); without
    it nothing is written. A ``nocite: @*`` keeps every entry.
    """
    if order not in ("bib", "appearance"):
        raise UsageError(f"order must be 'bib' or 'appearance', not {order!r}")
    in_order = bib.cited_keys_in_file(document, bibliography)
    keep_all = "*" in in_order
    in_order = [key for key in in_order if key != "*"]
    wanted = in_order if order == "appearance" else set(in_order)
    if keep_all:
        database, missing = bib.load_bibliography(bibliography), set()
    else:
        database, missing = bib.filter_bibliography(bibliography, wanted)
    if output is not None:
        bib.write_bibliography(database, output)
    return PruneResult(list(database.entries), in_order, sorted(missing), keep_all,
                       Path(output) if output is not None else None)


# --- identifying a work --------------------------------------------------------


def _as_reference(query: str | Reference) -> Reference:
    if isinstance(query, Reference):
        return query
    text = " ".join(str(query).split())
    if not text:
        raise UsageError("nothing to resolve: the query is empty")
    try:
        kind, ident = _add.parse_identifier(text)
    except UsageError:
        return Reference(number=0, raw=text, title=text)
    if kind == "doi":
        return Reference(number=0, raw=text, doi=ident)
    return Reference(number=0, raw=text, arxiv_id=ident)


@_public
def resolve(query: str | Reference, *, timeout: float = DEFAULT_TIMEOUT) -> Resolution:
    """Find a work online: a DOI, an arXiv id, a title or a whole reference.

    ``query`` is a string (a DOI or an arXiv id in any of the forms ``add``
    accepts, ``https://doi.org/...`` links included; anything else is searched
    as a title) or a :class:`Reference` from :func:`extract_references`. A DOI or
    an arXiv id is asked of CrossRef or arXiv; a title is searched in CrossRef,
    OpenAlex and arXiv, and a candidate is accepted only when its title, year
    and first author match.

    The :class:`Resolution` says ``status`` (``found``, ``unverified-metadata``,
    ``not-found`` or ``error``) and, when found, its ``record``; a service that
    fails is an ``error``, not an exception.
    """
    return _resolve(_as_reference(query), timeout, set())


def build_entry(record: Record, existing_keys: Iterable[str] = ()) -> Entry:
    """A BibTeX entry for a :class:`Record` (from :func:`resolve`), with its key.

    The key is ``LastnameYearFirstwordLastword`` (first author's family name,
    year, first and last significant words of the title), with a suffix ``a``,
    ``b``, ... when it is already in ``existing_keys``. Titles keep the source's
    spelling and LaTeX's special characters are escaped. The entry is not added
    to any file: write it to a file yourself.
    """
    entry = entry_builder.entry_from_record(record)
    entry_builder.assign_key(entry, list(existing_keys))
    return entry


# --- searching -----------------------------------------------------------------


@dataclass
class Candidate:
    """One result of :func:`find_references`."""

    record: Record
    source: str  # the service that gave it (OpenAlex, Semantic Scholar, arXiv)
    in_bibliography: str | None = None  # the key of the entry that already has it, if any


@dataclass
class SearchResult:
    """What :func:`find_references` found."""

    candidates: list[Candidate] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # problems found, in plain words
    answered: bool = False  # whether some source answered (even with no candidates)


@_public
def find_references(
    query: str,
    *,
    limit: int = 20,
    from_year: int | None = None,
    to_year: int | None = None,
    work_type: str | None = None,
    arxiv: bool = False,
    sources: Sequence[str] | None = None,
    bibliography: PathLike | Iterable[PathLike] | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> SearchResult:
    """Search references by topic: OpenAlex, then Semantic Scholar if OpenAlex fails.

    ``limit`` is the number of candidates per source, ``work_type`` is the type as
    OpenAlex names it (``article``, ``preprint``, ...), ``arxiv`` adds a search of
    arXiv for preprints and ``sources`` (``"openalex"``, ``"semanticscholar"``)
    sets which is asked first. With ``bibliography`` (a ``.bib`` path or several),
    each candidate that is already there says under which key.
    """
    if limit < 1:
        raise UsageError("limit must be at least 1")
    text = " ".join(str(query).split())
    if not text:
        raise UsageError("nothing to search: the query is empty")
    if bibliography is None:
        paths: list[PathLike] = []
    elif isinstance(bibliography, (str, Path)):
        paths = [bibliography]
    else:
        paths = list(bibliography)
    library = _find.Library(paths)
    args = Namespace(limit=limit, from_year=from_year, to_year=to_year, work_type=work_type, arxiv=arxiv)
    search = _find.collect(text, args, _find.search_order(sources), timeout)
    result = SearchResult(notes=list(search.notes), answered=search.answered)
    for batch in [*search.batches, *([search.arxiv] if search.arxiv else [])]:
        for record in batch.records:
            result.candidates.append(Candidate(record, batch.source, library.key_of(record)))
    return result


# --- verifying -----------------------------------------------------------------


@dataclass
class LinkResult:
    """Whether the link of a cited entry resolves."""

    key: str
    identifier: str  # ``doi:...`` or the URL; empty when there is none
    status: str  # the HTTP status, ``not-in-bib``, ``no-identifier`` or ``error: ...``
    ok: bool


@_public
def verify_links(document: PathLike, bibliography: PathLike, *,
                 timeout: float = DEFAULT_TIMEOUT) -> list[LinkResult]:
    """Check that every entry ``document`` cites has a ``doi`` or ``url`` that resolves.

    A DOI is asked of doi.org without following the redirect (the redirect to the
    publisher already proves it is registered); a URL gets a HEAD request, and a
    GET when the server refuses HEAD. A 2xx or 3xx status is ``ok``. One result
    per cited key, sorted by key.
    """
    keys = bib.extract_cited_keys(document, bibliography)
    entries = {entry["ID"]: entry for entry in bib.load_bibliography(bibliography).entries}
    return [LinkResult(*row) for row in _verify_links.check_entries(entries, keys, timeout)]


@_public
def verify_metadata(document: PathLike, bibliography: PathLike, *,
                    timeout: float = DEFAULT_TIMEOUT) -> MetadataReport:
    """Compare the cited entries that have a DOI or arXiv id with CrossRef or arXiv.

    The title, the authors' family names, the venue and the year are compared;
    each difference is a :class:`Finding`. Entries without either identifier, or
    not in the ``.bib``, are ``skipped``; the ones a service could not answer
    are ``errors``. Nothing is changed: which side is right is for a person to say.
    """
    keys = bib.extract_cited_keys_in_order(document, bibliography)
    entries = bib.load_bibliography(bibliography).entries_dict
    return _verify_metadata.verify(keys, entries, timeout)


@dataclass
class OutOfOrder:
    """A multiple citation whose works are not from the oldest to the most recent."""

    line: int
    keys: list[tuple[str, int]]  # (key, year) in the order cited; year 0 when the entry has none
    file: str | None = None  # the document, for a Quarto project


@_public
def check_citation_order(document: PathLike, bibliography: PathLike) -> list[OutOfOrder]:
    """The citations of a document whose keys are not in chronological order.

    Checks every ``\\citep`` and ``\\citet`` of a ``.tex`` file, and every
    ``[@a; @b]`` group of a Pandoc/Quarto document or project. An empty list means
    everything is in order. Entries without a year count as year 0.
    """
    groups = bib.citation_groups_in_file(document, bibliography)
    years = bib.years_by_key(bibliography)
    return [OutOfOrder(citation.line, pairs, getattr(citation, "file", None))
            for citation, pairs in _cite_order.unsorted_citations(groups, years)]


@_public
def guard(bibliography: PathLike, ref: str | None = None) -> GuardResult:
    """Compare a ``.bib`` with the same file at a git ref: entries removed or renamed.

    ``ref`` defaults to the branch ``origin/HEAD`` points to, else ``main``. A key
    that is gone is ``deleted``, unless a new entry has the same DOI or title: then
    it is ``renamed``. Adding entries is fine. When the file does not exist at the
    ref, ``exists`` is false and there is nothing to guard. An unknown ref, or
    git missing, raises :class:`BibCuratorError`.
    """
    return _guard.compare_with_ref(bibliography, ref)


# --- abstracts and plain-text bibliographies ----------------------------------


@dataclass
class AbstractResult:
    """What :func:`find_abstract` got."""

    text: str | None  # the abstract, cleaned of markup; None when no source had it
    source: str | None  # which lookup gave it (``openalex``, ``crossref``, ``arxiv (title)``, ...)
    notes: list[str] = field(default_factory=list)  # what got in the way: rate limits, missing keys


@_public
def find_abstract(entry: Entry, *, sources: Sequence[str] | None = None,
                  timeout: float = DEFAULT_TIMEOUT) -> AbstractResult:
    """The abstract of a bibliography entry, from the first source that has one.

    The sources (OpenAlex, arXiv, CrossRef, Semantic Scholar, CORE, Springer
    Nature, Elsevier) are asked by the entry's DOI, arXiv id or title, in the
    order of ``sources`` (names such as ``"openalex"``; the default starts with
    OpenAlex). A title lookup is accepted only when the titles are equal. Springer
    and Elsevier need their API key. Returns the text as the source gives it,
    cleaned of markup and not LaTeX-escaped; nothing is written to any file.
    """
    if "ID" not in entry:
        raise UsageError("the entry has no 'ID' (its key)")
    order = _abstracts.source_order(None, sources)
    report = _abstracts.Report()
    text, source = _abstracts.find_abstract(entry, order, timeout, report)
    return AbstractResult(text, source, report.lines(any_missing=not text))


@_public
def extract_references(path: PathLike) -> Extraction:
    """Find and parse the plain-text bibliography of a document (offline).

    Reads ``path`` (markdown, text, any UTF-8 file), finds the ``References``
    section, splits it into entries and extracts from each one the DOI, arXiv
    id, URL, year, family names, title and venue it carries. Raises
    :class:`UsageError` when the document has no references section. Pass each
    :class:`Reference` to :func:`resolve` to look it up.
    """
    return _extract(path)

"""Resolve a parsed plain-text reference (:class:`~bib_curator.references.Reference`) online.

The rules, in order:

1. **A DOI.** CrossRef answers it, and the reference is ``found``. When CrossRef
   does not know it, the registration agency tells whether it exists: DataCite,
   Zenodo, ... give ``unverified-metadata`` (the DOI exists, there is no CrossRef
   record to compare with). A DOI nobody knows is ``not-found`` ("DOI not
   registered") and is **not** searched by title: the wrong DOI is the finding.
2. **An arXiv id** (or a ``10.48550/arXiv.*`` DOI): arXiv answers it.
3. **Neither**: a title search, in this order: CrossRef ``query.bibliographic``
   with the whole original text, OpenAlex ``search.title`` with the parsed
   title, and arXiv by title (reached only when nothing was accepted before, so
   whether or not the text mentions arXiv it is the last resort). The first
   *accepted* candidate wins (:func:`accept`); with none, the reference is
   ``not-found`` and the best rejected candidate is kept, with the reason it was
   rejected, for a person to judge.

A failure of a service (timeout, 429, ...) is an ``error`` for that reference
and never aborts the caller.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from . import http, titles
from .references import Reference
from .sources import Record, arxiv, crossref, openalex

FOUND = "found"
UNVERIFIED = "unverified-metadata"
NOT_FOUND = "not-found"
ERROR = "error"

CROSSREF_SEARCH = "CrossRef bibliographic search"
OPENALEX_SEARCH = "OpenAlex title search"
ARXIV_SEARCH = "arXiv title search"


@dataclass
class Resolution:
    status: str  # found | unverified-metadata | not-found | error
    record: Record | None = None
    source: str = ""  # the service the record (or the registration) came from
    tried: list[str] = field(default_factory=list)  # what was asked, in order
    reason: str = ""  # why it is not found, or what went wrong
    best: dict | None = None  # best rejected candidate: title, year, doi, source, reason
    doi: str = ""  # the DOI of an ``unverified-metadata`` reference
    agency: str = ""  # its registration agency


def _same_family(a: str, b: str) -> bool:
    na, nb = titles.normalize(a), titles.normalize(b)
    if not na or not nb:
        return False
    return na == nb or na.endswith(" " + nb) or nb.endswith(" " + na)


def accept(reference: Reference, record: Record) -> tuple[bool, str]:
    """``(accepted, reason)``: is ``record`` the work ``reference`` cites?

    Accepted only when the normalised title equals the reference's (the record's
    title alone, or with its subtitle), the year is at most 1 away when both are
    known, and the first family name matches when both are known. ``reason``
    says why it was rejected (empty when accepted).
    """
    if not reference.title:
        return False, "no title could be read from the reference"
    if not (titles.same_title(reference.title, record.title)
            or (record.subtitle and titles.same_title(reference.title, record.full_title))):
        return False, "title differs"
    if reference.year and record.years and min(abs(reference.year - y) for y in record.years) > 1:
        years = "/".join(str(y) for y in record.years)
        return False, f"year differs ({reference.year} vs {years})"
    if reference.authors and record.authors and not _same_family(reference.authors[0], record.authors[0]):
        return False, f"first author differs ({reference.authors[0]} vs {record.authors[0]})"
    return True, ""


def _closeness(reference: Reference, record: Record) -> float:
    return difflib.SequenceMatcher(None, titles.normalize(reference.title or reference.raw),
                                   titles.normalize(record.full_title)).ratio()


def _describe(record: Record, reason: str) -> dict:
    return {"title": record.full_title, "year": record.year or None, "doi": record.doi or None,
            "source": record.source, "reason": reason}


def _title_lookups(reference: Reference, timeout: float):
    """``(label, service, search)``: each ``search()`` returns candidate records."""
    title = reference.title or ""

    def crossref_search():
        return crossref.search_bibliographic(reference.raw, rows=5, timeout=timeout)

    def openalex_search():
        works, _ = openalex.search_title(title, timeout)
        return [openalex.work_record(work) for work in works]

    def arxiv_search():
        return arxiv.query({"search_query": f'ti:"{titles.normalize(title)}"', "max_results": 5}, timeout)

    lookups = [(CROSSREF_SEARCH, crossref.NAME, crossref_search)]
    if title:
        lookups.append((OPENALEX_SEARCH, openalex.NAME, openalex_search))
        lookups.append((ARXIV_SEARCH, arxiv.NAME, arxiv_search))
    return lookups


def _same_work(a: Record, b: Record) -> bool:
    return titles.same_title(a.title, b.title) or titles.same_title(a.full_title, b.full_title)


def _full_record(record: Record, timeout: float) -> Record:
    """The CrossRef record of a candidate that has a DOI (a richer record than
    OpenAlex's), or the candidate itself when CrossRef cannot say."""
    if record.source == crossref.NAME or not record.doi or record.doi.lower().startswith("10.48550/"):
        return record
    try:
        fuller = crossref.fetch(record.doi, timeout=timeout)
    except http.RequestError:
        return record
    return fuller if fuller and _same_work(record, fuller) else record


def _search_by_title(reference: Reference, timeout: float, disabled: set[str]) -> Resolution:
    resolution = Resolution(NOT_FOUND)
    errors: list[str] = []
    rejected: list[tuple[float, Record, str]] = []
    for label, service, search in _title_lookups(reference, timeout):
        if service in disabled:
            resolution.tried.append(f"{label} (skipped: {service} refused earlier requests)")
            errors.append(f"{service} was not asked: it refused earlier requests of this run")
            continue
        resolution.tried.append(label)
        try:
            candidates = search()
        except http.RateLimitError as error:
            disabled.add(service)
            errors.append(http.explain(error, service))
            continue
        except http.RequestError as error:
            errors.append(http.explain(error, service))
            continue
        for record in candidates:
            ok, reason = accept(reference, record)
            if ok:
                resolution.status = FOUND
                resolution.record = _full_record(record, timeout)
                resolution.source = resolution.record.source
                return resolution
            rejected.append((_closeness(reference, record), record, reason))
    if rejected:
        _, record, reason = max(rejected, key=lambda item: item[0])
        resolution.best = _describe(record, reason)
    if errors:
        # Nothing was accepted and a service could not answer: it is not known
        # that the reference does not exist, so it is not reported as not found.
        resolution.status = ERROR
        resolution.reason = "; ".join(errors)
    else:
        resolution.reason = "no candidate matches the title, year and first author"
    return resolution


def resolve(reference: Reference, timeout: float, disabled: set[str] | None = None) -> Resolution:
    """Find ``reference`` online. ``disabled`` collects the services that answered 429
    (and is read to skip them), so a run does not insist on a service that refuses."""
    disabled = disabled if disabled is not None else set()
    doi = reference.doi if reference.doi and not reference.doi.lower().startswith("10.48550/") else ""
    if doi:
        return _resolve_doi(doi, timeout)
    if reference.arxiv_id:
        return _resolve_arxiv(reference.arxiv_id, timeout)
    return _search_by_title(reference, timeout, disabled)


def _resolve_doi(doi: str, timeout: float) -> Resolution:
    resolution = Resolution(NOT_FOUND, tried=[f"CrossRef DOI {doi}"])
    try:
        record = crossref.fetch(doi, timeout=timeout)
    except http.RequestError as error:
        resolution.status, resolution.reason = ERROR, http.explain(error, crossref.NAME)
        return resolution
    if record is not None:
        resolution.status, resolution.record, resolution.source = FOUND, record, record.source
        return resolution
    resolution.tried.append(f"registration agency of {doi}")
    try:
        agency = crossref.registration_agency(doi, timeout=timeout)
    except http.RequestError as error:
        resolution.status, resolution.reason = ERROR, http.explain(error, "doi.org")
        return resolution
    if agency and agency.lower() != "crossref":
        resolution.status, resolution.source = UNVERIFIED, agency
        resolution.doi, resolution.agency = doi, agency
        resolution.reason = f"DOI registered with {agency}, not CrossRef: its metadata was not compared"
        return resolution
    resolution.reason = "DOI not registered"
    return resolution


def _resolve_arxiv(arxiv_id: str, timeout: float) -> Resolution:
    resolution = Resolution(NOT_FOUND, tried=[f"arXiv {arxiv_id}"])
    try:
        record = arxiv.fetch(arxiv_id, timeout=timeout)
    except http.RequestError as error:
        resolution.status, resolution.reason = ERROR, http.explain(error, arxiv.NAME)
        return resolution
    if record is None:
        resolution.reason = "arXiv id not found"
        return resolution
    resolution.status, resolution.record, resolution.source = FOUND, record, record.source
    return resolution

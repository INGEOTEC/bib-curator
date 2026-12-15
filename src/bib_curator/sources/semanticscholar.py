"""Semantic Scholar: abstracts by DOI / arXiv id and by title.

Anonymous requests are often answered 429; ``S2_API_KEY`` avoids that.
"""

from __future__ import annotations

import urllib.parse

from .. import http, titles
from . import Record
from .openalex import clean_title

NAME = "Semantic Scholar"
SERVICE = "semanticscholar"
CREDENTIAL = "S2_API_KEY"
API = "https://api.semanticscholar.org/graph/v1/paper/"


def _get_json(url: str, timeout: float):
    response = http.get(url, service=SERVICE, timeout=timeout, headers={"Accept": "application/json"})
    if not response.ok:
        return None
    try:
        return response.json()
    except ValueError:
        return None


def abstract_by_id(paper_id: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    """``paper_id`` is ``DOI:<doi>`` or ``ARXIV:<id>``."""
    data = _get_json(f"{API}{urllib.parse.quote(paper_id)}?fields=abstract", timeout)
    return (data or {}).get("abstract")


def abstract_by_doi(doi: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    return abstract_by_id("DOI:" + doi, timeout)


def abstract_by_title(title: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    wanted = titles.normalize(title)
    query = urllib.parse.quote(clean_title(title))
    data = _get_json(f"{API}search?query={query}&fields=title,abstract&limit=5", timeout)
    for paper in (data or {}).get("data", []) or []:
        if wanted and titles.normalize(paper.get("title") or "") == wanted and paper.get("abstract"):
            return paper["abstract"]
    return None


FIND_FIELDS = "title,authors,year,venue,externalIds,citationCount,abstract,publicationTypes"
# OpenAlex-style --type values -> Semantic Scholar publicationTypes.
TYPES = {
    "article": "JournalArticle",
    "review": "Review",
    "book": "Book",
    "book-chapter": "BookSection",
    "conference-paper": "Conference",
    "proceedings-article": "Conference",
    "dataset": "Dataset",
}


def search_papers(query: str, limit: int = 20, from_year: int | None = None, to_year: int | None = None,
                  work_type: str | None = None, timeout: float = http.DEFAULT_TIMEOUT) -> list[Record]:
    """Relevance search. Raises :class:`~bib_curator.http.RateLimitError` on 429."""
    params = {"query": query, "limit": max(1, min(limit, 100)), "fields": FIND_FIELDS}
    if from_year or to_year:
        params["year"] = f"{from_year or ''}-{to_year or ''}"
    if work_type and work_type in TYPES:
        params["publicationTypes"] = TYPES[work_type]
    url = f"{API}search?{urllib.parse.urlencode(params, safe=',')}"
    response = http.get(url, service=SERVICE, timeout=timeout, headers={"Accept": "application/json"})
    if not response.ok:
        raise http.StatusError(f"GET {response.url}: HTTP {response.status}", url=response.url,
                               status=response.status)
    try:
        data = response.json() or {}
    except ValueError:
        raise http.StatusError(f"GET {response.url}: unexpected answer", url=response.url,
                               status=response.status) from None
    return [paper_record(p) for p in data.get("data") or []]


def paper_record(paper: dict) -> Record:
    from .. import bib

    names = [a.get("name") or "" for a in paper.get("authors") or []]
    ids = paper.get("externalIds") or {}
    year = paper.get("year")
    return Record(
        source=NAME,
        title=paper.get("title") or "",
        authors=[bib.family_name(n) for n in names if n],
        venues=[paper["venue"]] if paper.get("venue") else [],
        years=[int(year)] if year else [],
        doi=ids.get("DOI") or "",
        arxiv_id=ids.get("ArXiv") or "",
        abstract=paper.get("abstract") or "",
        names=[bib.bibtex_name(n) for n in names if n],
        kind=",".join(paper.get("publicationTypes") or []),
        citations=paper.get("citationCount"),
    )

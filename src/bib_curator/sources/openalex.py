"""OpenAlex: abstracts (stored as an inverted index) by DOI and by title.

Without ``OPENALEX_API_KEY`` every request from an IP shares a small free
daily budget (about 100 searches); a free key raises it to about 1,000. A
title search cut at 5 s says so with ``meta.timed_out``.
"""

from __future__ import annotations

import re
import urllib.parse

from .. import abstract_text, http, titles
from . import Record

NAME = "OpenAlex"
SERVICE = "openalex"
CREDENTIAL = "OPENALEX_API_KEY"
API = "https://api.openalex.org/works"


class BudgetExhausted(http.RateLimitError):
    """OpenAlex refused the request because the daily budget is spent."""


def _get_json(url: str, timeout: float):
    try:
        response = http.get(url, service=SERVICE, timeout=timeout, headers={"Accept": "application/json"})
    except http.RateLimitError as error:
        text = (error.body or "").lower()
        if any(word in text for word in ("budget", "credit", "usd", "insufficient")):
            raise BudgetExhausted(str(error), url=error.url, retry_after=error.retry_after,
                                  body=error.body) from None
        raise
    if response.status == 402:
        raise BudgetExhausted(f"GET {response.url}: HTTP 402", url=response.url)
    if not response.ok:
        return None
    try:
        return response.json()
    except ValueError:
        return None


def abstract_by_doi(doi: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    data = _get_json(f"{API}/doi:{urllib.parse.quote(doi)}", timeout)
    return abstract_text.from_inverted_index((data or {}).get("abstract_inverted_index"))


def search_title(title: str, timeout: float = http.DEFAULT_TIMEOUT) -> tuple[list[dict], bool]:
    """``(works, timed_out)`` for a ``search.title=`` query (5 results)."""
    query = urllib.parse.quote(clean_title(title))
    data = _get_json(f"{API}?search.title={query}&per-page=5", timeout) or {}
    timed_out = bool((data.get("meta") or {}).get("timed_out"))
    return list(data.get("results") or []), timed_out


def abstract_by_title(title: str, timeout: float = http.DEFAULT_TIMEOUT) -> tuple[str | None, bool]:
    """``(abstract, timed_out)`` of the work whose normalised title equals ``title``'s."""
    wanted = titles.normalize(title)
    works, timed_out = search_title(title, timeout)
    for work in works:
        text = abstract_text.from_inverted_index(work.get("abstract_inverted_index"))
        if wanted and titles.normalize(work.get("title") or "") == wanted and text:
            return text, timed_out
    return None, timed_out


def clean_title(title: str) -> str:
    return title.replace("\\_", "_").replace("{", "").replace("}", "").strip()


FIND_FIELDS = ("id,doi,title,publication_year,authorships,primary_location,cited_by_count,"
               "abstract_inverted_index,type,ids")


def year_filter(from_year: int | None, to_year: int | None) -> str | None:
    """An OpenAlex ``publication_year`` filter value for a year range."""
    if from_year and to_year:
        return f"{from_year}-{to_year}"
    if from_year:
        return f">{from_year - 1}"
    if to_year:
        return f"<{to_year + 1}"
    return None


def search_works(query: str, limit: int = 20, from_year: int | None = None, to_year: int | None = None,
                 work_type: str | None = None,
                 timeout: float = http.DEFAULT_TIMEOUT) -> tuple[list[Record], bool]:
    """Topic search (``search.title_and_abstract=``): ``(records, timed_out)``.

    Raises :class:`BudgetExhausted` when the daily budget is spent, and
    :class:`~bib_curator.http.RequestError` subclasses on other failures.
    """
    filters = []
    years = year_filter(from_year, to_year)
    if years:
        filters.append(f"publication_year:{years}")
    if work_type:
        filters.append(f"type:{work_type}")
    params = {"search.title_and_abstract": query, "per-page": max(1, min(limit, 200)), "select": FIND_FIELDS}
    if filters:
        params["filter"] = ",".join(filters)
    url = f"{API}?{urllib.parse.urlencode(params, safe=':,<>')}"
    try:
        response = http.get(url, service=SERVICE, timeout=timeout, headers={"Accept": "application/json"})
    except http.RateLimitError as error:
        text = (error.body or "").lower()
        if any(word in text for word in ("budget", "credit", "usd", "insufficient")):
            raise BudgetExhausted(str(error), url=error.url, retry_after=error.retry_after,
                                  body=error.body) from None
        raise
    if response.status == 402:
        raise BudgetExhausted(f"GET {response.url}: HTTP 402", url=response.url)
    if not response.ok:
        raise http.StatusError(f"GET {response.url}: HTTP {response.status}", url=response.url,
                               status=response.status)
    try:
        data = response.json() or {}
    except ValueError:
        raise http.StatusError(f"GET {response.url}: unexpected answer", url=response.url,
                               status=response.status) from None
    timed_out = bool((data.get("meta") or {}).get("timed_out"))
    return [work_record(w) for w in data.get("results") or []], timed_out


def work_record(work: dict) -> Record:
    """A :class:`Record` from one OpenAlex work."""
    from .. import bib

    names = [((a.get("author") or {}).get("display_name") or "") for a in work.get("authorships") or []]
    source = ((work.get("primary_location") or {}).get("source") or {})
    doi = (work.get("doi") or "").replace("https://doi.org/", "")
    arxiv_id = ""
    landing = (work.get("primary_location") or {}).get("landing_page_url") or ""
    if "arxiv.org/abs/" in landing:
        arxiv_id = re.sub(r"v\d+$", "", landing.split("arxiv.org/abs/", 1)[1])
    year = work.get("publication_year")
    return Record(
        source=NAME,
        title=work.get("title") or work.get("display_name") or "",
        authors=[bib.family_name(n) for n in names if n],
        venues=[source["display_name"]] if source.get("display_name") else [],
        years=[int(year)] if year else [],
        doi=doi,
        arxiv_id=arxiv_id,
        abstract=abstract_text.from_inverted_index(work.get("abstract_inverted_index")) or "",
        names=[bib.bibtex_name(n) for n in names if n],
        kind=work.get("type") or "",
        citations=work.get("cited_by_count"),
    )

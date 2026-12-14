"""OpenAlex: abstracts (stored as an inverted index) by DOI and by title.

Without ``OPENALEX_API_KEY`` every request from an IP shares a small free
daily budget (about 100 searches); a free key raises it to about 1,000. A
title search cut at 5 s says so with ``meta.timed_out``.
"""

from __future__ import annotations

import urllib.parse

from .. import abstract_text, http, titles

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

"""CORE: abstracts of open-access copies (institutional repositories) by DOI
and by title, through the v3 search API. Works without a key; ``CORE_API_KEY``
is sent as ``Authorization: Bearer`` when present."""

from __future__ import annotations

import urllib.parse

from .. import http, titles

NAME = "CORE"
SERVICE = "core"
CREDENTIAL = "CORE_API_KEY"
API = "https://api.core.ac.uk/v3/search/works/"


def search(query: str, timeout: float = http.DEFAULT_TIMEOUT, limit: int = 5) -> list[dict]:
    url = f"{API}?q={urllib.parse.quote(query)}&limit={limit}"
    response = http.get(url, service=SERVICE, timeout=timeout, headers={"Accept": "application/json"})
    if not response.ok:
        return []
    try:
        return list((response.json() or {}).get("results") or [])
    except (ValueError, AttributeError):
        return []


def abstract_by_doi(doi: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    for work in search(f'doi:"{doi}"', timeout):
        if (work.get("doi") or "").lower() == doi.lower() and work.get("abstract"):
            return work["abstract"]
    return None


def abstract_by_title(title: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    wanted = titles.normalize(title)
    if not wanted:
        return None
    for work in search(f'title:"{wanted}"', timeout):
        if titles.normalize(work.get("title") or "") == wanted and work.get("abstract"):
            return work["abstract"]
    return None

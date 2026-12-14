"""Semantic Scholar: abstracts by DOI / arXiv id and by title.

Anonymous requests are often answered 429; ``S2_API_KEY`` avoids that.
"""

from __future__ import annotations

import urllib.parse

from .. import http, titles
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

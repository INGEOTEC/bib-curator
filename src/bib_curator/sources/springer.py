"""Springer Nature Metadata API: abstracts by DOI (needs ``SPRINGER_API_KEY``,
sent as the ``api_key`` query parameter)."""

from __future__ import annotations

import urllib.parse

from .. import http

NAME = "Springer Nature"
SERVICE = "springer"
CREDENTIAL = "SPRINGER_API_KEY"
API = "https://api.springernature.com/meta/v2/json"


def abstract_by_doi(doi: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    query = urllib.parse.quote(f"doi:{doi}")
    response = http.get(f"{API}?q={query}", service=SERVICE, timeout=timeout,
                        headers={"Accept": "application/json"})
    if not response.ok:
        return None
    try:
        records = (response.json() or {}).get("records") or []
    except (ValueError, AttributeError):
        return None
    if not records:
        return None
    abstract = records[0].get("abstract")
    if isinstance(abstract, dict):  # {"h1": "Abstract", "p": "..."} in some answers
        abstract = abstract.get("p")
        if isinstance(abstract, list):
            abstract = " ".join(str(p) for p in abstract)
    return abstract or None

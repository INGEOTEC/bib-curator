"""Elsevier Abstract Retrieval API: abstracts by DOI (needs ``ELSEVIER_API_KEY``,
sent as the ``X-ELS-APIKey`` header)."""

from __future__ import annotations

import urllib.parse

from .. import http

NAME = "Elsevier"
SERVICE = "elsevier"
CREDENTIAL = "ELSEVIER_API_KEY"
API = "https://api.elsevier.com/content/abstract/doi/"


def abstract_by_doi(doi: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    url = f"{API}{urllib.parse.quote(doi)}?httpAccept=application/json"
    response = http.get(url, service=SERVICE, timeout=timeout, headers={"Accept": "application/json"})
    if not response.ok:
        return None
    try:
        data = response.json() or {}
    except ValueError:
        return None
    return (data.get("abstracts-retrieval-response") or {}).get("coredata", {}).get("dc:description")

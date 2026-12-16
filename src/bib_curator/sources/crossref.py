"""CrossRef: work metadata by DOI (``https://api.crossref.org/works/<doi>``)."""

from __future__ import annotations

import urllib.parse

from .. import http
from . import Record

NAME = "CrossRef"
API = "https://api.crossref.org/works/"


def _years(message: dict) -> list[int]:
    years = []
    for name in ("issued", "published-print", "published-online", "published"):
        parts = (message.get(name) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            year = int(parts[0][0])
            if year not in years:
                years.append(year)
    return years


def parse(data: dict) -> Record:
    """A :class:`Record` from the JSON CrossRef answers for one work."""
    message = data.get("message", data)
    authors, names = [], []
    for author in message.get("author") or []:
        family = author.get("family") or author.get("name") or ""
        authors.append(family)
        given = author.get("given") or ""
        if author.get("family"):
            names.append(f"{family}, {given}" if given else family)
        elif family:
            names.append("{" + family + "}")  # an organisation: keep it as one name
    venues = []
    for name in ("container-title", "short-container-title"):
        for title in message.get(name) or []:
            if title and title not in venues:
                venues.append(title)
    titles = message.get("title") or []
    subtitles = message.get("subtitle") or []
    return Record(
        source=NAME,
        title=titles[0] if titles else "",
        subtitle=subtitles[0] if subtitles else "",
        authors=authors,
        venues=venues,
        years=_years(message),
        doi=message.get("DOI", ""),
        abstract=message.get("abstract") or "",
        names=names,
        kind=message.get("type") or "",
        volume=str(message.get("volume") or ""),
        number=str(message.get("issue") or ""),
        pages=str(message.get("page") or ""),
        publisher=message.get("publisher") or "",
        url=message.get("URL") or "",
        citations=message.get("is-referenced-by-count"),
    )


def fetch(doi: str, timeout: float = http.DEFAULT_TIMEOUT) -> Record | None:
    """The record of ``doi``, or ``None`` when CrossRef does not know it (404)."""
    url = API + urllib.parse.quote(doi, safe="/:;()")
    response = http.get(url, timeout=timeout, headers={"Accept": "application/json"})
    if response.status == 404:
        return None
    if not response.ok:
        raise http.StatusError(f"GET {response.url}: HTTP {response.status}", url=response.url,
                               status=response.status)
    try:
        return parse(response.json())
    except (ValueError, AttributeError, TypeError):
        raise http.StatusError(f"GET {response.url}: unexpected answer", url=response.url,
                               status=response.status) from None


DOI_RA = "https://doi.org/doiRA/"


def registration_agency(doi: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    """The agency that registered ``doi`` (``Crossref``, ``DataCite``, ``OP``, ...).

    ``None`` when the DOI does not exist. Asked only after CrossRef answered
    404, so a DataCite (Zenodo) or EU Publications Office DOI is not reported
    as unknown. (Review fix-1, found on a real project after the fact.)
    """
    url = DOI_RA + urllib.parse.quote(doi, safe="/:;()")
    data = http.get_json(url, timeout=timeout, headers={"Accept": "application/json"})
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0].get("RA") or None
    return None


def abstract_by_doi(doi: str, timeout: float = http.DEFAULT_TIMEOUT) -> str | None:
    """The abstract the publisher deposited at CrossRef (JATS), or ``None``."""
    record = fetch(doi, timeout)
    return (record.abstract or None) if record else None


def search_bibliographic(text: str, rows: int = 5, timeout: float = http.DEFAULT_TIMEOUT) -> list[Record]:
    """The best ``rows`` works for a free-text reference (``query.bibliographic``).

    CrossRef matches the whole citation (authors, title, venue, year) against
    its index, so an unparsed reference can be given as it was written. The
    records are candidates, ranked by CrossRef: it is up to the caller to accept
    one. Raises :class:`~bib_curator.http.RequestError` subclasses on failure.
    """
    query = urllib.parse.urlencode({"query.bibliographic": " ".join(text.split()), "rows": max(1, rows)})
    response = http.get(f"https://api.crossref.org/works?{query}", timeout=timeout,
                        headers={"Accept": "application/json"})
    if not response.ok:
        raise http.StatusError(f"GET {response.url}: HTTP {response.status}", url=response.url,
                               status=response.status)
    try:
        items = (response.json().get("message") or {}).get("items") or []
        return [parse(item) for item in items]
    except (ValueError, AttributeError, TypeError):
        raise http.StatusError(f"GET {response.url}: unexpected answer", url=response.url,
                               status=response.status) from None

"""arXiv: metadata by identifier through the Atom API.

arXiv asks API clients to leave about 3 seconds between requests;
:func:`fetch` waits as needed.
"""

from __future__ import annotations

import re
import time
import urllib.parse
import xml.etree.ElementTree as ET

from .. import bib, http
from . import Record

NAME = "arXiv"
API = "https://export.arxiv.org/api/query"
DELAY = 3.0

_NS = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_last_request: float | None = None


def _wait_turn() -> None:
    global _last_request
    now = time.monotonic()
    if _last_request is not None and now - _last_request < DELAY:
        http._sleep(DELAY - (now - _last_request))
    _last_request = time.monotonic()


def _text(element, path: str) -> str:
    found = element.find(path, _NS)
    return " ".join((found.text or "").split()) if found is not None else ""


def parse(xml_text: str | bytes) -> list[Record]:
    """One :class:`Record` per ``<entry>`` of an arXiv Atom feed."""
    root = ET.fromstring(xml_text)
    records = []
    for entry in root.findall("atom:entry", _NS):
        entry_id = _text(entry, "atom:id")
        match = re.search(r"arxiv\.org/abs/(.+?)(?:v\d+)?$", entry_id)
        if not match:  # an error entry
            continue
        published = _text(entry, "atom:published")
        years = [int(published[:4])] if published[:4].isdigit() else []
        venues = ["arXiv"]
        journal_ref = _text(entry, "arxiv:journal_ref")
        if journal_ref:
            venues.append(journal_ref)
        authors = [bib.family_name(_text(a, "atom:name")) for a in entry.findall("atom:author", _NS)]
        records.append(
            Record(
                source=NAME,
                title=_text(entry, "atom:title"),
                authors=authors,
                venues=venues,
                years=years,
                doi=_text(entry, "arxiv:doi"),
                arxiv_id=match.group(1),
            )
        )
    return records


def fetch(arxiv_id: str, timeout: float = http.DEFAULT_TIMEOUT) -> Record | None:
    """The record of ``arxiv_id``, or ``None`` when arXiv does not know it."""
    _wait_turn()
    url = API + "?" + urllib.parse.urlencode({"id_list": arxiv_id})
    response = http.get(url, timeout=timeout)
    if response.status in (400, 404):
        return None
    if not response.ok:
        raise http.StatusError(f"GET {response.url}: HTTP {response.status}", url=response.url,
                               status=response.status)
    try:
        records = parse(response.body)
    except ET.ParseError:
        raise http.StatusError(f"GET {response.url}: unexpected answer", url=response.url,
                               status=response.status) from None
    return records[0] if records else None

"""A fake HTTP opener for ``review`` and ``resolve``: answers by what is asked, not by exact URL.

Fill ``crossref`` (DOI -> item), ``searches`` (needle in the reference text -> items),
``agencies`` (DOI -> registration agency), ``arxiv`` (id -> (title, first given, first family, year, *other "Given Family" names)),
``arxiv_titles`` (needle -> list of the same), ``openalex`` (needle in the title -> works),
``abstracts`` (DOI -> text) and ``broken`` (DOIs whose doi.org link answers 404).
"""

from __future__ import annotations

import json
import urllib.parse

from bib_curator import http


def cr_item(title, family, given, year, doi, venue, kind="journal-article", subtitle=None, more=()):
    authors = [{"family": family, "given": given}] + [{"family": f, "given": g} for f, g in more]
    item = {"DOI": doi, "title": [title], "author": authors,
            "container-title": [venue], "issued": {"date-parts": [[year]]}, "type": kind,
            "URL": f"https://doi.org/{doi}"}
    if subtitle:
        item["subtitle"] = [subtitle]
    return item


def arxiv_xml(entries):
    body = "".join(
        f"<entry><id>http://arxiv.org/abs/{aid}v1</id><title>{title}</title><published>{year}-05-01T00:00:00Z"
        f"</published><summary>{'An abstract that is long enough to count as a real abstract. ' * 3}</summary>"
        + "".join(f"<author><name>{name}</name></author>" for name in [f"{given} {family}", *more])
        + "</entry>"
        for aid, (title, given, family, year, *more) in entries.items())
    return ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom" '
            'xmlns:arxiv="http://arxiv.org/schemas/atom">' + body + "</feed>").encode()


class FakeWeb:
    def __init__(self):
        self.crossref: dict[str, dict] = {}
        self.searches: list[tuple[str, list[dict]]] = []
        self.agencies: dict[str, str] = {}
        self.arxiv: dict[str, tuple] = {}
        self.arxiv_titles: list[tuple[str, dict]] = []
        self.openalex: list[tuple[str, list[dict]]] = []
        self.abstracts: dict[str, str] = {}
        self.broken: set[str] = set()
        self.failing: dict[str, object] = {}  # URL prefix -> "timeout" or a status code
        self.requests: list[tuple[str, str]] = []

    def urls(self, prefix: str = ""):
        return [url for _, url in self.requests if url.startswith(prefix)]

    @staticmethod
    def _json(data, status=200):
        return http.Response(status=status, body=json.dumps(data).encode())

    def __call__(self, request, timeout, follow_redirects):
        method, url = request.get_method(), request.full_url
        self.requests.append((method, url))
        for prefix, how in self.failing.items():
            if (prefix[1:] in url) if prefix.startswith("~") else url.startswith(prefix):
                if how == "timeout":
                    raise TimeoutError("timed out")
                return http.Response(status=how)
        parts = urllib.parse.urlsplit(url)
        query = urllib.parse.parse_qs(parts.query)
        base = f"{parts.scheme}://{parts.netloc}{parts.path}"

        if base.startswith("https://doi.org/doiRA/"):
            doi = urllib.parse.unquote(base[len("https://doi.org/doiRA/"):])
            agency = self.agencies.get(doi)
            return self._json([{"DOI": doi, "RA": agency}] if agency else [{"DOI": doi, "status": "DOI does not exist"}])
        if base.startswith("https://doi.org/"):
            doi = urllib.parse.unquote(base[len("https://doi.org/"):])
            return http.Response(status=404 if doi in self.broken else 302)
        if base == "https://api.crossref.org/works":
            text = query.get("query.bibliographic", [""])[0]
            for needle, items in self.searches:
                if needle in text:
                    return self._json({"message": {"items": items}})
            return self._json({"message": {"items": []}})
        if base.startswith("https://api.crossref.org/works/"):
            doi = urllib.parse.unquote(base[len("https://api.crossref.org/works/"):])
            if doi in self.crossref:
                return self._json({"message": self.crossref[doi]})
            return http.Response(status=404)
        if base == "https://export.arxiv.org/api/query":
            if "id_list" in query:
                wanted = query["id_list"][0]
                found = {k: v for k, v in self.arxiv.items() if k == wanted}
                return http.Response(status=200, body=arxiv_xml(found))
            text = query.get("search_query", [""])[0]
            for needle, entry in self.arxiv_titles:
                if needle in text.lower():
                    return http.Response(status=200, body=arxiv_xml(entry))
            return http.Response(status=200, body=arxiv_xml({}))
        if base == "https://api.openalex.org/works":
            text = query.get("search.title", [""])[0]
            for needle, works in self.openalex:
                if needle in text.lower():
                    return self._json({"results": works})
            return self._json({"results": []})
        if base.startswith("https://api.openalex.org/works/doi:"):
            doi = urllib.parse.unquote(base[len("https://api.openalex.org/works/doi:"):])
            if doi in self.abstracts:
                words = self.abstracts[doi].split()
                return self._json({"abstract_inverted_index": {w: [i] for i, w in enumerate(words)}})
            return http.Response(status=404)
        if method == "HEAD" and base.startswith("https://arxiv.org/abs/"):
            return http.Response(status=200)
        return http.Response(status=404)

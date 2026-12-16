"""``verify-links``: every cited entry must have a ``doi`` or ``url`` that resolves.

Ported from ``check_bib_links.py`` (INGEOTEC/LegalIA-overleaf, ``scripts/``
at d4e955b). For each entry cited in the ``.tex``:

- without ``doi`` or ``url``: reported as ``no-identifier``;
- with a ``doi``: a request to https://doi.org/<doi> **without** following
  the redirect (doi.org redirecting to the publisher already proves the DOI
  is registered; several publishers reject automated clients and would say
  nothing about the DOI). These requests identify as bib-curator;
- with only a ``url``: HEAD (and GET if the server refuses HEAD), following
  redirects, with a browser User-Agent because some sites reject bots.

A 2xx or 3xx status counts as resolved. Prints a table (status, key,
identifier) and exits with 1 if a cited entry is missing from the ``.bib``,
has no identifier, or does not resolve.
"""

from __future__ import annotations

import argparse

from .. import bib, http
from . import _common

HELP = "check that every cited entry has a doi or url that resolves"

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0 Safari/537.36"
)
NOT_IN_BIB = "not-in-bib"
NO_IDENTIFIER = "no-identifier"
# Statuses after which a refused HEAD is retried as GET.
RETRY_WITH_GET = (403, 405, 406, 429, 501)


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "verify-links", help=HELP, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _common.add_files(parser)
    _common.add_timeout(parser)
    parser.set_defaults(func=run)
    return parser


def status_of(url: str, timeout: float, follow: bool, browser: bool):
    """HTTP status of ``url`` (int), or ``"error: <reason>"``: HEAD, then GET if refused."""
    last = None
    for method in ("HEAD", "GET"):
        try:
            response = http.request(
                url, method=method, timeout=timeout, retries=0, follow_redirects=follow,
                user_agent_override=BROWSER_USER_AGENT if browser else None,
            )
            code = response.status
        except http.ConnectionFailed as error:
            last = f"error: {error.reason}"
            continue
        except http.StatusError as error:  # 429 and 5xx
            code = error.status
        last = code
        if 200 <= code < 400 or code not in RETRY_WITH_GET:
            return code
    return last


def check_entries(entries: dict, keys, timeout: float):
    """Rows ``(key, identifier, status, ok)`` for every cited key, sorted."""
    rows = []
    for key in sorted(keys):
        entry = entries.get(key)
        if entry is None:
            rows.append((key, "", NOT_IN_BIB, False))
            continue
        if entry.get("doi"):
            doi = bib.clean_field(entry["doi"])
            identifier = "doi:" + doi
            url, follow, browser = "https://doi.org/" + doi, False, False
        elif entry.get("url"):
            identifier = url = bib.clean_field(entry["url"])
            follow, browser = True, True
        else:
            rows.append((key, "", NO_IDENTIFIER, False))
            continue
        code = status_of(url, timeout, follow, browser)
        ok = isinstance(code, int) and 200 <= code < 400
        rows.append((key, identifier, str(code), ok))
    return rows


def check(tex, bib_path, timeout: float) -> int:
    keys = bib.extract_cited_keys(tex, bib_path)
    entries = {entry["ID"]: entry for entry in bib.load_bibliography(bib_path).entries}
    rows = check_entries(entries, keys, timeout)

    width = max((len(key) for key, *_ in rows), default=3)
    for key, identifier, status, ok in rows:
        print(f"{'ok ' if ok else 'BAD'} {key:<{width}}  {status:<17}  {identifier}")
    bad = [row for row in rows if not row[3]]
    print(f"\n{len(rows)} cited entries: {len(rows) - len(bad)} resolve, "
          f"{sum(1 for r in bad if r[2] == NO_IDENTIFIER)} without identifier, "
          f"{sum(1 for r in bad if r[2] != NO_IDENTIFIER)} fail or are missing")
    return 1 if bad else 0


def run(args) -> int:
    config = _common.load(args)
    timeout = _common.timeout(args, config)
    status = 0
    for manuscript in _common.manuscripts(args, config):
        status = max(status, check(manuscript.tex, manuscript.bib, timeout))
    return status

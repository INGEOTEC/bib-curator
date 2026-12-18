"""``verify-metadata``: cited entries must match CrossRef or arXiv.

For each entry cited in the ``.tex`` that has a DOI (checked against
CrossRef) or an arXiv id (from ``eprint``, an arXiv ``url``, or a
``10.48550/arXiv.*`` DOI; checked against the arXiv API), compare:

- **title** (normalised: case, accents, LaTeX, punctuation);
- **authors**, family names, in order (a trailing ``and others`` only
  checks the names written);
- **venue**: ``journal`` or ``booktitle`` against the container title;
- **year**.

Each mismatch is reported as its own finding (key, field, ours, source's).
Entries with neither identifier are reported as skipped. Exits with 1 if
there is any finding or an entry could not be checked. Nothing is changed:
which side is right is a human decision.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from typing import NamedTuple

from .. import bib, http, titles
from ..sources import Record, arxiv, crossref
from . import _common

HELP = "check title, authors, venue and year of cited entries against CrossRef/arXiv"


@dataclass
class Finding:
    key: str
    field: str
    ours: str
    theirs: str
    source: str


class Note(NamedTuple):
    """An entry that was not compared, and why (an error or a skip)."""

    key: str
    reason: str


@dataclass
class Report:
    """What :func:`verify` found for the cited entries of a document."""

    cited: int = 0  # keys cited in the document
    checked: int = 0  # entries compared with a source
    findings: list[Finding] = field(default_factory=list)
    errors: list[Note] = field(default_factory=list)  # a service could not answer
    skipped: list[Note] = field(default_factory=list)  # not in the .bib, or no DOI/arXiv id

    @property
    def ok(self) -> bool:
        return not self.findings and not self.errors


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "verify-metadata", help=HELP, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _common.add_files(parser)
    _common.add_timeout(parser)
    parser.set_defaults(func=run)
    return parser


def _same_family(a: str, b: str) -> bool:
    na, nb = titles.normalize(a), titles.normalize(b)
    if not na or not nb:
        return False
    return na == nb or na.endswith(" " + nb) or nb.endswith(" " + na)


def _venue_matches(ours: str, record: Record) -> bool:
    mine = titles.normalize(ours)
    if record.source == arxiv.NAME and "arxiv" in mine:
        return True
    for venue in record.venues:
        theirs = titles.normalize(venue)
        if theirs and (mine == theirs or mine in theirs or theirs in mine):
            return True
    return False


def compare(entry: dict, record: Record) -> list[Finding]:
    """The mismatches between an entry and the source's record."""
    key, src = entry["ID"], record.source
    found = []

    # CrossRef keeps subtitles apart: either the title alone or title plus
    # subtitle may be what the entry cites (review fix-1, found on a real
    # project after the fact).
    if not (titles.same_title(entry.get("title"), record.title)
            or (record.subtitle and titles.same_title(entry.get("title"), record.full_title))):
        found.append(Finding(key, "title", entry.get("title", ""), record.full_title, src))

    ours = bib.family_names(entry)
    compared = ours
    if ours and titles.normalize(ours[-1]) == "others":
        compared = ours[:-1]
        theirs_cmp = record.authors[: len(compared)]
    else:
        theirs_cmp = record.authors
    if record.authors and (
        len(compared) != len(theirs_cmp)
        or not all(_same_family(a, b) for a, b in zip(compared, theirs_cmp))
    ):
        found.append(Finding(key, "authors", "; ".join(ours), "; ".join(record.authors), src))

    venue = entry.get("journal") or entry.get("booktitle") or ""
    if venue and record.venues and not _venue_matches(venue, record):
        found.append(Finding(key, "venue", venue, " | ".join(record.venues), src))

    year = bib.year_of(entry)
    if year and record.years and year not in record.years:
        found.append(Finding(key, "year", str(entry.get("year", "")),
                             "/".join(str(y) for y in record.years), src))
    return found


def verify(keys, entries: dict, timeout: float) -> Report:
    """Compare every cited entry that has a DOI or arXiv id with its source.

    ``keys`` are the cited keys, in order; ``entries`` is ``{key: entry}``.
    Nothing is printed.
    """
    report = Report(cited=len(keys))
    findings, skipped, errors = report.findings, report.skipped, report.errors

    for key in keys:
        entry = entries.get(key)
        if entry is None:
            skipped.append(Note(key, "not in the .bib"))
            continue
        arxiv_id = bib.arxiv_id_of(entry)
        doi = bib.doi_of(entry)
        if doi and not doi.lower().startswith("10.48550/"):
            service, fetch, ident = crossref.NAME, crossref.fetch, doi
        elif arxiv_id:
            service, fetch, ident = arxiv.NAME, arxiv.fetch, arxiv_id
        else:
            skipped.append(Note(key, "no DOI or arXiv id"))
            continue
        try:
            record = fetch(ident, timeout=timeout)
        except http.RequestError as error:
            errors.append(Note(key, http.explain(error, service)))
            continue
        if record is None:
            # A DOI CrossRef does not know may be registered elsewhere
            # (DataCite for Zenodo, OP for the EU): skipped, not a finding.
            # Review fix-1, found on a real project after the fact.
            agency = None
            if service == crossref.NAME:
                try:
                    agency = crossref.registration_agency(ident, timeout=timeout)
                except http.RequestError:
                    agency = None
            if agency and agency.lower() != "crossref":
                skipped.append(Note(key, f"DOI registered with {agency}, not CrossRef"))
            else:
                findings.append(Finding(key, "identifier", ident, "not found", service))
            continue
        report.checked += 1
        findings.extend(compare(entry, record))
    return report


def check(tex, bib_path, timeout: float) -> int:
    keys = bib.extract_cited_keys_in_order(tex, bib_path)
    entries = bib.load_bibliography(bib_path).entries_dict
    report = verify(keys, entries, timeout)

    for f in report.findings:
        print(f"MISMATCH {f.key}  {f.field}")
        print(f"    ours:    {' '.join(f.ours.split())}")
        print(f"    {f.source + ':':<8} {' '.join(f.theirs.split())}")
    for key, why in report.errors:
        print(f"ERROR    {key}  {why}")
    for key, why in report.skipped:
        print(f"skipped  {key}  ({why})")
    print(f"\n{len(keys)} cited entries: {report.checked} checked, {len(report.findings)} finding(s), "
          f"{len(report.errors)} could not be checked, {len(report.skipped)} skipped")
    return 0 if report.ok else 1


def run(args) -> int:
    config = _common.load(args)
    timeout = _common.timeout(args, config)
    status = 0
    for manuscript in _common.manuscripts(args, config):
        status = max(status, check(manuscript.tex, manuscript.bib, timeout))
    return status

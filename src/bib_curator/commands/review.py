"""``review``: resolve, verify and report the plain-text bibliography of a document.

For a manuscript whose bibliography is a plain-text list (a submission received
for review and converted from PDF to markdown, say). It reads ``DOCUMENT`` like
``bib-curator references`` does and, for every reference:

1. **finds** it: by DOI (CrossRef; a DOI of another agency such as DataCite is
   ``unverified-metadata``; a DOI nobody knows is ``not-found`` and is not
   searched by title), by arXiv id, or, with neither, by title (CrossRef, then
   OpenAlex, then arXiv) accepting a candidate only when its title, year (+-1)
   and first author match;
2. **checks the link** of what was found (the DOI at doi.org without following
   the redirect, or the URL), as ``verify-links`` does;
3. **compares what the manuscript says** (family names, title, venue, year)
   with the source's record, as ``verify-metadata`` does;
4. **writes a .bib** (default ``<document stem>.bib`` next to the document) with
   one entry per reference found, built from the source's record, each under a
   ``% [N] <text>`` comment; the references not found go at the end as
   ``% NOT FOUND [N] <text>`` comments, never as invented entries. Abstracts are
   filled in with the ``abstracts`` chain unless ``--no-abstracts``;
5. **reports** each reference as ``verified``, ``mismatch``, ``broken-link``,
   ``unverified-metadata``, ``not-found`` or ``error`` (a service that did not
   answer; the run goes on), then a "Not found" block with the original text of
   each reference that could not be found, what was tried and the best rejected
   candidate.

Exits 0 when no reference is ``not-found``, ``mismatch``, ``broken-link`` or
``error``; 1 otherwise; 2 on a usage error (no references section, a ``.bib``
that already exists without ``--overwrite``: checked before any request).
Needs no ``.bib-curator.json``; when there is one, ``timeout`` and ``sources``
are used. Nothing in the document is changed.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .. import UsageError, abstract_text, bib, entry_builder, http
from .. import references as refs
from .. import resolve as resolver
from ..sources import Record, arxiv
from . import _common, abstracts, verify_links, verify_metadata

HELP = "resolve, verify and report the plain-text bibliography of a document, writing a .bib"

VERIFIED = "verified"
MISMATCH = "mismatch"
BROKEN_LINK = "broken-link"
UNVERIFIED = resolver.UNVERIFIED
NOT_FOUND = resolver.NOT_FOUND
ERROR = resolver.ERROR
STATUSES = (VERIFIED, MISMATCH, BROKEN_LINK, UNVERIFIED, NOT_FOUND, ERROR)
FAILING = (MISMATCH, BROKEN_LINK, NOT_FOUND, ERROR)


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "review", help=HELP, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("document", help="markdown or text file with a plain-text bibliography")
    parser.add_argument("--out", metavar="BIB", help="where to write the .bib (default: <document stem>.bib "
                        "next to the document)")
    parser.add_argument("--overwrite", action="store_true", help="replace the .bib if it already exists")
    parser.add_argument("--no-abstracts", action="store_true", help="do not fill in abstracts")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    _common.add_timeout(parser)
    parser.set_defaults(func=run)
    return parser


@dataclass
class Outcome:
    """What happened to one reference."""

    reference: refs.Reference
    status: str = NOT_FOUND
    key: str = ""
    source: str = ""
    reason: str = ""
    tried: list[str] = field(default_factory=list)
    best: dict | None = None
    findings: list[verify_metadata.Finding] = field(default_factory=list)
    link: dict | None = None  # {"identifier": ..., "status": ...}
    abstract: str | None = None  # the source of the abstract, when one was filled in
    entry: dict | None = None  # the generated .bib entry
    doi: str = ""  # of an ``unverified-metadata`` reference

    def to_dict(self) -> dict:
        ref = self.reference
        return {
            "number": ref.number, "inferred": ref.inferred, "status": self.status,
            "key": self.key or None, "source": self.source or None, "raw": ref.raw,
            "reason": self.reason or None, "tried": self.tried, "best_candidate": self.best,
            "findings": [asdict(f) for f in self.findings], "link": self.link, "abstract": self.abstract,
            "doi": self.doi or None,
        }


def manuscript_entry(ref: refs.Reference, key: str) -> dict:
    """The reference as the manuscript wrote it, as a ``.bib`` entry for ``compare``.

    Each family name goes in braces so that ``Lopez Garcia`` stays one name."""
    names = ["{" + name + "}" for name in ref.authors] + (["others"] if ref.et_al else [])
    entry = {"ENTRYTYPE": "misc", "ID": key, "author": " and ".join(names)}
    if ref.title:
        entry["title"] = ref.title
    if ref.venue:
        entry["journal"] = ref.venue
    if ref.year:
        entry["year"] = str(ref.year)
    return entry


def compare_with_manuscript(ref: refs.Reference, key: str, record: Record) -> list[verify_metadata.Finding]:
    """The mismatches between what the manuscript wrote and the source's record.

    Fields the parser could not read are not a discrepancy of the manuscript and
    are left out."""
    findings = verify_metadata.compare(manuscript_entry(ref, key), record)
    findings = [f for f in findings if f.ours.strip()]
    if record.source == arxiv.NAME and len(record.venues) < 2:
        # arXiv does not say where a paper was published (only a journal_ref does):
        # a venue that is not "arXiv" is not a discrepancy.
        findings = [f for f in findings if f.field != "venue"]
    return findings


def check_link(entry: dict, timeout: float) -> dict | None:
    """The link of an entry checked like ``verify-links`` (``None``: nothing to check)."""
    _, identifier, status, ok = verify_links.check_entries({entry["ID"]: entry}, [entry["ID"]], timeout)[0]
    if status == verify_links.NO_IDENTIFIER:
        return None
    return {"identifier": identifier, "status": status, "ok": ok}


def process(ref: refs.Reference, keys: list[str], args, timeout: float, order, abstract_report,
            disabled: set[str]) -> Outcome:
    """Resolve and check one reference."""
    resolution = resolver.resolve(ref, timeout, disabled)
    outcome = Outcome(ref, status=resolution.status, source=resolution.source, reason=resolution.reason,
                      tried=resolution.tried, best=resolution.best)
    if resolution.status == resolver.UNVERIFIED:
        outcome.doi = resolution.doi
        outcome.link = check_link({"ID": "doi", "doi": resolution.doi}, timeout)
        outcome.status = BROKEN_LINK if outcome.link and not outcome.link["ok"] else UNVERIFIED
        return outcome
    if resolution.status != resolver.FOUND:
        return outcome

    record = resolution.record
    entry = entry_builder.entry_from_record(record)
    outcome.key = entry_builder.assign_key(entry, keys)
    keys.append(outcome.key)
    outcome.findings = compare_with_manuscript(ref, outcome.key, record)
    outcome.link = check_link(entry, timeout)
    if not args.no_abstracts:
        text, source = abstracts.find_abstract(entry, order, timeout, abstract_report)
        if text:
            entry["abstract"] = abstract_text.latex_escape(text)
            outcome.abstract = source
    outcome.entry = entry
    if outcome.link and not outcome.link["ok"]:
        outcome.status = BROKEN_LINK
    elif outcome.findings:
        outcome.status = MISMATCH
    else:
        outcome.status = VERIFIED
    return outcome


def render_bib(outcomes: list[Outcome], document: str) -> str:
    today = datetime.date.today().isoformat()
    parts = [f"% Generated by bib-curator review from {Path(document).name} on {today}.\n"
             "% One entry per reference found, built from the source's record; the references that "
             "could not be found are comments at the end.\n"]
    for outcome in outcomes:
        if outcome.entry is None:
            continue
        ref = outcome.reference
        parts.append(f"\n% [{ref.number}] {ref.raw[:200]}\n" + bib.format_entry(outcome.entry).strip("\n") + "\n")
    tail = []
    for outcome in outcomes:
        ref = outcome.reference
        if outcome.status == NOT_FOUND:
            tail.append(f"% NOT FOUND [{ref.number}] {ref.raw}\n")
        elif outcome.status in (UNVERIFIED, ERROR) and outcome.entry is None:
            label = "UNVERIFIED METADATA" if outcome.status == UNVERIFIED else "NOT CHECKED"
            tail.append(f"% {label} [{ref.number}] {ref.raw}\n")
        elif outcome.status == BROKEN_LINK and outcome.entry is None:
            tail.append(f"% UNVERIFIED METADATA [{ref.number}] {ref.raw}\n")
    if tail:
        parts.append("\n" + "".join(tail))
    return "".join(parts)


def write_atomically(path: Path, text: str) -> None:
    handle, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(name, path)
    except BaseException:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def _one_line(text: str) -> str:
    return " ".join((text or "").split())


def render_report(extraction: refs.Extraction, outcomes: list[Outcome], out_path: Path | None,
                  notes: list[str]) -> str:
    section = extraction.section
    lines = [f'review: lines {section.start}-{section.end} of {extraction.path} (heading "{section.heading}"), '
             f"{len(outcomes)} references"]
    for outcome in outcomes:
        ref = outcome.reference
        number = f"[{ref.number}]{'*' if ref.inferred else ''}"
        detail = outcome.source or "-"
        if outcome.status in (NOT_FOUND, ERROR):
            detail = _one_line(outcome.reason) or "-"
        lines.append(f"{number:<6} {outcome.status:<19} {outcome.key or '-':<34} {detail}")
        for finding in outcome.findings:
            lines.append(f"       MISMATCH {finding.field}")
            lines.append(f"           ours:    {_one_line(finding.ours)}")
            lines.append(f"           {finding.source + ':':<8} {_one_line(finding.theirs)}")
        if outcome.link and not outcome.link["ok"]:
            lines.append(f"       BROKEN LINK {outcome.link['identifier']}: {outcome.link['status']}")
        if outcome.status == UNVERIFIED:
            lines.append(f"       {_one_line(outcome.reason)}")

    for title, status in (("Not found", NOT_FOUND), ("Errors (not checked)", ERROR)):
        group = [o for o in outcomes if o.status == status]
        if not group:
            continue
        lines.append("")
        lines.append(f"{title} ({len(group)}):")
        for outcome in group:
            ref = outcome.reference
            lines.append(f"[{ref.number}] {ref.raw}")
            lines.append(f"    reason: {_one_line(outcome.reason)}")
            if outcome.tried:
                lines.append(f"    tried: {'; '.join(outcome.tried)}")
            if outcome.best:
                best = outcome.best
                year = f" ({best['year']})" if best.get("year") else ""
                doi = f", doi:{best['doi']}" if best.get("doi") else ""
                lines.append(f"    best candidate: {_one_line(best['title'])}{year}{doi} [{best['source']}], "
                             f"rejected: {best['reason']}")

    counts = Counter(o.status for o in outcomes)
    lines.append("")
    lines.append(f"{len(outcomes)} references: " + ", ".join(f"{counts[s]} {s}" for s in STATUSES))
    if out_path is not None:
        found = sum(1 for o in outcomes if o.entry is not None)
        filled = sum(1 for o in outcomes if o.abstract)
        lines.append(f"{found} entries written to {out_path} ({filled} with an abstract)")
    if notes:
        lines.append("")
        lines.append("Notes:")
        lines.extend(f"- {note}" for note in notes)
    return "\n".join(lines)


def render_json(extraction: refs.Extraction, outcomes: list[Outcome], out_path: Path | None,
                notes: list[str]) -> str:
    counts = Counter(o.status for o in outcomes)
    data = {
        "section": {**extraction.section.to_dict(), "path": extraction.path},
        "bib": str(out_path) if out_path else None,
        "references": [o.to_dict() for o in outcomes],
        "totals": {"references": len(outcomes), **{s: counts[s] for s in STATUSES}},
        "notes": notes,
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def run(args) -> int:
    config = _common.load(args)
    timeout = _common.timeout(args, config)
    extraction = refs.extract(args.document)  # a UsageError (exit 2) when there is no section
    if not extraction.references:
        raise UsageError(f"the references section of {args.document} "
                         f"(lines {extraction.section.start}-{extraction.section.end}) has no entries")
    out_path = Path(args.out) if args.out else Path(args.document).with_suffix(".bib")
    if out_path.exists() and not args.overwrite:
        raise UsageError(f"{out_path} already exists; choose another file with --out or replace it with --overwrite")
    order = abstracts.source_order(None, config.sources)

    abstract_report = abstracts.Report()
    disabled: set[str] = set()
    keys: list[str] = []
    outcomes = []
    total = len(extraction.references)
    for index, ref in enumerate(extraction.references, 1):
        print(f"review: [{ref.number}] ({index}/{total})", file=sys.stderr, flush=True)
        try:
            outcome = process(ref, keys, args, timeout, order, abstract_report, disabled)
        except http.RequestError as error:  # a failure the resolver did not catch (links, abstracts)
            outcome = Outcome(ref, status=ERROR, reason=http.explain(error, "the network"))
        outcomes.append(outcome)

    write_atomically(out_path, render_bib(outcomes, args.document))
    notes = abstract_report.lines(any_missing=False)
    if disabled:
        notes.append("services that refused requests (429) and were not asked again: " + ", ".join(sorted(disabled)))
    if args.json:
        print(render_json(extraction, outcomes, out_path, notes))
    else:
        print(render_report(extraction, outcomes, out_path, notes))
    return 1 if any(o.status in FAILING for o in outcomes) else 0

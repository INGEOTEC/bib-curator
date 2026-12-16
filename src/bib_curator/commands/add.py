"""``add``: append verified entries from DOIs or arXiv ids.

Only identifiers are accepted: a DOI (``10.xxxx/...``, ``doi:...`` or a
``https://doi.org/...`` link) or an arXiv id (``2101.00001``, ``arXiv:2101.00001v2``,
``hep-th/9901001``, an ``arxiv.org/abs/...`` link, or a ``10.48550/arXiv.*`` DOI).
For each one:

1. the metadata is fetched from CrossRef (DOI) or arXiv (arXiv id) and turned
   into a BibTeX entry (see :mod:`bib_curator.entry_builder` for the type
   mapping); titles keep the source's spelling;
2. the key is ``LastnameYearFirstwordLastword`` (first author's family name,
   year, first and last significant words of the title; see
   :func:`bib_curator.entry_builder.expected_key`), with a suffix ``a``, ``b``,
   ... when a different work already has it;
3. a duplicate is refused: the same DOI or arXiv id already in the ``.bib``,
   or the same key for the same work;
4. the entry is checked like ``verify-metadata`` (against the record it was
   built from) and like ``verify-links`` (its DOI must resolve at doi.org, or
   its arXiv page must answer); an entry that fails is not added;
5. its abstract is filled with the ``abstracts`` chain when a source has one;
6. it is appended at the end of the ``.bib``, after everything already there.

The block at the end of the ``.bib``
------------------------------------

Every added entry goes at the end of the file, below a one-line comment::

    % Added for <reason>; verified against <CrossRef|arXiv> on <YYYY-MM-DD>
    @article{Lastname2024FirstLast,
      ...
    }

``<reason>`` is the required ``--reason`` (an issue such as ``#12``, or a few
words), the source is where the metadata was verified, and the date is the
day of the run (local time). Existing entries are never changed, reordered,
deleted or renamed: the file is only appended to, so ``guard`` passes after
``add``. ``--dry-run`` prints the blocks without writing.
"""

from __future__ import annotations

import argparse
import datetime
import re
import sys

from .. import UsageError, abstract_text, bib, http, titles
from .. import entry_builder
from ..sources import arxiv, crossref
from . import _common, abstracts, verify_links, verify_metadata

HELP = "append verified entries from DOIs or arXiv ids, with a reason"

_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ARXIV_RE = re.compile(r"^(\d{4}\.\d{4,5}|[a-z\-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?$", re.IGNORECASE)


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "add", help=HELP, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("identifiers", nargs="+", metavar="DOI_OR_ARXIV_ID",
                        help="DOIs and arXiv ids (no titles, no find result numbers)")
    parser.add_argument("--reason", required=True,
                        help="why the entries are added (e.g. an issue: '#12'); written in the .bib comment")
    parser.add_argument("--bib", help=".bib to append to (default: the .bib of .bib-curator.json, "
                        "when it names exactly one)")
    parser.add_argument("--dry-run", action="store_true", help="print the entries without writing")
    _common.add_timeout(parser)
    parser.set_defaults(func=run)
    return parser


def parse_identifier(text: str) -> tuple[str, str]:
    """``("doi", doi)`` or ``("arxiv", id)``; anything else is a :class:`UsageError`."""
    value = text.strip()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value, flags=re.IGNORECASE)
    value = re.sub(r"^doi:\s*", "", value, flags=re.IGNORECASE)
    link = re.match(r"^https?://(?:www\.|export\.)?arxiv\.org/(?:abs|pdf)/(.+?)(?:\.pdf)?$", value, re.IGNORECASE)
    if link:
        value = link.group(1)
    arxiv_doi = re.match(r"^10\.48550/arxiv\.(.+)$", value, re.IGNORECASE)
    if arxiv_doi:
        value = arxiv_doi.group(1)
    value_no_prefix = re.sub(r"^arxiv:\s*", "", value, flags=re.IGNORECASE)
    match = _ARXIV_RE.match(value_no_prefix)
    if match:
        return "arxiv", match.group(1)
    if _DOI_RE.match(value):
        return "doi", value
    raise UsageError(
        f"{text!r} is not a DOI or an arXiv id; add takes only identifiers "
        "(use 'bib-curator find' to look one up)"
    )


def target_bib(args, config):
    if args.bib:
        return args.bib
    bibs = sorted({str(m.bib) for m in config.manuscripts})
    if len(bibs) == 1:
        return bibs[0]
    if not bibs:
        raise UsageError(_common.NOT_CONFIGURED)
    raise UsageError(f"several .bib files in .bib-curator.json ({', '.join(bibs)}); choose one with --bib")


def link_ok(entry: dict, timeout: float) -> tuple[bool, str]:
    """Check the entry's identifier like ``verify-links``."""
    rows = verify_links.check_entries({entry["ID"]: entry}, [entry["ID"]], timeout)
    _, identifier, status, ok = rows[0]
    return ok, f"{identifier}: {status}"


def run(args) -> int:
    config = _common.load(args)
    timeout = _common.timeout(args, config)
    reason = " ".join(args.reason.split())
    if not reason:
        raise UsageError("--reason must say why the entries are added (e.g. '#12')")
    parsed = [parse_identifier(text) for text in args.identifiers]  # all or nothing
    bib_path = target_bib(args, config)

    try:
        existing = bib.load_bibliography(bib_path).entries
    except FileNotFoundError:
        raise UsageError(f"{bib_path} does not exist") from None
    keys = [e["ID"] for e in existing]
    dois = {bib.doi_of(e).lower(): e["ID"] for e in existing if bib.doi_of(e)}
    arxiv_ids = {bib.arxiv_id_of(e).lower(): e["ID"] for e in existing if bib.arxiv_id_of(e)}
    by_key = {e["ID"].lower(): e for e in existing}

    order = abstracts.source_order(None, config.sources)
    report = abstracts.Report()
    today = datetime.date.today().isoformat()
    blocks = []
    failed = 0

    for (kind, ident), text in zip(parsed, args.identifiers):
        label = f"{'DOI' if kind == 'doi' else 'arXiv'} {ident}"
        if kind == "doi" and ident.lower() in dois:
            print(f"refused  {label}: already in {bib_path} as {dois[ident.lower()]}")
            failed += 1
            continue
        if kind == "arxiv" and ident.lower() in arxiv_ids:
            print(f"refused  {label}: already in {bib_path} as {arxiv_ids[ident.lower()]}")
            failed += 1
            continue

        service = crossref if kind == "doi" else arxiv
        try:
            record = service.fetch(ident, timeout=timeout)
        except http.RequestError as error:
            print(f"failed   {label}: {http.explain(error, service.NAME)}")
            failed += 1
            continue
        if record is None:
            print(f"failed   {label}: {service.NAME} does not know it")
            failed += 1
            continue
        if kind == "doi" and record.doi and record.doi.lower() != ident.lower():
            ident = record.doi
        if kind == "doi" and record.doi and record.doi.lower() in dois:
            print(f"refused  {label}: already in {bib_path} as {dois[record.doi.lower()]}")
            failed += 1
            continue

        entry = entry_builder.entry_from_record(record)
        base = entry_builder.assign_key(dict(entry), [])
        same = by_key.get(base.lower())
        if same is not None and titles.same_title(same.get("title"), entry.get("title")):
            print(f"refused  {label}: already in {bib_path} as {same['ID']} (same key and title)")
            failed += 1
            continue
        key = entry_builder.assign_key(entry, keys)

        findings = verify_metadata.compare(entry, record)
        if findings:
            fields = ", ".join(f.field for f in findings)
            print(f"failed   {label}: the built entry does not match {record.source} ({fields})")
            failed += 1
            continue
        ok, link = link_ok(entry, timeout)
        if not ok:
            print(f"failed   {label}: its link does not resolve ({link}); not added")
            failed += 1
            continue

        text_found, source = abstracts.find_abstract(entry, order, timeout, report)
        if text_found:
            entry["abstract"] = abstract_text.latex_escape(text_found)

        comment = f"Added for {reason}; verified against {record.source} on {today}"
        blocks.append((comment, entry))
        keys.append(key)
        by_key[key.lower()] = entry
        if entry.get("doi"):
            dois[entry["doi"].lower()] = key
        if record.arxiv_id and kind == "arxiv":
            arxiv_ids[record.arxiv_id.lower()] = key
        print(f"{'would add' if args.dry_run else 'added':<8} {key}  ({label}; abstract: {source or 'none found'})")

    if blocks:
        if args.dry_run:
            print()
            for comment, entry in blocks:
                print(f"% {comment}")
                print(bib.format_entry(entry).strip("\n"))
                print()
        else:
            bib.append_entries(bib_path, blocks)
            print(f"\n{len(blocks)} entr{'y' if len(blocks) == 1 else 'ies'} appended to {bib_path}")
    notes = report.lines(any_missing=False)
    if notes:
        print("\nNotes:")
        for line in notes:
            print(f"- {line}")
    sys.stdout.flush()
    return 1 if failed else 0

"""``references``: find and parse the plain-text bibliography of a document.

For a manuscript whose bibliography is a plain-text list (a submission converted
from PDF to markdown, say) instead of a ``.bib``. Reads ``DOCUMENT`` (``.md``,
``.markdown``, ``.txt`` or any UTF-8 text file), finds the ``References``
section, splits it into entries and extracts from each one the identifiers it
carries (DOI, arXiv id, URL), year, family names, title and venue.

Needs no ``.bib-curator.json`` and makes no network request. Exits 0 when it
found at least one reference, 2 when there is no references section or it is
empty.
"""

from __future__ import annotations

import argparse
import json

from .. import UsageError
from ..references import Extraction, extract

HELP = "find and parse the plain-text bibliography of a document (offline)"


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "references",
        help=HELP,
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("document", help="markdown or text file with a plain-text bibliography")
    parser.add_argument("--json", action="store_true", help="print the section and the references as JSON")
    parser.set_defaults(func=run)
    return parser


def _line(ref) -> str:
    number = f"{ref.number}{'*' if ref.inferred else ''}"
    first = (ref.authors[0] if ref.authors else "-") + (" et al." if ref.et_al else "")
    ids = ",".join(ref.identifiers) or "-"
    title = (ref.title or "-")[:60]
    return f"{number:>4}  {first}  {ref.year or '-'}  {ids}  {title}"


def render(extraction: Extraction, document: str) -> str:
    section = extraction.section
    refs = extraction.references
    out = [f'references: lines {section.start}-{section.end} of {document} (heading "{section.heading}")']
    out.extend(_line(ref) for ref in refs)
    with_id = sum(1 for ref in refs if ref.doi or ref.arxiv_id or ref.url)
    inferred = [str(ref.number) for ref in refs if ref.inferred]
    out.append(f"entries: {len(refs)}")
    out.append(f"with a DOI, arXiv id or URL: {with_id}")
    out.append(f"only a title: {len(refs) - with_id}")
    out.append(f"numbers inferred: {', '.join(inferred) if inferred else 'none'}")
    return "\n".join(out)


def run(args) -> int:
    extraction = extract(args.document)
    if not extraction.references:
        raise UsageError(f"the references section of {args.document} "
                         f"(lines {extraction.section.start}-{extraction.section.end}) has no entries")
    if args.json:
        data = extraction.to_dict()
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(render(extraction, args.document))
    return 0

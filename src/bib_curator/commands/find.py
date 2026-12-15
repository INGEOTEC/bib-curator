"""``find``: search references by topic.

Searches OpenAlex (``search.title_and_abstract=``) and, when OpenAlex fails,
times out (``meta.timed_out``) or is out of budget, Semantic Scholar. With
``--arxiv`` it also searches arXiv for preprints. ``sources`` in
``.bib-curator.json`` sets the order of OpenAlex and Semantic Scholar when it
names them.

For each candidate it prints title, authors, year, venue, DOI or arXiv id,
citation count, whether an abstract is available, and whether it is already
in the ``.bib`` (by DOI, arXiv id, or normalised title), and says which source
answered. Nothing is written: copy the DOI or arXiv id of a candidate to
``bib-curator add``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .. import UsageError, bib, credentials, http, titles
from ..sources import Record, arxiv, openalex, semanticscholar
from . import _common

HELP = "search references by topic (OpenAlex, Semantic Scholar, arXiv)"

SEARCHERS = ("openalex", "semanticscholar")
ALIASES = {"semantic-scholar": "semanticscholar", "s2": "semanticscholar"}


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "find", help=HELP, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("query", nargs="+", help="words to search for")
    parser.add_argument("--bib", help=".bib to mark candidates already present "
                        "(default: the .bib files of .bib-curator.json)")
    parser.add_argument("--arxiv", action="store_true", help="also search arXiv for preprints")
    parser.add_argument("--from-year", type=int, help="earliest publication year")
    parser.add_argument("--to-year", type=int, help="latest publication year")
    parser.add_argument("--type", dest="work_type",
                        help="work type, as OpenAlex names it (article, book-chapter, preprint, review, ...)")
    parser.add_argument("--limit", type=int, default=20, help="candidates per source (default 20)")
    _common.add_timeout(parser)
    parser.set_defaults(func=run)
    return parser


def search_order(configured) -> list[str]:
    order = []
    for name in configured or ():
        name = ALIASES.get(name.lower(), name.lower())
        if name in SEARCHERS and name not in order:
            order.append(name)
    for name in SEARCHERS:
        if name not in order:
            order.append(name)
    return order


class Library:
    """What is already in the ``.bib`` files, to mark candidates."""

    def __init__(self, paths):
        self.dois: dict[str, str] = {}
        self.arxiv: dict[str, str] = {}
        self.titles: dict[str, str] = {}
        self.paths = [Path(p) for p in paths]
        for path in self.paths:
            if not path.is_file():
                continue
            for entry in bib.load_bibliography(path).entries:
                key = entry["ID"]
                if bib.doi_of(entry):
                    self.dois.setdefault(bib.doi_of(entry).lower(), key)
                if bib.arxiv_id_of(entry):
                    self.arxiv.setdefault(bib.arxiv_id_of(entry).lower(), key)
                if titles.normalize(entry.get("title")):
                    self.titles.setdefault(titles.normalize(entry.get("title")), key)

    def key_of(self, record: Record) -> str | None:
        if record.doi and record.doi.lower() in self.dois:
            return self.dois[record.doi.lower()]
        if record.arxiv_id and record.arxiv_id.lower() in self.arxiv:
            return self.arxiv[record.arxiv_id.lower()]
        return self.titles.get(titles.normalize(record.title)) if record.title else None


def _explain(error: http.RequestError, service: str) -> str:
    if isinstance(error, openalex.BudgetExhausted) or (
        service == "openalex" and isinstance(error, http.RateLimitError) and not credentials.get(openalex.CREDENTIAL)
    ):
        if credentials.get(openalex.CREDENTIAL):
            return "OpenAlex: the daily budget of your key is exhausted; it resets every day."
        return ("OpenAlex: the free daily budget shared by requests without a key from this IP "
                "(about 100 searches a day) is exhausted. A free key gives about 1,000: "
                "bib-curator keys set OPENALEX_API_KEY")
    names = {"openalex": (openalex.NAME, openalex.CREDENTIAL),
             "semanticscholar": (semanticscholar.NAME, semanticscholar.CREDENTIAL),
             "arxiv": (arxiv.NAME, None)}
    name, credential = names[service]
    if isinstance(error, http.RateLimitError) and credential and credentials.get(credential):
        return http.explain(error, name)  # the key is there already: wait
    return http.explain(error, name, credential)


def search(service: str, query: str, args, timeout: float) -> tuple[list[Record], str | None]:
    """``(records, problem)``: problem is a plain-words reason to fall back, or None."""
    try:
        if service == "openalex":
            records, timed_out = openalex.search_works(query, args.limit, args.from_year, args.to_year,
                                                       args.work_type, timeout)
            if timed_out:
                return records, ("OpenAlex cut the search at 5 s (meta.timed_out): its results are "
                                 "incomplete")
            return records, None
        if service == "semanticscholar":
            return semanticscholar.search_papers(query, args.limit, args.from_year, args.to_year,
                                                 args.work_type, timeout), None
        records = arxiv.search(query, args.limit, timeout)
        return [r for r in records if _in_years(r, args)], None
    except http.RequestError as error:
        return [], _explain(error, service)


def _in_years(record: Record, args) -> bool:
    if not record.year:
        return True
    return (not args.from_year or record.year >= args.from_year) and (
        not args.to_year or record.year <= args.to_year)


def print_candidates(source: str, records: list[Record], library: Library, start: int = 1) -> int:
    print(f"Source: {source} ({len(records)} candidate{'s' if len(records) != 1 else ''})")
    for i, record in enumerate(records, start):
        authors = record.authors[:3]
        shown = "; ".join(authors) + ("; et al." if len(record.authors) > 3 else "")
        ident = f"DOI {record.doi}" if record.doi else (f"arXiv {record.arxiv_id}" if record.arxiv_id else
                                                        "no DOI or arXiv id")
        if record.doi and record.arxiv_id:
            ident += f"  (arXiv {record.arxiv_id})"
        cited = "?" if record.citations is None else str(record.citations)
        present = library.key_of(record)
        print(f"{i:>3}. {record.title} ({record.year or 'n.d.'})")
        print(f"     {shown or 'unknown authors'} | {record.venue or 'no venue'} | cited by {cited} | "
              f"abstract: {'yes' if record.abstract else 'no'}")
        marker = f"   [already in the .bib as {present}]" if present else ""
        print(f"     {ident}{marker}")
    return start + len(records)


def run(args) -> int:
    config = _common.load(args)
    timeout = _common.timeout(args, config)
    if args.limit < 1:
        raise UsageError("--limit must be at least 1")
    query = " ".join(args.query).strip()
    if args.bib:
        library = Library([args.bib])
    else:
        library = Library([m.bib for m in config.manuscripts])

    notes = []
    answered = False
    number = 1
    for service in search_order(config.sources):
        records, problem = search(service, query, args, timeout)
        name = openalex.NAME if service == "openalex" else semanticscholar.NAME
        if problem:
            notes.append(problem)
        if records:
            number = print_candidates(name, records, library, number)
            answered = True
        if not problem:
            if not records:
                print(f"Source: {name} (no candidates)")
                answered = True
            break
        print(f"{name}: {problem}; trying the next source." if not records else
              f"{name}: {problem}; also trying the next source.")
    if args.arxiv:
        records, problem = search("arxiv", query, args, timeout)
        if problem:
            notes.append(problem)
        else:
            print()
            print_candidates(arxiv.NAME, records, library, number)
            answered = True

    if notes:
        print("\nNotes:")
        for line in notes:
            print(f"- {line}")
    if not answered:
        print("\nNo source answered.")
        return 1
    print("\nTo add a candidate: bib-curator add <DOI or arXiv id> --reason <why>")
    return 0

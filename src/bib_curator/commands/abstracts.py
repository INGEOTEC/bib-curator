"""``abstracts``: fill the missing ``abstract`` field of the entries of a ``.bib``.

Ported from ``add_abstracts.py`` (INGEOTEC/LegalIA-overleaf, ``scripts/`` at
d4e955b), with CORE added and keys taken only from the environment or the
user's credentials file (``bib-curator keys``), never from the command line.

For each entry without ``abstract`` the sources are tried in order (default,
``--prefer openalex``):

1. OpenAlex by DOI (the abstract is stored as an inverted index) and, if the
   entry has no DOI or the work has no abstract, OpenAlex by title
   (``search.title=``);
2. arXiv, if ``url``, ``eprint`` or a ``10.48550/arXiv.*`` DOI point to it;
3. CrossRef (the abstract the publisher deposited, in JATS);
4. Semantic Scholar (by DOI, or by arXiv id);
5. CORE (open-access copies in repositories), by DOI, then by title;
6. Springer Nature and Elsevier by DOI, only with ``SPRINGER_API_KEY`` /
   ``ELSEVIER_API_KEY``;
7. if nothing gave an abstract, arXiv and Semantic Scholar by title.

``--prefer arxiv`` starts with arXiv, CrossRef and Semantic Scholar and
leaves OpenAlex (and its title search) for later. ``sources`` in
``.bib-curator.json`` sets the order explicitly (names: openalex, arxiv,
crossref, semanticscholar, core, springer, elsevier).

A title lookup is accepted only when the normalised titles are equal. The
text is cleaned (JATS/HTML tags, whitespace, prepended affiliations), text
that is a reference rather than an abstract (half or more of its words
capitalised) is dropped, and LaTeX's special characters are escaped. The
``.bib`` is written in its original order (over itself unless an output file
is given), and only the entries that got an abstract are re-written: comments
(such as the blocks ``add`` appends) and every other entry stay as they were. Prints the source of each abstract and, at the end, what got in
the way: rate limits, an exhausted OpenAlex budget, cut searches, and which
key would help.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from .. import UsageError, abstract_text, bib, credentials, http
from ..sources import arxiv, core, crossref, elsevier, openalex, semanticscholar, springer
from . import _common

HELP = "fill missing abstracts from OpenAlex, arXiv, CrossRef, Semantic Scholar, CORE, publishers"

SOURCE_NAMES = ("openalex", "arxiv", "crossref", "semanticscholar", "core", "springer", "elsevier")
ALIASES = {"semantic-scholar": "semanticscholar", "s2": "semanticscholar"}
PREFER = {
    "openalex": ("openalex", "arxiv", "crossref", "semanticscholar", "core", "springer", "elsevier"),
    "arxiv": ("arxiv", "crossref", "semanticscholar", "openalex", "core", "springer", "elsevier"),
}
# Human name and credential of each service, for the report.
SERVICES = {
    "openalex": (openalex.NAME, openalex.CREDENTIAL),
    "arxiv": (arxiv.NAME, None),
    "crossref": (crossref.NAME, None),
    "semanticscholar": (semanticscholar.NAME, semanticscholar.CREDENTIAL),
    "core": (core.NAME, core.CREDENTIAL),
    "springer": (springer.NAME, springer.CREDENTIAL),
    "elsevier": (elsevier.NAME, elsevier.CREDENTIAL),
}
NEEDS_KEY = {"springer", "elsevier"}


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "abstracts", help=HELP, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("bib_file", help=".bib file to complete")
    parser.add_argument("output_bib", nargs="?", help="output .bib (default: bib_file itself)")
    parser.add_argument("--overwrite", action="store_true", help="also replace abstracts already present")
    parser.add_argument("--only", nargs="+", metavar="KEY", help="process only the entries with these keys")
    _common.add_timeout(parser)
    parser.add_argument("--prefer", choices=tuple(PREFER), default=None,
                        help="first source: openalex (default) or arxiv; overrides 'sources' of .bib-curator.json")
    parser.set_defaults(func=run)
    return parser


def source_order(prefer: str | None, configured) -> tuple[str, ...]:
    if prefer:
        return PREFER[prefer]
    if configured:
        order = []
        for name in configured:
            name = ALIASES.get(name.lower(), name.lower())
            if name not in SOURCE_NAMES:
                raise UsageError(f"unknown source {name!r} in 'sources' (known: {', '.join(SOURCE_NAMES)})")
            if name not in order:
                order.append(name)
        return tuple(order)
    return PREFER["openalex"]


class Report:
    """What got in the way during a run, to explain it at the end."""

    def __init__(self):
        self.rate_limited: Counter = Counter()
        self.failures: dict[str, str] = {}
        self.disabled: set[str] = set()
        self.budget_exhausted = False
        self.budget_detail = ""
        self.timed_out: list[str] = []
        self.skipped_no_key: Counter = Counter()
        self.used: set[str] = set()

    def lines(self, any_missing: bool) -> list[str]:
        out = []
        if self.budget_exhausted:
            if credentials.get(openalex.CREDENTIAL):
                out.append("OpenAlex: the daily budget of your key is exhausted; it resets every day "
                           "(OpenAlex was not asked again in this run).")
            else:
                out.append("OpenAlex: the free daily budget shared by requests without a key from this IP "
                           "(about 100 searches a day) is exhausted; OpenAlex was not asked again in this run. "
                           "A free key gives about 1,000: bib-curator keys set OPENALEX_API_KEY")
        for key in self.timed_out:
            out.append(f"OpenAlex cut the title search for {key} at 5 s (meta.timed_out): "
                       "its results may be incomplete; run again later.")
        for service, count in self.rate_limited.items():
            name, credential = SERVICES[service]
            line = f"{name} answered 429 (too many requests) {count} time(s); it was not asked again in this run."
            if credential and not credentials.get(credential):
                line += f" Set {credential} with: bib-curator keys set {credential}"
            else:
                line += " Wait a few minutes and run again."
            out.append(line)
        for service, why in self.failures.items():
            out.append(why)
        for service, count in self.skipped_no_key.items():
            name, credential = SERVICES[service]
            out.append(f"{name} was skipped for {count} entr{'y' if count == 1 else 'ies'}: {credential} is not "
                       f"set ({credentials.KNOWN_NAMES[credential]}). Set it with: bib-curator keys set {credential}")
        if any_missing:
            for service in sorted(self.used):
                name, credential = SERVICES[service]
                if (credential and service not in NEEDS_KEY and not credentials.get(credential)
                        and service not in self.rate_limited
                        and not (service == "openalex" and self.budget_exhausted)):
                    out.append(f"{credential} is not set: {credentials.KNOWN_NAMES[credential]}. "
                               f"Set it with: bib-curator keys set {credential}")
        return out


def _steps(entry: dict, order, timeout: float):
    """The ``(label, service, fetch)`` lookups for an entry, in two phases."""
    doi = bib.clean_field(entry.get("doi", ""))
    arx = bib.arxiv_id_of(entry)
    title = entry.get("title", "")
    first = order[0] if order else None
    steps = []
    for name in order:
        if name == "openalex":
            if doi:
                steps.append(("openalex", name, lambda: openalex.abstract_by_doi(doi, timeout)))
            if title and name == first:
                steps.append(("openalex (title)", name, lambda: openalex.abstract_by_title(title, timeout)))
        elif name == "arxiv" and arx:
            steps.append(("arxiv", name, lambda: arxiv.abstract_by_id(arx, timeout)))
        elif name == "crossref" and doi:
            steps.append(("crossref", name, lambda: crossref.abstract_by_doi(doi, timeout)))
        elif name == "semanticscholar":
            if doi:
                steps.append(("semantic-scholar", name, lambda: semanticscholar.abstract_by_id("DOI:" + doi, timeout)))
            elif arx:
                steps.append(("semantic-scholar", name,
                              lambda: semanticscholar.abstract_by_id("ARXIV:" + arx, timeout)))
        elif name == "core":
            if doi:
                steps.append(("core", name, lambda: core.abstract_by_doi(doi, timeout)))
            if title:
                steps.append(("core (title)", name, lambda: core.abstract_by_title(title, timeout)))
        elif name == "springer" and doi:
            steps.append(("springer", name, lambda: springer.abstract_by_doi(doi, timeout)))
        elif name == "elsevier" and doi:
            steps.append(("elsevier", name, lambda: elsevier.abstract_by_doi(doi, timeout)))
    title_steps = []
    if title:
        for name in order:
            if name == "arxiv":
                title_steps.append(("arxiv (title)", name, lambda: arxiv.abstract_by_title(title, timeout)))
            elif name == "semanticscholar":
                title_steps.append(("semantic-scholar (title)", name,
                                    lambda: semanticscholar.abstract_by_title(title, timeout)))
            elif name == "openalex" and name != first:
                title_steps.append(("openalex (title)", name, lambda: openalex.abstract_by_title(title, timeout)))
    return steps, title_steps


def _attempt(label, service, fetch, entry_key, report: Report):
    """Run one lookup; returns the text or ``None``, recording what got in the way."""
    if service in report.disabled:
        return None
    if service in NEEDS_KEY and not credentials.get(SERVICES[service][1]):
        report.skipped_no_key[service] += 1
        return None
    report.used.add(service)
    name, credential = SERVICES[service]
    try:
        result = fetch()
    except openalex.BudgetExhausted:
        report.budget_exhausted = True
        report.disabled.add(service)
        return None
    except http.RateLimitError as error:
        if service == "openalex" and not credentials.get(openalex.CREDENTIAL):
            report.budget_exhausted = True  # without a key, a 429 means the shared budget is gone
        else:
            report.rate_limited[service] += 1
        report.disabled.add(service)
        return None
    except http.RequestError as error:
        report.failures.setdefault(service, http.explain(error, name, credential))
        return None
    if isinstance(result, tuple):  # OpenAlex title search: (text, timed_out)
        result, timed_out = result
        if timed_out and not result:
            report.timed_out.append(entry_key)
    return result


def find_abstract(entry: dict, order, timeout: float, report: Report):
    """``(text, label)`` for an entry, or ``(None, None)``."""
    steps, title_steps = _steps(entry, order, timeout)
    for phase in (steps, title_steps):
        for label, service, fetch in phase:
            text = _attempt(label, service, fetch, entry["ID"], report)
            if text:
                cleaned = abstract_text.tidy(text)
                if abstract_text.plausible(cleaned):
                    return cleaned, label
    return None, None


def run(args) -> int:
    config = _common.load(args)
    timeout = _common.timeout(args, config)
    order = source_order(args.prefer, config.sources)
    bib_database = bib.load_bibliography(args.bib_file)
    report = Report()
    found = kept = 0
    missing, changed = [], []
    for entry in bib_database.entries:
        if args.only and entry["ID"] not in args.only:
            kept += 1
            continue
        if entry.get("abstract") and not args.overwrite:
            kept += 1
            print(f"{'already-had':<17} {entry['ID']}")
            continue
        text, source = find_abstract(entry, order, timeout, report)
        if text:
            entry["abstract"] = abstract_text.latex_escape(text)
            changed.append(entry)
            found += 1
            print(f"{source:<17} {entry['ID']}")
        else:
            missing.append(entry["ID"])
            print(f"{'no-abstract':<17} {entry['ID']}")
        sys.stdout.flush()

    # Only the entries that got an abstract are re-written; comments and the
    # other entries stay byte for byte (review fix-1, found after the fact).
    bib.update_bibliography(args.bib_file, changed, args.output_bib)
    print(
        f"\nEntries: {len(bib_database.entries)}; new abstracts: {found}; "
        f"already present: {kept}; without abstract: {len(missing)}"
    )
    if missing:
        print("Without abstract: " + ", ".join(missing), file=sys.stderr)
    notes = report.lines(bool(missing))
    if notes:
        print("\nNotes:")
        for line in notes:
            print(f"- {line}")
    return 0

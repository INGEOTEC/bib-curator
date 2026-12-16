"""``cite-order``: check that multiple citations are in chronological order.

Ported from ``check_cite_order.py`` (INGEOTEC/LegalIA-overleaf, ``scripts/``
at d4e955b). Author-year styles such as the one of the *Journal of Legal
Analysis* (Oxford HUMSOC) want the works inside one parenthesis from the
oldest to the most recent: (Smith 2015; Wong 2015; Patel 2016). This reads
the year of each entry of the ``.bib`` and checks the keys of every
``\\citep`` and ``\\citet`` of the ``.tex``. In a Pandoc/Quarto document
(``.qmd``, ``.md``, ``.markdown``, ``.Rmd``) the same is checked for every
bracketed group ``[@a; @b]``; narrative citations (``@a``) are not groups.
Entries without a year count as year 0. Exits with status 1 if any citation
is out of order.
"""

from __future__ import annotations

import argparse

from .. import bib

HELP = "check that the keys of each \\citep/\\citet (or [@a; @b]) are in chronological order"


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "cite-order",
        help=HELP,
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("tex_file", help=".tex or .qmd/.md file to check")
    parser.add_argument("bib_file", help=".bib file the years are read from")
    parser.set_defaults(func=run)
    return parser


def out_of_order(
    tex_text: str, years: dict[str, int], groups=None
) -> list[tuple[int, list[tuple[str, int]]]]:
    """``(line, [(key, year), ...])`` for every citation whose years are not sorted.

    ``groups`` are the citations to check; by default the ``\\citep``/``\\citet``
    of ``tex_text``.
    """
    bad = []
    for citation in bib.parenthetical_citations(tex_text) if groups is None else groups:
        pairs = [(key, years.get(key, 0)) for key in citation.keys]
        found = [year for _, year in pairs]
        if found != sorted(found):
            bad.append((citation.line, pairs))
    return bad


def run(args) -> int:
    return check(args.tex_file, args.bib_file)


def check(tex_file, bib_file) -> int:
    groups = bib.citation_groups_in_file(tex_file)
    years = bib.years_by_key(bib_file)
    bad = out_of_order("", years, groups)
    for line, pairs in bad:
        print(f"line {line}: {pairs}")
    print(f"citations out of chronological order: {len(bad)}")
    return 1 if bad else 0

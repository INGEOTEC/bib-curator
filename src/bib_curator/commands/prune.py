"""``prune``: keep only the entries of a ``.bib`` that a ``.tex`` cites.

Ported from ``extract_bibliography.py`` (INGEOTEC/LegalIA-overleaf,
``scripts/`` at d4e955b). It finds every key used in a natbib/biblatex
citation command (``\\cite``, ``\\citep``, ``\\citet``, ``\\parencite``,
``\\textcite``, ``\\autocite``, ``\\footcite``, ``\\nocite``, capitalised and
starred variants, optional arguments such as ``\\citep[see][]{key}``) and
writes only those entries. By default they are written in the order of the
``.bib``; with ``--order appearance``, in the order of their first citation
in the ``.tex``. The output may be the input ``.bib`` itself.
"""

from __future__ import annotations

import argparse
import sys

from .. import bib

HELP = "keep only the entries of a .bib that a .tex cites"


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "prune",
        help=HELP,
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("tex_file", help=".tex file to scan for citations")
    parser.add_argument("bib_file", help=".bib file with all the references")
    parser.add_argument("output_bib", help="output .bib with only the cited references")
    parser.add_argument(
        "--order",
        choices=("bib", "appearance"),
        default="bib",
        help="order of the output entries: that of the .bib (default) or of first citation in the .tex",
    )
    parser.set_defaults(func=run)
    return parser


def run(args) -> int:
    if args.order == "appearance":
        cited_keys = bib.extract_cited_keys_in_order(args.tex_file)
    else:
        cited_keys = bib.extract_cited_keys(args.tex_file)
    if not cited_keys:
        print(f"Warning: no citations found in {args.tex_file}", file=sys.stderr)

    filtered, missing = bib.filter_bibliography(args.bib_file, cited_keys)
    bib.write_bibliography(filtered, args.output_bib)

    print(f"Citations found in the .tex: {len(cited_keys)}")
    print(f"Entries written to {args.output_bib}: {len(filtered.entries)}")
    if missing:
        print(
            f"Warning: {len(missing)} cited key(s) not found in {args.bib_file}: "
            + ", ".join(sorted(missing)),
            file=sys.stderr,
        )
    return 0

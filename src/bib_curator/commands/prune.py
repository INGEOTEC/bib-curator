"""``prune``: keep only the entries of a ``.bib`` that a ``.tex`` (or ``.qmd``/``.md``) cites.

Ported from ``extract_bibliography.py`` (INGEOTEC/LegalIA-overleaf,
``scripts/`` at d4e955b). It finds every key used in a natbib/biblatex
citation command (``\\cite``, ``\\citep``, ``\\citet``, ``\\parencite``,
``\\textcite``, ``\\autocite``, ``\\footcite``, ``\\nocite``, capitalised and
starred variants, optional arguments such as ``\\citep[see][]{key}``) and
writes only those entries. By default they are written in the order of the
``.bib``; with ``--order appearance``, in the order of their first citation
in the ``.tex``. The output may be the input ``.bib`` itself.

A Pandoc/Quarto document (``.qmd``, ``.md``, ``.markdown``, ``.Rmd``) is read
with the ``@key`` syntax: code, math, comments and cross-references such as
``@sec-intro`` are not citations, and the keys of the front matter's
``nocite`` count as cited. With ``nocite: @*`` the whole ``.bib`` is kept.
Given a Quarto project (``_quarto.yml``), it keeps what the documents that use
that ``.bib`` cite.
"""

from __future__ import annotations

import argparse
import sys

from .. import bib

HELP = "keep only the entries of a .bib that a .tex or .qmd/.md cites"


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "prune",
        help=HELP,
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("tex_file", help=".tex, .qmd/.md or _quarto.yml to scan for citations")
    parser.add_argument("bib_file", help=".bib file with all the references")
    parser.add_argument("output_bib", help="output .bib with only the cited references")
    parser.add_argument(
        "--order",
        choices=("bib", "appearance"),
        default="bib",
        help="order of the output entries: that of the .bib (default) or of first citation in the document",
    )
    parser.set_defaults(func=run)
    return parser


def run(args) -> int:
    in_order = bib.cited_keys_in_file(args.tex_file, args.bib_file)
    keep_all = "*" in in_order  # nocite: @* in a Pandoc/Quarto document
    in_order = [key for key in in_order if key != "*"]
    cited_keys = in_order if args.order == "appearance" else set(in_order)
    if not cited_keys and not keep_all:
        print(f"Warning: no citations found in {args.tex_file}", file=sys.stderr)

    if keep_all:
        print(f"Warning: nocite: @* in {args.tex_file}: keeping every entry of {args.bib_file}", file=sys.stderr)
        filtered, missing = bib.load_bibliography(args.bib_file), set()
    else:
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

"""``key-names``: citation keys must follow the project's pattern.

By default a key is ``LastnameYearFirstwordLastword``: the first author's
family name, the year, and the first and last significant words of the title
(stop words such as *a*, *the*, *of* skipped), in ASCII CamelCase, e.g.
``Colombo2025LegisSearchModels``. The comparison ignores case, and a single
lowercase letter after the expected key (``Smith2015DataLawb``) is accepted to
tell apart two works that would share a key.

With ``key_pattern`` in ``.bib-curator.json`` (a regular expression), keys
must match it in full instead. Either way, each offending key is printed with
the key the default rule would give. Exits with 1 if any key is offending.
"""

from __future__ import annotations

import argparse
import re

from .. import UsageError, bib, titles
from . import _common

HELP = "check that citation keys follow LastnameYearFirstwordLastword (or key_pattern)"

STOP_WORDS = frozenset(
    """a an the of for and or nor but in on at to from by with without via into onto over under
    about as is are be its it this that these those than vs versus de del la las el los en y o
    le les des du et un une der die das und""".split()
)


def add_parser(subparsers) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(
        "key-names", help=HELP, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _common.add_files(parser, tex=False)
    parser.add_argument("--pattern", help="regular expression keys must match (overrides key_pattern)")
    parser.set_defaults(func=run)
    return parser


def _camel(word: str) -> str:
    return word[:1].upper() + word[1:]


def expected_key(entry: dict) -> str:
    """The ``LastnameYearFirstwordLastword`` key of an entry."""
    families = bib.family_names(entry)
    family = families[0] if families else ""
    last = "".join(_camel(w) for w in titles.words(family))
    year = bib.year_of(entry)
    # key_words keeps hyphenated/dotted words whole (LEGAL-BERT -> LEGALBERT,
    # 1.0 -> 10); review fix-1, found on a real project after the fact.
    significant = [w for w in titles.key_words(entry.get("title")) if w.lower() not in STOP_WORDS]
    if not significant:
        significant = titles.key_words(entry.get("title"))
    picked = significant[:1] + (significant[-1:] if len(significant) > 1 else [])
    return last + (str(year) if year else "") + "".join(_camel(w) for w in picked)


def follows_default(key: str, expected: str) -> bool:
    k, e = key.lower(), expected.lower()
    return bool(e) and (k == e or (len(k) == len(e) + 1 and k.startswith(e) and k[-1].isalpha()))


def check(bib_path, pattern: str | None) -> int:
    regex = None
    if pattern:
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise UsageError(f"invalid key pattern {pattern!r}: {exc}") from None
    entries = bib.load_bibliography(bib_path).entries
    bad = []
    for entry in entries:
        key = entry["ID"]
        expected = expected_key(entry)
        ok = bool(regex.fullmatch(key)) if regex else follows_default(key, expected)
        if not ok:
            bad.append((key, expected))
    width = max((len(k) for k, _ in bad), default=0)
    for key, expected in bad:
        print(f"BAD {key:<{width}}  expected: {expected or '(cannot build: no author/year/title)'}")
    rule = f"pattern {pattern}" if regex else "LastnameYearFirstwordLastword"
    print(f"\n{len(entries)} entries: {len(bad)} key(s) do not follow {rule}")
    return 1 if bad else 0


def run(args) -> int:
    config = _common.load(args)
    pattern = args.pattern or config.key_pattern
    status = 0
    for manuscript in _common.manuscripts(args, config, tex=False):
        status = max(status, check(manuscript.bib, pattern))
    return status

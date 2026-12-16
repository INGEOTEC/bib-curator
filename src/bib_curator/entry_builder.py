"""Build a BibTeX entry from a CrossRef or arXiv :class:`~bib_curator.sources.Record`.

Type mapping:

=====================================  ==================================
source type                            BibTeX
=====================================  ==================================
CrossRef ``journal-article``           ``article`` (``journal``)
CrossRef ``proceedings-article``       ``inproceedings`` (``booktitle``)
CrossRef ``book-chapter``/``-section`` ``incollection`` (``booktitle``)
CrossRef ``book``/``monograph``/...    ``book``
CrossRef ``posted-content``            ``misc`` (``howpublished``)
anything else from CrossRef            ``misc``
arXiv                                  ``misc`` with ``eprint``,
                                       ``archiveprefix = {arXiv}``,
                                       ``primaryclass`` when known, ``url``
=====================================  ==================================

Titles keep the source's spelling; only HTML tags are removed and LaTeX's
special characters escaped. The key is ``LastnameYearFirstwordLastword``: the
first author's family name, the year, and the first and last significant words
of the title (stop words such as *a*, *the*, *of* skipped), in ASCII CamelCase,
e.g. ``Colombo2025LegisSearchModels``; on a collision with a different work a
suffix ``a``, ``b``, ... is added.
"""

from __future__ import annotations

import html
import re
import string

from . import abstract_text, bib, titles
from .sources import Record

STOP_WORDS = frozenset(
    """a an the of for and or nor but in on at to from by with without via into onto over under
    about as is are be its it this that these those than vs versus de del la las el los en y o
    le les des du et un une der die das und""".split()
)

TYPE_MAP = {
    "journal-article": "article",
    "proceedings-article": "inproceedings",
    "book-chapter": "incollection",
    "book-section": "incollection",
    "book-part": "incollection",
    "book": "book",
    "monograph": "book",
    "edited-book": "book",
    "reference-book": "book",
    "posted-content": "misc",
    "arxiv": "misc",
}


def _plain(text: str) -> str:
    """Source text as a BibTeX value: no HTML tags, LaTeX specials escaped."""
    text = html.unescape(re.sub(r"<[^>]+>", "", text or ""))
    return abstract_text.latex_escape(" ".join(text.split()))


def entry_from_record(record: Record) -> dict:
    """The fields of a BibTeX entry for ``record`` (``ID`` is left empty)."""
    entry_type = TYPE_MAP.get(record.kind, "misc")
    entry: dict = {"ENTRYTYPE": entry_type, "ID": ""}
    if record.names:
        entry["author"] = " and ".join(record.names)
    if record.full_title:
        entry["title"] = _plain(record.full_title)
    if record.year:
        entry["year"] = str(record.year)

    if record.kind == "arxiv":
        entry["eprint"] = record.arxiv_id
        entry["archiveprefix"] = "arXiv"
        entry["url"] = record.url or f"https://arxiv.org/abs/{record.arxiv_id}"
        return entry

    venue = _plain(record.venue)
    if venue:
        if entry_type == "article":
            entry["journal"] = venue
        elif entry_type in ("inproceedings", "incollection"):
            entry["booktitle"] = venue
        elif entry_type == "misc":
            entry["howpublished"] = venue
    for field in ("volume", "number", "pages"):
        value = getattr(record, field)
        if value and entry_type != "book":
            entry[field] = value.replace("-", "--") if field == "pages" and "--" not in value else value
    if record.publisher and entry_type in ("book", "incollection", "inproceedings"):
        entry["publisher"] = _plain(record.publisher)
    if record.doi:
        entry["doi"] = record.doi
    return entry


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


def assign_key(entry: dict, existing_keys) -> str:
    """Set and return the entry's key: ``LastnameYearFirstwordLastword`` (see
    :func:`expected_key`), plus a suffix ``a``, ``b``, ... when that key is
    already taken (by a different work)."""
    taken = {k.lower() for k in existing_keys}
    base = expected_key(entry) or "Entry"
    key = base
    if key.lower() in taken:
        for letter in string.ascii_lowercase:
            key = base + letter
            if key.lower() not in taken:
                break
        else:  # pragma: no cover - 27 works with the same key
            raise ValueError(f"no free key for {base}")
    entry["ID"] = key
    return key

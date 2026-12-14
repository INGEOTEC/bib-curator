"""Cleaning of abstracts fetched from bibliographic services.

Ported from ``add_abstracts.py`` (INGEOTEC/LegalIA-overleaf, ``scripts/`` at
d4e955b): OpenAlex inverted-index reconstruction, JATS/HTML stripping, the
filter that drops text that is a citation rather than an abstract, and LaTeX
escaping.
"""

from __future__ import annotations

import html
import re


def from_inverted_index(index: dict | None) -> str | None:
    """The text of an OpenAlex ``abstract_inverted_index`` (word -> positions)."""
    if not index:
        return None
    positions = sorted((pos, word) for word, places in index.items() for pos in places)
    return " ".join(word for _, word in positions)


def tidy(text: str) -> str:
    """An abstract in plain text: no tags, no leading "Abstract"/"Summary"."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^(abstract|summary)[\s.:]+", "", text, flags=re.IGNORECASE)
    # Some sources put the affiliations of a correspondence first
    # ("1Institute for ..., Germany. 2Applied ... e-mail: <addresses> One of ...").
    if re.match(r"^\d[A-Z]", text) and "mail:" in text:
        text = re.sub(r"^.*?mail:\s*[^\s;]+(?:;\s*[^\s;]+)*\s+", "", text, count=1)
    # arXiv keeps LaTeX's control space ("\ ") in its abstracts.
    text = re.sub(r"\\(?=\s)", "", text)
    return text


def plausible(text: str) -> bool:
    """False when the text is a reference (author list, venue) rather than an abstract:
    40 characters or fewer, or at least half of its words capitalised."""
    if len(text) <= 40:
        return False
    words = text.split()
    capitalized = sum(1 for w in words if w[:1].isupper())
    return capitalized / len(words) < 0.5


LATEX_ESCAPES = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def latex_escape(text: str) -> str:
    """``text`` with LaTeX's special characters escaped."""
    return "".join(LATEX_ESCAPES.get(c, c) for c in text)

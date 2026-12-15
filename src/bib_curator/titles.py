"""Title normalisation shared by the checks, ``abstracts`` and ``find``.

:func:`normalize` lowers case, strips accents, LaTeX markup and braces, HTML
tags (CrossRef titles carry ``<i>``/``<sub>``), punctuation and repeated
whitespace, so two spellings of one title compare equal.
"""

from __future__ import annotations

import html
import re
import unicodedata

# \'{e}, \'e, \"o, \~n, \c{c}, \v{s}, ... : accent commands; keep the letter.
_ACCENT_RE = re.compile(
    r"""\\[`'^"~=.]\s*(?:\{\s*(\\?[A-Za-z])\s*\}|(\\?[A-Za-z]))"""  # \'e, \'{e}
    r"""|\\[uvHtcdbrk](?:\s*\{\s*(\\?[A-Za-z])\s*\}|\s+(\\?[A-Za-z]))(?![A-Za-z])"""  # \c{c}, \v s
)
# Special letters written as commands.
_LETTERS = {
    r"\ss": "ss", r"\ae": "ae", r"\AE": "AE", r"\oe": "oe", r"\OE": "OE",
    r"\o": "o", r"\O": "O", r"\aa": "a", r"\AA": "A", r"\l": "l", r"\L": "L",
    r"\i": "i", r"\j": "j",
}
_LETTER_RE = re.compile(r"\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i|j)(?![A-Za-z])")
_COMMAND_RE = re.compile(r"\\[A-Za-z]+\*?")  # \emph, \textit, \mathrm, ...
_ESCAPED_RE = re.compile(r"\\([&%$#_{}])")
_TAG_RE = re.compile(r"<[^>]+>")
_NON_WORD_RE = re.compile(r"[^0-9a-z]+")


def strip_latex(text: str) -> str:
    """``text`` without LaTeX accents, commands, math shifts and braces (case kept)."""
    text = _ACCENT_RE.sub(lambda m: next(g for g in m.groups() if g).lstrip("\\"), text)
    text = _LETTER_RE.sub(lambda m: _LETTERS["\\" + m.group(1)], text)
    text = _ESCAPED_RE.sub(r"\1", text)
    text = _COMMAND_RE.sub(" ", text)
    text = text.replace("~", " ").replace("$", "")
    return text.replace("{", "").replace("}", "")


# Letters and punctuation NFKD does not reduce to ASCII. Without this,
# "Großberger" became "Groberger" and CrossRef's U+2010 hyphen or an em dash
# glued two words together (review fix-1, found on a real project).
_TRANSLITERATE = str.maketrans({
    "ß": "ss", "ẞ": "SS", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ø": "o", "Ø": "O",
    "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th",
    "ı": "i", "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-",
    "\u2013": " ", "\u2014": " ", "\u2015": " ", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
})


def to_ascii(text: str) -> str:
    """``text`` with accents removed (``García`` -> ``Garcia``); non-ASCII dropped."""
    decomposed = unicodedata.normalize("NFKD", text.translate(_TRANSLITERATE))
    return decomposed.encode("ascii", "ignore").decode("ascii")


def normalize(title: str | None) -> str:
    """A canonical form of a title for comparison."""
    if not title:
        return ""
    text = html.unescape(_TAG_RE.sub(" ", str(title)))
    text = strip_latex(text)
    text = to_ascii(text).lower().replace("&", " and ")
    return " ".join(_NON_WORD_RE.sub(" ", text).split())


def same_title(a: str | None, b: str | None) -> bool:
    """True when both titles are non-empty and normalise to the same string."""
    na, nb = normalize(a), normalize(b)
    return bool(na) and na == nb


def words(text: str | None) -> list[str]:
    """The ASCII words of ``text`` (LaTeX and accents removed), case kept."""
    if not text:
        return []
    cleaned = to_ascii(strip_latex(html.unescape(_TAG_RE.sub(" ", str(text)))))
    return re.findall(r"[A-Za-z0-9]+", cleaned)


# A word with inner hyphens, dots or apostrophes kept together: LEGAL-BERT,
# t-SNE, 1.0, Hallucination-Free, O'Neil.
_COMPOUND_RE = re.compile(r"[A-Za-z0-9]+(?:[-.'][A-Za-z0-9]+)*")


def key_words(text: str | None) -> list[str]:
    """Like :func:`words`, but a hyphenated or dotted word is one word, joined.

    ``"LEGAL-BERT: ... Version 1.0"`` gives ``["LEGALBERT", ..., "10"]``,
    not ``["LEGAL", "BERT", ..., "1", "0"]``. Used to build citation keys.
    (Added by a review of the run on a real project, review fix-1: keys built
    from ``words`` cut such words in half.)
    """
    if not text:
        return []
    cleaned = to_ascii(strip_latex(html.unescape(_TAG_RE.sub(" ", str(text)))))
    return [re.sub(r"[-.']", "", w) for w in _COMPOUND_RE.findall(cleaned)]

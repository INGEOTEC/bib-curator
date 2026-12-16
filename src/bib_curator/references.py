"""Locate and parse the plain-text bibliography of a manuscript (offline).

For a document whose bibliography is a numbered list of plain-text references
(a submission converted from PDF to markdown, say) rather than a ``.bib``:

- :func:`find_section` finds the ``References`` heading and where it ends;
- :func:`split_entries` splits the section into one entry per reference,
  inferring the numbers the conversion lost and joining the entries it split;
- :func:`parse_reference` extracts, best effort, the identifiers, year, family
  names, title and venue of one Vancouver-style entry, keeping ``raw`` whole;
- :func:`extract` does all of it on a file.

Standard library only; no network.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import UsageError
from .titles import normalize

NAMES = ("References", "Bibliography", "Literature Cited", "Works Cited", "Referencias", "Bibliografía",
         "Références")
HEADINGS = frozenset(normalize(name) for name in NAMES)

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_TABLE_RE = re.compile(r"^\s*\|")
_IMAGE_RE = re.compile(r"^\s*!\[")
_SUPPORTING_RE = re.compile(r"^\s*(?:\*\*|__|\*|_)?\s*Supporting Information", re.IGNORECASE)


@dataclass(frozen=True)
class Section:
    """Where the bibliography is: 1-based, inclusive line numbers and the heading text."""

    start: int
    end: int
    heading: str
    level: int = 0

    def to_dict(self) -> dict:
        return {"start": self.start, "end": self.end, "heading": self.heading}


def _heading_text(line: str) -> tuple[int, str] | None:
    """``(level, text)`` when ``line`` is a markdown heading, else ``None``."""
    match = _HEADING_RE.match(line)
    if not match:
        return None
    return len(match.group(1)), match.group(2).strip()


def _is_name(text: str) -> bool:
    """True when ``text`` (without markup or trailing punctuation) names a bibliography."""
    text = text.strip().strip("*_").strip().rstrip(":.").strip().strip("*_").strip()
    return normalize(text) in HEADINGS


def find_section(text: str) -> Section | None:
    """The last bibliography section of ``text``, or ``None``.

    A heading is a markdown ``#``..``######`` line, or a line on its own, whose
    text is one of :data:`HEADINGS` (case and trailing punctuation ignored). The
    section ends at the next heading of the same or higher level, the first
    image, the first table line, a line starting with "Supporting Information",
    or the end of the file.
    """
    lines = text.splitlines()
    found = None
    for index, line in enumerate(lines):
        heading = _heading_text(line)
        if heading is not None:
            level, name = heading
            if _is_name(name):
                found = (index, level, name)
        elif line.strip() and _is_name(line) and not _TABLE_RE.match(line):
            found = (index, 0, line.strip())
    if found is None:
        return None
    index, level, name = found
    end = len(lines)
    for pos in range(index + 1, len(lines)):
        line = lines[pos]
        heading = _heading_text(line)
        if (
            (heading is not None and (level == 0 or heading[0] <= level))
            or _IMAGE_RE.match(line)
            or _TABLE_RE.match(line)
            or _SUPPORTING_RE.match(line)
        ):
            end = pos
            break
    # 1-based, inclusive; trailing blank lines are not part of the section.
    last = end
    while last > index + 1 and not lines[last - 1].strip():
        last -= 1
    return Section(start=index + 1, end=last, heading=name, level=level)


@dataclass
class RawReference:
    """One entry of the list: its number, its text and whether the number was inferred."""

    number: int
    text: str
    inferred: bool = False


_MARKER_RE = re.compile(r"^\s*(?:\[(\d{1,4})\]|(\d{1,4})[.)])\s*(?=\S)")
# "Surname X," / "Surname XY," / "Surname X." (Unicode letters) or "Surname, X."
_NAME = r"[^\W\d_](?:[^\W\d_]|['’\-])+"
_AUTHOR_RE = re.compile(
    rf"^\s*{_NAME}(?: {_NAME})*(?: [^\W\d_]{{1,3}}(?:[,.]|$)|,\s*[^\W\d_]\.)"
)


def _paragraphs(section_text: str) -> list[str]:
    paragraphs, current = [], []
    for line in section_text.splitlines():
        if line.strip():
            current.append(line.strip())
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def split_entries(section_text: str) -> list[RawReference]:
    """The entries of a bibliography section (without its heading line).

    A paragraph starting with ``N.``, ``[N]`` or ``N)`` is an entry. Without a
    marker, a paragraph that starts like an author list is a new entry whose
    number is the previous one plus 1 (``inferred``); anything else continues the
    previous entry. When the section has no markers at all, every paragraph is
    one entry numbered 1..n (all ``inferred``).
    """
    paragraphs = _paragraphs(section_text)
    if not any(_MARKER_RE.match(p) for p in paragraphs):
        return [RawReference(number, p, True) for number, p in enumerate(paragraphs, 1)]
    entries: list[RawReference] = []
    for paragraph in paragraphs:
        marker = _MARKER_RE.match(paragraph)
        if marker:
            number = int(marker.group(1) or marker.group(2))
            entries.append(RawReference(number, paragraph[marker.end():].strip()))
        elif entries and not _AUTHOR_RE.match(paragraph):
            entries[-1].text = f"{entries[-1].text} {paragraph}"
        elif entries or _AUTHOR_RE.match(paragraph):
            number = entries[-1].number + 1 if entries else 1
            entries.append(RawReference(number, paragraph, True))
        else:  # text before the first marker that does not look like an entry
            continue
    return entries


@dataclass
class Reference:
    """A parsed reference. ``raw`` is the original text, always whole."""

    number: int
    raw: str
    inferred: bool = False
    doi: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    year: int | None = None
    authors: list[str] = field(default_factory=list)
    et_al: bool = False
    title: str | None = None
    venue: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def identifiers(self) -> list[str]:
        found = []
        if self.doi:
            found.append("doi")
        if self.arxiv_id:
            found.append("arxiv")
        if self.url:
            found.append("url")
        return found


_DOI_RE = re.compile(r"(?:\bdoi\s*:?\s*|https?://(?:dx\.)?doi\.org/)(10\.\d{4,9}/\S+)", re.IGNORECASE)
_BARE_DOI_RE = re.compile(r"\b(10\.\d{4,9}/\S+)")
_ARXIV_RE = re.compile(r"arxiv\s*:\s*(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)
_ARXIV_DOI_RE = re.compile(r"10\.48550/arxiv\.(\d{4}\.\d{4,5})", re.IGNORECASE)
_URL_RE = re.compile(r"https?://[^\s<>\)\]]+", re.IGNORECASE)
_YEAR_RE = re.compile(r"(?<![\d/])(1[9]\d\d|20\d\d)(?![\d])")
_MARKDOWN_ESCAPE_RE = re.compile(r"\\([_*#\[\]()<>`~|&.\-])")


def _unescape(text: str) -> str:
    return _MARKDOWN_ESCAPE_RE.sub(r"\1", text)


def _clean_tail(value: str) -> str:
    return value.rstrip(".,;:)]}>\"'’”*")


def _find_doi(text: str) -> str | None:
    match = _DOI_RE.search(text) or _BARE_DOI_RE.search(text)
    if not match:
        return None
    return _clean_tail(_unescape(match.group(1))) or None


def _find_arxiv(text: str, doi: str | None) -> str | None:
    match = _ARXIV_RE.search(text)
    if match:
        return match.group(1)
    match = _ARXIV_DOI_RE.search(doi or text)
    return match.group(1) if match else None


def _find_url(text: str) -> str | None:
    for match in _URL_RE.finditer(text):
        url = _clean_tail(_unescape(match.group(0)))
        if re.match(r"https?://(?:dx\.)?doi\.org/", url, re.IGNORECASE):
            continue
        return url
    return None


def _find_year(text: str) -> int | None:
    limit = datetime.date.today().year + 1
    # Ignore what is inside identifiers (DOIs, URLs, arXiv ids) so "10.1109/2019.5" is not a year.
    stripped = _URL_RE.sub(" ", text)
    stripped = _DOI_RE.sub(" ", stripped)
    stripped = _ARXIV_RE.sub(" ", stripped)
    for match in _YEAR_RE.finditer(stripped):
        year = int(match.group(1))
        if 1900 <= year <= limit:
            return year
    return None


_SENTENCE_END_RE = re.compile(r"[.?](?:\s+|$)")


def _first_sentence(text: str) -> tuple[str, str]:
    """``(sentence, rest)``; a sentence ends at ``. `` or ``? `` (the ``?`` is kept)."""
    for match in _SENTENCE_END_RE.finditer(text):
        end = match.start()
        if text[end] == "." and re.search(r"(?:^|\s)(?:vs|etc|cf|approx|no|e\.g|i\.e)$", text[:end], re.IGNORECASE):
            continue  # an abbreviation, not the end of the title
        sentence = text[: end + 1] if text[end] == "?" else text[:end]
        return sentence.strip(), text[match.end():].strip()
    return text.strip(), ""


def _split_authors(text: str) -> tuple[list[str], bool, str]:
    """``(family names, et_al, rest)`` of the Vancouver part before the first ``. ``."""
    match = re.search(r"\.(?:\s+|$)", text)
    if not match:
        return [], False, text
    part, rest = text[: match.start()], text[match.end():]
    et_al = bool(re.search(r"\bet al\b", part, re.IGNORECASE))
    names: list[str] = []
    for item in part.split(","):
        item = item.strip()
        if not item or re.fullmatch(r"et al\.?", item, re.IGNORECASE) or re.fullmatch(r"[A-ZÀ-ÖØ-Þ]{1,3}\.?", item):
            continue  # empty, "et al", or the initials of a "Surname, X." author
        # "Siino M" -> "Siino"; "van der Berg AB" -> "van der Berg"
        family = re.sub(r"\s+[A-ZÀ-ÖØ-Þ]{1,3}$", "", item).strip()
        if family:
            names.append(family)
    return names, et_al, rest


def parse_reference(raw: RawReference) -> Reference:
    """Best-effort parse of one entry; ``raw`` of the result is the whole original text."""
    text = raw.text
    plain = _unescape(text)
    doi = _find_doi(plain)
    ref = Reference(
        number=raw.number,
        raw=text,
        inferred=raw.inferred,
        doi=doi,
        arxiv_id=_find_arxiv(plain, doi),
        url=_find_url(plain),
        year=_find_year(plain),
    )
    authors, et_al, rest = _split_authors(plain)
    ref.authors, ref.et_al = authors, et_al
    if not authors and not et_al:
        rest = plain
    title, after = _first_sentence(rest)
    ref.title = title or None
    venue_match = re.search(r"\bIn:\s*(.+?)(?:\.\s|$)", after)
    if venue_match:
        ref.venue = venue_match.group(1).strip().rstrip(".") or None
    else:
        venue, _ = _first_sentence(after)
        ref.venue = venue.strip().rstrip(".") or None
    return ref


@dataclass
class Extraction:
    path: str
    section: Section
    references: list[Reference]

    def to_dict(self) -> dict:
        return {"section": {**self.section.to_dict(), "path": self.path},
                "references": [r.to_dict() for r in self.references]}


def extract(path) -> Extraction:
    """Read ``path`` (UTF-8) and return the bibliography section and its parsed references."""
    text = Path(path).read_text(encoding="utf-8")
    section = find_section(text)
    if section is None:
        raise UsageError(f"no references section found in {path} "
                         f"(looked for a heading such as {', '.join(NAMES)})")
    lines = text.splitlines()
    body = "\n".join(lines[section.start:section.end])
    references = [parse_reference(raw) for raw in split_entries(body)]
    return Extraction(path=str(path), section=section, references=references)

"""Clients for bibliographic services, all through :mod:`bib_curator.http`.

Each client returns a :class:`Record`, the small common shape the checks
compare entries against.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Record:
    source: str  # "CrossRef", "arXiv", ...
    title: str = ""
    # CrossRef keeps a subtitle apart ("When does pretraining help?" +
    # "assessing self-supervised ..."); see full_title. Review fix-1.
    subtitle: str = ""
    authors: list[str] = field(default_factory=list)  # family names, in order
    venues: list[str] = field(default_factory=list)  # container titles (full and short)
    years: list[int] = field(default_factory=list)  # every year the source gives
    doi: str = ""
    arxiv_id: str = ""
    abstract: str = ""  # as the source gives it (JATS, HTML, plain text)
    # Used to build BibTeX entries (``add``) and candidates (``find``):
    names: list[str] = field(default_factory=list)  # full names, "Family, Given"
    kind: str = ""  # the source's type (journal-article, proceedings-article, ...)
    volume: str = ""
    number: str = ""
    pages: str = ""
    publisher: str = ""
    url: str = ""
    citations: int | None = None

    @property
    def full_title(self) -> str:
        """The title with its subtitle, ``Title: Subtitle``, as it is cited."""
        if not self.subtitle:
            return self.title
        sep = " " if self.title.rstrip().endswith((":", "?", "!", ".")) else ": "
        sub = self.subtitle
        if self.title.rstrip().endswith(":"):
            sub = sub[:1].upper() + sub[1:]
        return self.title.rstrip() + sep + sub

    @property
    def venue(self) -> str:
        return self.venues[0] if self.venues else ""

    @property
    def year(self) -> int:
        return self.years[0] if self.years else 0

import pytest

from bib_curator import bib


@pytest.mark.parametrize(
    "source, keys",
    [
        (r"\cite{a}", ["a"]),
        (r"\citep{a, b}", ["a", "b"]),
        (r"\citet{a}", ["a"]),
        (r"\parencite{a}", ["a"]),
        (r"\textcite{a}", ["a"]),
        (r"\autocite{a}", ["a"]),
        (r"\footcite{a}", ["a"]),
        (r"\nocite{a}", ["a"]),
        (r"\nocite{*}", []),
        (r"\Citet{a}", ["a"]),
        (r"\Citep*{a}", ["a"]),
        (r"\citealp{a}", ["a"]),
        (r"\citeauthor{a}", ["a"]),
        (r"\Textcite{a}", ["a"]),
        (r"\citep[see][p.~3]{a}", ["a"]),
        (r"\citep[p.~3]{a,b}", ["a", "b"]),
        (r"\autocite[12]{a}", ["a"]),
        ("\\citep{a,\n  b}", ["a", "b"]),
        (r"\citep{a,,b, }", ["a", "b"]),
        (r"\ref{a} \label{b}", []),
    ],
)
def test_cited_keys_every_variant(source, keys):
    assert bib.cited_keys_in_text(source) == keys


def test_cited_keys_order_and_set(fixtures):
    tex = fixtures / "sample.tex"
    in_order = bib.extract_cited_keys_in_order(tex)
    assert in_order == [
        "Wong2015Learning",
        "Smith2015Data",
        "Patel2016Models",
        "Adams1999Early",
        "Lee2020Deep",
        "Kim2018Graphs",
        "Garcia2021Survey",
        "Missing2000Ghost",
        "NoYear",
    ]
    assert bib.extract_cited_keys(tex) == set(in_order)


def test_round_trip_keeps_order_and_nonstandard_types(fixtures, tmp_path):
    db = bib.load_bibliography(fixtures / "sample.bib")
    ids = [e["ID"] for e in db.entries]
    types = {e["ID"]: e["ENTRYTYPE"] for e in db.entries}
    assert ids[0] == "Smith2015Data"
    assert types["Lee2020Deep"] == "online"
    assert types["Garcia2021Survey"] == "software"
    # common_strings: the month macro is expanded; @string macros resolved.
    smith = db.entries_dict["Smith2015Data"]
    assert smith["month"] == "March"
    assert smith["journal"] == "Journal of Legal Analysis"

    out = tmp_path / "out.bib"
    bib.write_bibliography(db, out)
    text = out.read_text(encoding="utf-8")
    assert "\n  author = {Smith, John and Doe, Jane}," in text  # two-space indent
    again = bib.load_bibliography(out)
    assert [e["ID"] for e in again.entries] == ids
    assert {e["ID"]: e["ENTRYTYPE"] for e in again.entries} == types


def test_filter_bibliography_orders(fixtures):
    keys = ["Kim2018Graphs", "Smith2015Data", "Nope"]
    by_list, missing = bib.filter_bibliography(fixtures / "sample.bib", keys)
    assert [e["ID"] for e in by_list.entries] == ["Kim2018Graphs", "Smith2015Data"]
    assert missing == {"Nope"}
    by_set, _ = bib.filter_bibliography(fixtures / "sample.bib", set(keys))
    assert [e["ID"] for e in by_set.entries] == ["Smith2015Data", "Kim2018Graphs"]


@pytest.mark.parametrize(
    "year, expected",
    [("2015", 2015), ("2015a", 2015), ("{2015}", 2015), ("  1999", 1999), ("forthcoming", 0), ("", 0), (None, 0)],
)
def test_year_of(year, expected):
    entry = {} if year is None else {"year": year}
    assert bib.year_of(entry) == expected


def test_years_by_key(fixtures):
    years = bib.years_by_key(fixtures / "sample.bib")
    assert years["Adams1999Early"] == 1999
    assert years["Uncited2010Nothing"] == 2010
    assert years["NoYear"] == 0


def test_parenthetical_citations_lines():
    text = "x\n\\citep{a, b}\n\\citet[p.~1]{c}\n\\cite{d}\n\\citep*{e,\nf}\n"
    found = list(bib.parenthetical_citations(text))
    assert found == [(2, ["a", "b"]), (3, ["c"]), (5, ["e", "f"])]


def test_only_bib_module_parses_bibtex():
    """No module other than bib.py imports bibtexparser."""
    from pathlib import Path

    import bib_curator

    package = Path(bib_curator.__file__).parent
    offenders = [
        str(p.relative_to(package))
        for p in package.rglob("*.py")
        if p.name != "bib.py" and "bibtexparser" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_setcitestyle_is_not_a_citation():
    # Review fix-1, found on a real manuscript: natbib's style options were
    # read as cited keys ("authoryear", "round", "aysep={").
    source = (
        "\\setcitestyle{authoryear,round,aysep={},yysep={,},citesep={;}}\n"
        "\\citestyle{plainnat}\n"
        "Text \\citep{Smith2015DataLaw} and \\citeauthor{Doe2020AB}.\n"
    )
    assert bib.cited_keys_in_text(source) == ["Smith2015DataLaw", "Doe2020AB"]


def test_entry_spans_and_splice():
    # Review fix-1: only changed entries are re-written by abstracts.
    text = (
        "@comment{x}\n% note\n@article{A, title = {T {nested} }}\n"
        "@misc(B, title = {Q})\n@string{s = {v}}\n"
    )
    spans = bib.entry_spans(text)
    assert set(spans) == {"A", "B"}
    (a, b), = spans["A"]
    assert text[a:b] == "@article{A, title = {T {nested} }}"
    (c, d), = spans["B"]
    assert text[c:d] == "@misc(B, title = {Q})"
    new = bib.splice_entries(text, [{"ID": "B", "ENTRYTYPE": "misc", "title": "Q", "note": "N"}])
    assert new.startswith("@comment{x}\n% note\n@article{A, title = {T {nested} }}\n@misc{B,\n")
    assert new.endswith("}\n@string{s = {v}}\n")
    assert bib.splice_entries(text + "@misc{B, title={R}}\n", [{"ID": "B", "ENTRYTYPE": "misc"}]) is None

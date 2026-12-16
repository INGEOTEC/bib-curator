"""Offline tests of the plain-text bibliography parser (references.py)."""

import json
from pathlib import Path

import pytest

from bib_curator import UsageError
from bib_curator.cli import main
from bib_curator.references import (
    RawReference,
    extract,
    find_section,
    parse_reference,
    split_entries,
)

FIXTURE = Path(__file__).parent / "fixtures" / "manuscripts" / "review.md"


# --- find_section ---------------------------------------------------------------


@pytest.mark.parametrize("name", ["References", "Bibliography", "Literature Cited", "Works Cited",
                                  "Referencias", "Bibliografía", "Références", "REFERENCES", "references:"])
def test_find_section_each_heading(name):
    section = find_section(f"# Title\n\ntext\n\n## {name}\n\n1. A B. T. 2020.\n")
    assert section is not None
    assert (section.start, section.end) == (5, 7)
    assert section.heading == name


def test_find_section_heading_on_its_own_line():
    section = find_section("Intro\n\nReferences\n\n1. A B. T. 2020.\n")
    assert (section.start, section.end, section.heading) == (3, 5, "References")


def test_find_section_takes_the_last_match():
    text = "## References\n\nsee below\n\n## Discussion\n\nx\n\n## Bibliography\n\n1. A B. T. 2020.\n"
    section = find_section(text)
    assert section.heading == "Bibliography"
    assert section.start == 9


@pytest.mark.parametrize("stop", ["## Appendix", "# Appendix", "![](fig.png)", "| a | b |",
                                  "Supporting Information", "**Supporting Information**"])
def test_find_section_ends(stop):
    section = find_section(f"## References\n\n1. A B. T. 2020.\n\n{stop}\n\nmore\n")
    assert (section.start, section.end) == (1, 3)


def test_find_section_deeper_heading_does_not_end_it():
    section = find_section("## References\n\n1. A B. T. 2020.\n\n### Notes\n\n2. C D. U. 2021.\n")
    assert section.end == 7


def test_find_section_ends_at_end_of_file():
    section = find_section("## References\n\n1. A B. T. 2020.\n\n\n")
    assert (section.start, section.end) == (1, 3)


def test_find_section_none():
    assert find_section("# Title\n\nNo bibliography at all. See references in the text.\n") is None


# --- split_entries --------------------------------------------------------------


def numbers(entries):
    return [(e.number, e.inferred) for e in entries]


@pytest.mark.parametrize("fmt", ["{n}. ", "[{n}] ", "{n}) "])
def test_split_entries_each_marker(fmt):
    text = "\n\n".join(fmt.format(n=n) + f"Author{n} A. Title {n}. 2020." for n in (1, 2, 3))
    entries = split_entries(text)
    assert numbers(entries) == [(1, False), (2, False), (3, False)]
    assert entries[1].text == "Author2 A. Title 2. 2020."


def test_split_entries_infers_a_lost_number():
    text = "1. Siino M, Falco M. T one. 2020.\n\nTufiș D, Mitrofan M. T two. 2021.\n\n3. Doe J. T three. 2022."
    entries = split_entries(text)
    assert numbers(entries) == [(1, False), (2, True), (3, False)]
    assert entries[1].text.startswith("Tufiș D")


def test_split_entries_surname_comma_initial_is_a_new_entry():
    entries = split_entries("1. Doe, J. T one. 2020.\n\nSmith, A. T two. 2021.")
    assert numbers(entries) == [(1, False), (2, True)]


def test_split_entries_joins_a_continuation():
    text = "1. Doe J. In: Proceedings of the Conference on Things:\n\nSystem Demonstrations. Online: ACL; 2020.\n\n2. Roe R. T. 2021."
    entries = split_entries(text)
    assert numbers(entries) == [(1, False), (2, False)]
    assert entries[0].text == "Doe J. In: Proceedings of the Conference on Things: System Demonstrations. Online: ACL; 2020."


def test_split_entries_joins_lines_of_one_paragraph():
    entries = split_entries("1. Doe J. A title\nthat wraps. 2020.\n")
    assert entries[0].text == "Doe J. A title that wraps. 2020."


def test_split_entries_without_numbers():
    entries = split_entries("Doe J. First. 2020.\n\nthe second one is lowercase text\n\nRoe R. Third. 2021.")
    assert numbers(entries) == [(1, True), (2, True), (3, True)]


def test_split_entries_empty():
    assert split_entries("\n\n") == []


# --- parse_reference ------------------------------------------------------------


def parse(text, number=1):
    return parse_reference(RawReference(number, text))


def test_parse_vancouver_with_doi():
    ref = parse("Siino M, Falco M, Croce D, Rosso P. Exploring LLMs Applications in Law: A Literature Review. "
                "IEEE Access. 2025;13:18253–76. doi:10.1109/ACCESS.2025.3533217")
    assert ref.authors == ["Siino", "Falco", "Croce", "Rosso"]
    assert ref.et_al is False
    assert ref.title == "Exploring LLMs Applications in Law: A Literature Review"
    assert ref.venue == "IEEE Access"
    assert ref.year == 2025
    assert ref.doi == "10.1109/ACCESS.2025.3533217"
    assert ref.arxiv_id is None and ref.url is None
    assert ref.raw.startswith("Siino M") and ref.raw.endswith("3533217")


def test_parse_doi_is_clean():
    ref = parse("Gupta A. Title. Book. 2019. doi:10.1007/978-94-024-0881-2\\_17.")
    assert ref.doi == "10.1007/978-94-024-0881-2_17"
    assert "\\_" in ref.raw  # raw is kept whole
    assert parse("Doe J. T. J. 2020. DOI 10.1000/abc).").doi == "10.1000/abc"
    assert parse("Doe J. T. J. 2020. https://doi.org/10.1000/xyz.").doi == "10.1000/xyz"


def test_parse_arxiv_both_forms():
    assert parse("Doe J. T. 2017. arXiv: 1706.03762 [Preprint]").arxiv_id == "1706.03762"
    assert parse("Doe J. T. 2017. arXiv:1706.03762v2.").arxiv_id == "1706.03762"
    ref = parse("Doe J. T. 2025. doi:10.48550/arXiv.2503.00128")
    assert ref.arxiv_id == "2503.00128"
    assert ref.doi == "10.48550/arXiv.2503.00128"


def test_parse_url_is_not_a_doi_link():
    ref = parse("Ng A. T. J. 2001;14. Available from: https://papers.example.org/ng.pdf")
    assert ref.url == "https://papers.example.org/ng.pdf"
    assert ref.doi is None
    ref = parse("Ng A. T. J. 2001. https://doi.org/10.1000/x. Available from: https://example.org/page")
    assert ref.doi == "10.1000/x"
    assert ref.url == "https://example.org/page"


def test_parse_no_identifier():
    ref = parse("Okafor N, Smith J. A title? Proceedings of Things. Marseille: ELRA; 2018. p. 100–7.")
    assert (ref.doi, ref.arxiv_id, ref.url) == (None, None, None)
    assert ref.identifiers == []
    assert ref.title == "A title?"
    assert ref.year == 2018


def test_parse_et_al():
    ref = parse("Brown T, Mann B, et al. Language models are few-shot learners. NeurIPS. 2020;33.")
    assert ref.authors == ["Brown", "Mann"]
    assert ref.et_al is True
    assert ref.title == "Language models are few-shot learners"


def test_parse_venue_after_in():
    ref = parse("Doe J. A title. In: Proceedings of the Conference. Paris: ACL; 2019. p. 1–9.")
    assert ref.venue == "Proceedings of the Conference"


def test_parse_title_keeps_abbreviation_and_question_mark():
    assert parse("Ng A. On discriminative vs. generative classifiers. NIPS. 2001.").title == \
        "On discriminative vs. generative classifiers"
    assert parse("Doe J. Is it so? Journal. 2020.").title == "Is it so?"


def test_parse_year_ignores_ids_and_out_of_range():
    assert parse("Doe J. T. J. 1066;3. doi:10.1109/ACCESS.2025.3533217").year is None
    assert parse("Doe J. T. J. 2020.").year == 2020


def test_parse_unparseable_keeps_raw():
    ref = parse("just some words without structure")
    assert ref.raw == "just some words without structure"
    assert ref.authors == [] and ref.year is None


# --- extract --------------------------------------------------------------------


def test_extract_fixture():
    result = extract(FIXTURE)
    section = result.section
    lines = FIXTURE.read_text(encoding="utf-8").splitlines()
    assert lines[section.start - 1] == "## References"
    assert lines[section.end - 1].startswith("10. Smith")
    assert "Supporting" not in "\n".join(lines[section.start - 1:section.end])
    refs = result.references
    assert [r.number for r in refs] == list(range(1, 11))
    assert [r.number for r in refs if r.inferred] == [5]
    by_number = {r.number: r for r in refs}
    assert by_number[5].authors == ["Moreau", "Dubois", "Perrin"]
    assert by_number[4].doi == "10.1007/978-94-024-0881-2_17"
    assert by_number[2].doi == "10.1038/nature14539"
    assert by_number[3].arxiv_id == "1810.04805"
    assert by_number[3].doi == "10.48550/arXiv.1810.04805"
    assert by_number[1].arxiv_id == "1706.03762" and by_number[1].et_al
    assert by_number[7].url == "https://papers.example.org/ng2001.pdf"
    assert by_number[7].title == "On discriminative vs. generative classifiers"
    assert by_number[7].year == 2001
    assert by_number[9].raw.endswith("p. 1–9.") and "System Demonstrations" in by_number[9].raw
    assert by_number[9].authors == ["Lopez García", "Pérez-Díaz"]
    assert by_number[6].venue == "Proceedings of the Synthetic Language Resources Conference"
    assert [r.number for r in refs if not (r.doi or r.arxiv_id or r.url)] == [6, 8, 9, 10]


def test_extract_without_section(tmp_path):
    path = tmp_path / "x.md"
    path.write_text("# Title\n\nNothing here.\n", encoding="utf-8")
    with pytest.raises(UsageError, match="no references section"):
        extract(path)


# --- the command ----------------------------------------------------------------


def test_command_human_output(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no .bib-curator.json needed
    assert main(["references", str(FIXTURE)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f'references: lines 19-40 of {FIXTURE} (heading "References")'
    assert any(line.split()[:1] == ["5*"] for line in out)
    assert any("LeCun" in line and "2015" in line and "doi" in line for line in out)
    assert any("Brown et al." in line and " - " in line for line in out)
    assert "entries: 10" in out
    assert "with a DOI, arXiv id or URL: 6" in out
    assert "only a title: 4" in out
    assert "numbers inferred: 5" in out
    assert "Supporting" not in "\n".join(out)


def test_command_json(capsys):
    assert main(["references", str(FIXTURE), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"section", "references"}
    assert data["section"]["heading"] == "References"
    assert len(data["references"]) == 10
    assert set(data["references"][0]) >= {"number", "raw", "inferred", "doi", "arxiv_id", "url", "year", "authors",
                                          "et_al", "title", "venue"}


def test_command_without_section(tmp_path, capsys):
    path = tmp_path / "x.txt"
    path.write_text("Nothing to see.\n", encoding="utf-8")
    assert main(["references", str(path)]) == 2
    assert "no references section" in capsys.readouterr().err


def test_command_empty_section(tmp_path, capsys):
    path = tmp_path / "x.md"
    path.write_text("# T\n\n## References\n\n![](a.png)\n", encoding="utf-8")
    assert main(["references", str(path)]) == 2
    assert "no entries" in capsys.readouterr().err


def test_command_missing_file(tmp_path, capsys):
    assert main(["references", str(tmp_path / "nope.md")]) == 1

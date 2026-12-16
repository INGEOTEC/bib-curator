import pytest

from bib_curator import bib, http
from bib_curator.cli import main
from bib_curator.commands.verify_metadata import compare
from bib_curator.sources import arxiv, crossref

CROSSREF = "https://api.crossref.org/works/10.1038/nature14539"
ARXIV = "GET https://export.arxiv.org/api/query"


@pytest.fixture
def recorded(fixtures):
    return {
        CROSSREF: (fixtures / "http" / "crossref_nature14539.json").read_bytes(),
        ARXIV: (fixtures / "http" / "arxiv_1706.03762.xml").read_bytes(),
    }


@pytest.fixture
def entries(fixtures):
    return bib.load_bibliography(fixtures / "metadata.bib").entries_dict


def test_crossref_parse(fixtures):
    import json

    record = crossref.parse(json.loads((fixtures / "http" / "crossref_nature14539.json").read_text()))
    assert record.title == "Deep learning"
    assert record.authors == ["LeCun", "Bengio", "Hinton"]
    assert record.venue == "Nature"
    assert record.year == 2015
    assert record.doi == "10.1038/nature14539"


def test_arxiv_parse(fixtures):
    (record,) = arxiv.parse((fixtures / "http" / "arxiv_1706.03762.xml").read_bytes())
    assert record.title == "Attention Is All You Need"
    assert record.authors[:3] == ["Vaswani", "Shazeer", "Parmar"]
    assert len(record.authors) == 8
    assert record.years == [2017]
    assert record.arxiv_id == "1706.03762"


def test_arxiv_waits_between_requests(fixtures, web, monkeypatch):
    sleeps = []
    monkeypatch.setattr(http, "_sleep", sleeps.append)
    monkeypatch.setattr(arxiv, "_last_request", None)
    web({ARXIV: (fixtures / "http" / "arxiv_1706.03762.xml").read_bytes()})
    arxiv.fetch("1706.03762")
    arxiv.fetch("1706.03762")
    assert len(sleeps) == 1 and 0 < sleeps[0] <= arxiv.DELAY


def test_correct_entries_have_no_findings(entries, fixtures):
    import json

    record = crossref.parse(json.loads((fixtures / "http" / "crossref_nature14539.json").read_text()))
    assert compare(entries["LeCun2015DeepLearning"], record) == []
    (arx,) = arxiv.parse((fixtures / "http" / "arxiv_1706.03762.xml").read_bytes())
    assert compare(entries["Vaswani2017AttentionNeed"], arx) == []


@pytest.mark.parametrize(
    "key, field",
    [
        ("Bengio2015DeepLearning", "authors"),
        ("LeCun2015DeepEveryone", "title"),
        ("LeCun2015DeepLearningScience", "venue"),
    ],
)
def test_one_finding_per_mismatch_kind(entries, fixtures, key, field):
    import json

    record = crossref.parse(json.loads((fixtures / "http" / "crossref_nature14539.json").read_text()))
    findings = compare(entries[key], record)
    assert [f.field for f in findings] == [field]


def test_three_mismatches_in_one_entry_are_three_findings(fixtures):
    import json

    record = crossref.parse(json.loads((fixtures / "http" / "crossref_nature14539.json").read_text()))
    entry = {
        "ID": "X", "author": "Hinton, Geoffrey and LeCun, Yann and Bengio, Yoshua",
        "title": "Shallow learning", "journal": "Science", "year": "2015",
    }
    assert [f.field for f in compare(entry, record)] == ["title", "authors", "venue"]


def test_command_end_to_end(fixtures, recorded, web, capsys):
    web(recorded)
    code = main(["verify-metadata", str(fixtures / "metadata.tex"), str(fixtures / "metadata.bib")])
    out = capsys.readouterr().out
    assert code == 1
    assert "MISMATCH Bengio2015DeepLearning  authors" in out
    assert "MISMATCH LeCun2015DeepEveryone  title" in out
    assert "MISMATCH LeCun2015DeepLearningScience  venue" in out
    assert "MISMATCH Vaswani2018AttentionNeed  year" in out
    assert "MISMATCH LeCun2015DeepLearning " not in out
    assert "MISMATCH Vaswani2017AttentionNeed" not in out
    assert "skipped  Nobody2000Book  (no DOI or arXiv id)" in out
    assert "7 cited entries: 6 checked, 4 finding(s), 0 could not be checked, 1 skipped" in out


def test_correct_file_exits_0(tmp_path, fixtures, recorded, web, capsys):
    (tmp_path / "a.tex").write_text(r"\citep{LeCun2015DeepLearning,Vaswani2017AttentionNeed}")
    (tmp_path / "a.bib").write_text((fixtures / "metadata.bib").read_text())
    web(recorded)
    assert main(["verify-metadata", str(tmp_path / "a.tex"), str(tmp_path / "a.bib")]) == 0


def test_unknown_doi_is_a_finding(tmp_path, web, capsys):
    (tmp_path / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "a.bib").write_text("@article{A, title = {X}, doi = {10.9999/nope}}\n")
    web({"https://api.crossref.org/works/10.9999/nope": 404,
         "https://doi.org/doiRA/10.9999/nope": b'[{"DOI": "10.9999/nope", "status": "DOI does not exist"}]'})
    assert main(["verify-metadata", str(tmp_path / "a.tex"), str(tmp_path / "a.bib")]) == 1
    assert "identifier" in capsys.readouterr().out


@pytest.mark.parametrize("agency", ["DataCite", "OP"])
def test_doi_of_another_agency_is_skipped(tmp_path, web, capsys, agency):
    # Review fix-1, found on a real project: Zenodo (DataCite) and EU
    # Publications Office (OP) DOIs resolve but CrossRef answers 404.
    (tmp_path / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "a.bib").write_text("@misc{A, title = {X}, doi = {10.5281/zenodo.1}}\n")
    web({"https://api.crossref.org/works/10.5281/zenodo.1": 404,
         "https://doi.org/doiRA/10.5281/zenodo.1": f'[{{"DOI": "10.5281/zenodo.1", "RA": "{agency}"}}]'.encode()})
    assert main(["verify-metadata", str(tmp_path / "a.tex"), str(tmp_path / "a.bib")]) == 0
    out = capsys.readouterr().out
    assert f"skipped  A  (DOI registered with {agency}, not CrossRef)" in out
    assert "0 finding(s)" in out


@pytest.mark.parametrize(
    "answer, words",
    [
        (http.Response(status=429, headers={"Retry-After": "60"}), "too many requests"),
        ("timeout", "did not answer in time"),
        ("refused", "cannot reach CrossRef"),
        (503, "answered HTTP 503"),
    ],
)
def test_service_failures_in_plain_words(tmp_path, web, capsys, answer, words):
    (tmp_path / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "a.bib").write_text("@article{A, title = {X}, doi = {10.1/x}}\n")
    web({"https://api.crossref.org/works/10.1/x": answer})
    code = main(["verify-metadata", str(tmp_path / "a.tex"), str(tmp_path / "a.bib")])
    captured = capsys.readouterr()
    assert code == 1
    assert words in captured.out
    assert "Traceback" not in captured.out + captured.err


@pytest.mark.parametrize(
    "entry, expected",
    [
        ({"eprint": "1706.03762", "archiveprefix": "arXiv"}, "1706.03762"),
        ({"eprint": "arXiv:1706.03762v2"}, "1706.03762"),
        ({"url": "https://arxiv.org/pdf/2101.00001v1"}, "2101.00001"),
        ({"doi": "10.48550/arXiv.2101.00001"}, "2101.00001"),
        ({"url": "http://arxiv.org/abs/hep-th/9901001"}, "hep-th/9901001"),
        ({"eprint": "12345", "archiveprefix": "PubMed"}, ""),
        ({"doi": "10.1038/nature14539"}, ""),
    ],
)
def test_arxiv_id_of(entry, expected):
    assert bib.arxiv_id_of(entry) == expected


def test_arxiv_doi_goes_to_arxiv(tmp_path, fixtures, web, capsys):
    (tmp_path / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "a.bib").write_text(
        "@misc{A, author = {Vaswani, Ashish and others}, title = {Attention Is All You Need},"
        " year = {2017}, doi = {10.48550/arXiv.1706.03762}}\n"
    )
    opener = web({ARXIV: (fixtures / "http" / "arxiv_1706.03762.xml").read_bytes()})
    assert main(["verify-metadata", str(tmp_path / "a.tex"), str(tmp_path / "a.bib")]) == 0
    assert "id_list=1706.03762" in opener.requests[0][1]


# Review fix-1: false findings seen on a real multi-manuscript project, after
# the fact. Distilled, hand-written CrossRef messages.
def _crossref(**message):
    base = {"DOI": "10.1/x", "type": "journal-article", "issued": {"date-parts": [[1994]]}}
    return crossref.parse({"message": {**base, **message}})


@pytest.mark.parametrize(
    "ours",
    [
        "{The Pleadings Game - An exercise in computational dialectics}",
        "{The Pleadings Game: An Exercise in Computational Dialectics}",
        "{The Pleadings Game}",
    ],
)
def test_crossref_subtitle_is_part_of_the_title(ours):
    record = _crossref(title=["The Pleadings Game"], subtitle=["An exercise in computational dialectics"],
                       author=[{"family": "Gordon", "given": "Thomas F."}])
    entry = {"ID": "Gordon1994PleadingsDialectics", "title": ours, "author": "Gordon, Thomas F.",
             "year": "1994"}
    assert compare(entry, record) == []
    assert record.full_title == "The Pleadings Game: An exercise in computational dialectics"


def test_question_mark_title_with_subtitle():
    record = _crossref(title=["When does pretraining help?"], subtitle=["assessing self-supervised learning"])
    entry = {"ID": "K", "title": "{When does pretraining help?: Assessing self-supervised learning}"}
    assert compare(entry, record) == []
    assert record.full_title == "When does pretraining help? assessing self-supervised learning"


def test_unicode_hyphen_dash_and_sharp_s_match_latex():
    record = _crossref(
        title=["Hallucination‐Free? Assessing the Reliability of Leading\n  <scp>AI</scp>\n  Tools"],
        author=[{"family": "Großberger", "given": "Lukas"}],
    )
    entry = {"ID": "K", "title": "{Hallucination-Free? Assessing the Reliability of Leading AI Tools}",
             "author": r"Gro{\ss}berger, Lukas", "year": "1994"}
    assert compare(entry, record) == []
    dash = _crossref(title=["Legal codes—part I: analysis"])
    assert compare({"ID": "K", "title": "{Legal codes---part I: analysis}"}, dash) == []


def test_findings_are_printed_on_one_line(tmp_path, web, capsys):
    (tmp_path / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "a.bib").write_text("@article{A, title = {Other}, doi = {10.1/x}}\n")
    web({"https://api.crossref.org/works/10.1/x":
         b'{"message": {"DOI": "10.1/x", "title": ["Leading\\n   <scp>AI</scp>\\n   Tools"]}}'})
    assert main(["verify-metadata", str(tmp_path / "a.tex"), str(tmp_path / "a.bib")]) == 1
    assert "    CrossRef: Leading <scp>AI</scp> Tools\n" in capsys.readouterr().out


def test_verify_metadata_on_a_quarto_document(tmp_path, web, capsys):
    (tmp_path / "a.qmd").write_text("Cited [@A; @C] and @sec-x, `@code`.\n")
    (tmp_path / "a.bib").write_text("@article{A, title = {t}}\n@article{B, title = {t}}\n@article{C, title = {t}}\n")
    web({})
    assert main(["verify-metadata", str(tmp_path / "a.qmd"), str(tmp_path / "a.bib")]) == 0
    out = capsys.readouterr().out
    assert "skipped  A" in out and "skipped  C" in out and "skipped  B" not in out
    assert "2 cited entries" in out


def test_verify_metadata_on_a_quarto_project_lists_each_key_once(fixtures, web, capsys):
    book = fixtures / "quarto_book"
    web({})
    assert main(["verify-metadata", str(book / "_quarto.yml"), str(book / "references.bib")]) == 0
    out = capsys.readouterr().out
    skipped = [line.split()[1] for line in out.splitlines() if line.startswith("skipped")]
    assert skipped == ["alpha2000", "beta2010", "gamma2015", "epsilon2005", "delta2020"]
    assert "5 cited entries" in out

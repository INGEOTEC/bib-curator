import json
import urllib.parse

import pytest

from bib_curator import http
from bib_curator.cli import main

OPENALEX = "https://api.openalex.org/works"
S2 = "https://api.semanticscholar.org/graph/v1/paper/search"
ARXIV = "https://export.arxiv.org/api/query"

S2_OK = {"total": 2, "data": [
    {"paperId": "p1", "title": "GerDaLIR: A German Dataset for Legal Information Retrieval",
     "authors": [{"name": "Marco Wrzalik"}, {"name": "Dirk Krechel"}], "year": 2021,
     "venue": "NLLP", "externalIds": {"DOI": "10.18653/v1/2021.nllp-1.13"}, "citationCount": 30,
     "abstract": None, "publicationTypes": ["Conference"]},
    {"paperId": "p2", "title": "Legal Pincite Retrieval", "authors": [{"name": "Ann Lee"}], "year": 2023,
     "venue": "", "externalIds": {"ArXiv": "2301.00001"}, "citationCount": 1,
     "abstract": "An abstract.", "publicationTypes": ["JournalArticle"]},
]}


@pytest.fixture
def recorded(fixtures):
    return {
        OPENALEX: (fixtures / "http" / "openalex_find_legal_ir.json").read_bytes(),
        S2: json.dumps(S2_OK),
        ARXIV: (fixtures / "http" / "arxiv_find_legal_ir.xml").read_bytes(),
    }


def params(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def test_openalex_answers(recorded, web, capsys, tmp_path):
    opener = web(recorded)
    assert main(["find", "legal", "information", "retrieval", "--bib", str(tmp_path / "none.bib")]) == 0
    out = capsys.readouterr().out
    assert "Source: OpenAlex (3 candidates)" in out
    assert "Legal Information Retrieval systems: State-of-the-art and open issues (2021)" in out
    assert "Sansone; Sperlí | Information Systems | cited by" in out
    assert "DOI 10.1016/j.is.2021.101967" in out
    assert "abstract: no" in out and "abstract: yes" in out
    assert "Semantic Scholar" not in out
    assert len(opener.requests) == 1
    query = params(opener.requests[0][1])
    assert query["search.title_and_abstract"] == "legal information retrieval"
    assert query["per-page"] == "20"


def test_filters(recorded, web, capsys):
    opener = web(recorded)
    main(["find", "legal", "IR", "--from-year", "2019", "--to-year", "2024", "--type", "article", "--limit", "3"])
    query = params(opener.requests[0][1])
    assert query["filter"] == "publication_year:2019-2024,type:article"
    assert query["per-page"] == "3"
    main(["find", "x", "--from-year", "2019"])
    assert params(opener.requests[1][1])["filter"] == "publication_year:>2018"


def test_marks_candidates_already_in_bib(recorded, web, capsys, tmp_path):
    (tmp_path / "refs.bib").write_text(
        "@article{Sansone2021LegalIssues, title = {Something}, doi = {10.1016/J.IS.2021.101967}}\n"
        "@inproceedings{Wrzalik2021GerDaLIRRetrieval, title = {{GerDaLIR}: A German Dataset for Legal "
        "Information Retrieval}}\n"
    )
    web(recorded)
    main(["find", "legal", "--bib", str(tmp_path / "refs.bib")])
    out = capsys.readouterr().out
    assert "[already in the .bib as Sansone2021LegalIssues]" in out
    assert "[already in the .bib as Wrzalik2021GerDaLIRRetrieval]" in out
    assert out.count("already in the .bib") == 2


def test_bib_from_configuration(recorded, web, capsys, tmp_path, monkeypatch):
    (tmp_path / "refs.bib").write_text("@article{X, title = {Legal information retrieval}}\n")
    (tmp_path / ".bib-curator.json").write_text(json.dumps({"manuscripts": [{"tex": "m.tex", "bib": "refs.bib"}]}))
    monkeypatch.chdir(tmp_path)
    web(recorded)
    main(["find", "legal"])
    assert "[already in the .bib as X]" in capsys.readouterr().out


@pytest.mark.parametrize(
    "failure, words",
    [
        (http.Response(status=429, body=b'{"error": "Daily budget of $0.10 exhausted"}'), "free daily budget"),
        (http.Response(status=429), "free daily budget"),
        ("timeout", "did not answer in time"),
        (http.Response(status=503), "answered HTTP 503"),
        ({"meta": {"count": 0, "timed_out": True}, "results": []}, "meta.timed_out"),
    ],
)
def test_falls_back_to_semantic_scholar(recorded, web, capsys, failure, words):
    if isinstance(failure, dict):
        failure = json.dumps(failure)
    recorded[OPENALEX] = failure
    opener = web(recorded)
    assert main(["find", "legal", "information", "retrieval", "--from-year", "2020", "--limit", "5"]) == 0
    out = capsys.readouterr().out
    assert "Source: Semantic Scholar (2 candidates)" in out
    assert words in out
    assert "DOI 10.18653/v1/2021.nllp-1.13" in out and "arXiv 2301.00001" in out
    assert "Traceback" not in out
    s2 = params([u for _, u, _ in opener.requests if "semanticscholar" in u][0])
    assert s2["query"] == "legal information retrieval" and s2["year"] == "2020-" and s2["limit"] == "5"
    if "budget" in words:
        assert "bib-curator keys set OPENALEX_API_KEY" in out


def test_both_fail_in_plain_words(recorded, fixtures, web, capsys):
    recorded[OPENALEX] = http.Response(status=429, body=b"budget exhausted")
    recorded[S2] = http.Response(status=429, body=(fixtures / "http" / "semanticscholar_429.json").read_bytes())
    web(recorded)
    assert main(["find", "legal"]) == 1
    out = capsys.readouterr().out
    assert "No source answered." in out
    assert "bib-curator keys set OPENALEX_API_KEY" in out
    assert "bib-curator keys set S2_API_KEY" in out
    assert "Traceback" not in out


def test_semantic_scholar_first_from_configuration(recorded, web, capsys, tmp_path, monkeypatch):
    (tmp_path / ".bib-curator.json").write_text(json.dumps({"sources": ["semanticscholar", "openalex"]}))
    monkeypatch.chdir(tmp_path)
    opener = web(recorded)
    main(["find", "legal"])
    assert "Source: Semantic Scholar" in capsys.readouterr().out
    assert len(opener.requests) == 1 and "semanticscholar" in opener.requests[0][1]


def test_arxiv_preprints(recorded, web, capsys):
    opener = web(recorded)
    assert main(["find", "legal", "information", "retrieval", "--arxiv", "--from-year", "2021", "--to-year",
                 "2021"]) == 0
    out = capsys.readouterr().out
    assert "Source: arXiv (1 candidate)" in out  # the two 2026 preprints are filtered out
    assert "IITP@COLIEE 2019: Legal Information Retrieval using BM25 and BERT (2021)" in out
    assert "arXiv 2104.08653" in out or "DOI 10.13140/RG.2.2.24136.44804" in out
    arxiv_query = params([u for _, u, _ in opener.requests if "arxiv" in u][0])
    assert arxiv_query["search_query"] == "all:legal AND all:information AND all:retrieval"

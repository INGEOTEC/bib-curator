"""The public API, ``bib_curator.api``: the data it returns, that it never prints, and its errors.

Offline: the fake web of ``fakeweb.py`` and the recorded responses of ``fixtures/http``.
"""

import dataclasses
import inspect
import json
import os
import subprocess
import sys

import pytest

from bib_curator import BibCuratorError, UsageError, api, http
from conftest import git_init, run_git
from fakeweb import FakeWeb, cr_item

DOCUMENTED = {
    # exceptions
    "BibCuratorError", "UsageError", "RateLimitError",
    # result types
    "Record", "Reference", "Section", "Extraction", "Resolution", "Finding", "Note",
    "MetadataReport", "LinkResult", "OutOfOrder", "GuardResult", "AbstractResult",
    "Candidate", "SearchResult", "PruneResult",
    # constants and functions
    "DEFAULT_TIMEOUT", "read_bibliography", "cited_keys", "prune", "resolve", "build_entry",
    "find_references", "verify_links", "verify_metadata", "check_citation_order", "guard",
    "find_abstract", "extract_references",
}
FUNCTIONS = ("read_bibliography", "cited_keys", "prune", "resolve", "build_entry", "find_references",
             "verify_links", "verify_metadata", "check_citation_order", "guard", "find_abstract",
             "extract_references")


@pytest.fixture(autouse=True)
def nothing_is_printed(capsys):
    """No function of the API prints: the whole module runs under this check."""
    yield
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


@pytest.fixture
def fake():
    fake = FakeWeb()
    http.set_opener(fake)
    return fake


# --- the surface -------------------------------------------------------------------


def test_all_is_the_documented_set():
    assert set(api.__all__) == DOCUMENTED
    assert len(api.__all__) == len(DOCUMENTED)  # nothing twice
    for name in api.__all__:
        assert hasattr(api, name), name


def test_the_functions_have_docstrings_and_annotations():
    for name in FUNCTIONS:
        function = getattr(api, name)
        assert inspect.getdoc(function), name
        signature = inspect.signature(function)
        assert signature.return_annotation is not inspect.Signature.empty, name
        for parameter in signature.parameters.values():
            assert parameter.annotation is not inspect.Parameter.empty, (name, parameter.name)


def test_the_result_types_are_documented():
    for name in ("PruneResult", "Candidate", "SearchResult", "LinkResult", "OutOfOrder",
                 "AbstractResult", "MetadataReport", "GuardResult", "Resolution", "Finding"):
        assert inspect.getdoc(getattr(api, name)), name
        assert dataclasses.is_dataclass(getattr(api, name)), name


def test_the_exceptions_are_those_of_the_package():
    assert issubclass(api.UsageError, api.BibCuratorError)
    assert issubclass(api.RateLimitError, api.BibCuratorError)
    assert api.BibCuratorError is BibCuratorError and api.RateLimitError is http.RateLimitError


def test_importing_the_api_does_not_import_the_cli_or_print():
    code = "import sys; from bib_curator import api; print('bib_curator.cli' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         env={"PYTHONPATH": str(api.__file__).rsplit("/bib_curator/", 1)[0], "PATH": os.environ["PATH"]})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False"


# --- the bibliography --------------------------------------------------------------


def test_read_bibliography(fixtures):
    entries = api.read_bibliography(fixtures / "sample.bib")
    keys = [e["ID"] for e in entries]
    assert keys[:3] == ["Smith2015Data", "Uncited2010Nothing", "Wong2015Learning"]
    assert entries[0]["ENTRYTYPE"] == "article"
    assert isinstance(entries, list)


def test_cited_keys_of_a_tex_file_in_order(fixtures):
    keys = api.cited_keys(fixtures / "sample.tex")
    assert keys[:3] == ["Wong2015Learning", "Smith2015Data", "Patel2016Models"]
    assert len(keys) == len(set(keys))
    assert "Uncited2010Nothing" not in keys


def test_cited_keys_of_a_pandoc_document(fixtures):
    keys = api.cited_keys(fixtures / "quarto" / "chapter.qmd")
    assert keys[:3] == ["nocitedA", "nocitedB", "hanna2018universal"]
    assert "sec-methods" not in keys


def test_cited_keys_of_a_quarto_project(fixtures):
    keys = api.cited_keys(fixtures / "quarto_site" / "_quarto.yml", fixtures / "quarto_site" / "site.bib")
    assert keys and len(keys) == len(set(keys))


def test_a_missing_file_is_a_bibcurator_error(tmp_path):
    for call in (lambda: api.read_bibliography(tmp_path / "no.bib"),
                 lambda: api.cited_keys(tmp_path / "no.tex"),
                 lambda: api.prune(tmp_path / "no.tex", tmp_path / "no.bib"),
                 lambda: api.extract_references(tmp_path / "no.md"),
                 lambda: api.check_citation_order(tmp_path / "no.tex", tmp_path / "no.bib")):
        with pytest.raises(BibCuratorError) as caught:
            call()
        assert "no." in str(caught.value)


# --- prune -------------------------------------------------------------------------


def test_prune_returns_the_cited_entries_and_writes_nothing_without_output(fixtures, tmp_path):
    result = api.prune(fixtures / "sample.tex", fixtures / "sample.bib")
    keys = [e["ID"] for e in result.entries]
    assert "Uncited2010Nothing" not in keys
    assert keys[0] == "Smith2015Data"  # the order of the .bib
    assert result.missing == ["Missing2000Ghost"]
    assert result.output is None and result.keep_all is False
    assert "Wong2015Learning" in result.cited


def test_prune_in_the_order_of_appearance_and_written(fixtures, tmp_path):
    out = tmp_path / "cited.bib"
    result = api.prune(fixtures / "sample.tex", fixtures / "sample.bib", out, order="appearance")
    assert [e["ID"] for e in result.entries][:2] == ["Wong2015Learning", "Smith2015Data"]
    assert result.output == out
    written = [e["ID"] for e in api.read_bibliography(out)]
    assert written == [e["ID"] for e in result.entries]
    assert "Uncited2010Nothing" not in written


def test_prune_nocite_star_keeps_everything(tmp_path):
    (tmp_path / "a.qmd").write_text("---\nnocite: '@*'\n---\n\nText [@A].\n")
    (tmp_path / "a.bib").write_text("@misc{A, title={A}}\n\n@misc{B, title={B}}\n")
    result = api.prune(tmp_path / "a.qmd", tmp_path / "a.bib")
    assert result.keep_all and [e["ID"] for e in result.entries] == ["A", "B"]


def test_prune_rejects_an_unknown_order(fixtures, tmp_path):
    with pytest.raises(UsageError, match="order"):
        api.prune(fixtures / "sample.tex", fixtures / "sample.bib", order="alphabetical")


# --- resolve and build_entry ------------------------------------------------------


def test_resolve_a_doi_and_build_its_entry(fake):
    fake.crossref["10.1038/nature14539"] = cr_item("Deep learning", "LeCun", "Yann", 2015,
                                                   "10.1038/nature14539", "Nature", more=[("Bengio", "Yoshua")])
    found = api.resolve("https://doi.org/10.1038/nature14539")
    assert found.status == "found" and found.source == "CrossRef"
    assert found.record.title == "Deep learning" and found.record.year == 2015
    entry = api.build_entry(found.record)
    assert entry["ID"] == "LeCun2015DeepLearning"
    assert entry["ENTRYTYPE"] == "article" and entry["journal"] == "Nature"
    assert entry["doi"] == "10.1038/nature14539"
    again = api.build_entry(found.record, existing_keys=["LeCun2015DeepLearning", "lecun2015deeplearninga"])
    assert again["ID"] == "LeCun2015DeepLearningb"


def test_resolve_an_arxiv_id(fake):
    fake.arxiv["1706.03762"] = ("Attention Is All You Need", "Ashish", "Vaswani", 2017)
    found = api.resolve("arXiv:1706.03762v2")
    assert found.status == "found" and found.record.arxiv_id == "1706.03762"
    entry = api.build_entry(found.record)
    assert entry["ENTRYTYPE"] == "misc" and entry["eprint"] == "1706.03762"
    assert entry["ID"] == "Vaswani2017AttentionNeed"


def test_resolve_a_title(fake):
    fake.searches.append(("generative classifiers", [
        cr_item("On discriminative vs. generative classifiers", "Ng", "Andrew", 2001, "10.1/ng", "NIPS")]))
    found = api.resolve("On discriminative vs. generative classifiers")
    assert found.status == "found" and found.record.doi == "10.1/ng"


def test_resolve_a_title_nobody_has_is_not_found(fake):
    found = api.resolve("A title that no service knows about")
    assert found.status == "not-found" and found.reason and found.record is None


def test_resolve_a_reference_of_a_plain_text_bibliography(fake, fixtures):
    fake.crossref["10.1038/nature14539"] = cr_item("Deep learning", "LeCun", "Yann", 2015,
                                                   "10.1038/nature14539", "Nature")
    extraction = api.extract_references(fixtures / "manuscripts" / "review.md")
    leCun = next(r for r in extraction.references if r.doi == "10.1038/nature14539")
    assert api.resolve(leCun).status == "found"


def test_a_service_that_fails_is_an_error_status_not_an_exception(fake):
    fake.failing["https://api.crossref.org"] = "timeout"
    found = api.resolve("10.1038/nature14539", timeout=1)
    assert found.status == "error" and found.reason


def test_resolve_an_empty_query_is_a_usage_error():
    with pytest.raises(UsageError):
        api.resolve("   ")


# --- find_references --------------------------------------------------------------


OPENALEX = "https://api.openalex.org/works"
S2 = "https://api.semanticscholar.org/graph/v1/paper/search"
ARXIV = "https://export.arxiv.org/api/query"


def test_find_references_marks_what_the_bibliography_has(fixtures, web, tmp_path):
    (tmp_path / "refs.bib").write_text(
        "@article{Sansone2021LegalIssues, title = {Something}, doi = {10.1016/J.IS.2021.101967}}\n")
    opener = web({OPENALEX: (fixtures / "http" / "openalex_find_legal_ir.json").read_bytes()})
    result = api.find_references("legal information retrieval", limit=3, from_year=2019, bibliography=tmp_path / "refs.bib")
    assert result.answered and result.notes == []
    assert len(result.candidates) == 3
    first = result.candidates[0]
    assert first.source == "OpenAlex"
    assert "Legal Information Retrieval" in first.record.title
    assert first.record.doi == "10.1016/j.is.2021.101967" and first.in_bibliography == "Sansone2021LegalIssues"
    assert [c.in_bibliography for c in result.candidates[1:]] == [None, None]
    assert "per-page=3" in opener.requests[0][1]
    assert len(opener.requests) == 1


def test_find_references_falls_back_to_semantic_scholar_and_adds_arxiv(fixtures, web):
    s2 = {"total": 1, "data": [{"paperId": "p1", "title": "GerDaLIR", "authors": [{"name": "Marco Wrzalik"}],
                                "year": 2021, "venue": "NLLP", "externalIds": {"DOI": "10.1/g"},
                                "citationCount": 3, "abstract": None, "publicationTypes": ["Conference"]}]}
    web({OPENALEX: 500, S2: json.dumps(s2), ARXIV: (fixtures / "http" / "arxiv_find_legal_ir.xml").read_bytes()})
    result = api.find_references("legal information retrieval", arxiv=True)
    sources = [c.source for c in result.candidates]
    assert sources[0] == "Semantic Scholar" and "arXiv" in sources
    assert result.notes and result.answered


def test_find_references_without_an_answer(web):
    web({"*": 500})
    result = api.find_references("anything", arxiv=True)
    assert result.candidates == [] and result.answered is False and result.notes


def test_find_references_validates_its_arguments():
    with pytest.raises(UsageError):
        api.find_references("x", limit=0)
    with pytest.raises(UsageError):
        api.find_references("   ")


# --- verify_links and verify_metadata -----------------------------------------------


def test_verify_links_matches_the_command(fixtures, web):
    web(json.loads((fixtures / "http" / "links_responses.json").read_text()))
    rows = api.verify_links(fixtures / "links.tex", fixtures / "links.bib")
    by_key = {row.key: row for row in rows}
    assert [row.key for row in rows] == sorted(by_key)
    assert by_key["DoiOk"].ok and by_key["DoiOk"].identifier.startswith("doi:")
    assert not by_key["NoIdent"].ok and by_key["NoIdent"].status == "no-identifier"
    assert not by_key["NotInBib"].ok and by_key["NotInBib"].status == "not-in-bib"
    assert not by_key["UrlDown"].ok
    assert all(isinstance(row, api.LinkResult) for row in rows)


def test_verify_metadata_reports_findings_without_printing(fixtures, web):
    web({
        "https://api.crossref.org/works/10.1038/nature14539": (fixtures / "http" / "crossref_nature14539.json").read_bytes(),
        "GET https://export.arxiv.org/api/query": (fixtures / "http" / "arxiv_1706.03762.xml").read_bytes(),
    })
    report = api.verify_metadata(fixtures / "metadata.tex", fixtures / "metadata.bib")
    assert isinstance(report, api.MetadataReport)
    assert (report.cited, report.checked) == (7, 6)
    assert sorted((f.key, f.field) for f in report.findings) == [
        ("Bengio2015DeepLearning", "authors"), ("LeCun2015DeepEveryone", "title"),
        ("LeCun2015DeepLearningScience", "venue"), ("Vaswani2018AttentionNeed", "year")]
    assert [(n.key, n.reason) for n in report.skipped] == [("Nobody2000Book", "no DOI or arXiv id")]
    assert report.errors == [] and report.ok is False
    finding = next(f for f in report.findings if f.field == "year")
    assert finding.source == "arXiv" and finding.theirs == "2017"


def test_verify_metadata_of_a_service_that_fails_is_an_error_not_an_exception(tmp_path, web):
    (tmp_path / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "a.bib").write_text("@article{A, title = {X}, doi = {10.1/x}}\n")
    web({"*": 503})
    report = api.verify_metadata(tmp_path / "a.tex", tmp_path / "a.bib")
    assert [n.key for n in report.errors] == ["A"] and report.ok is False and report.findings == []


# --- citation order ----------------------------------------------------------------


def test_check_citation_order(fixtures):
    bad = api.check_citation_order(fixtures / "sample.tex", fixtures / "sample.bib")
    assert [(b.line, b.keys) for b in bad] == [
        (7, [("Patel2016Models", 2016), ("Adams1999Early", 1999)]),
        (12, [("Kim2018Graphs", 2018), ("NoYear", 0)]),
        (13, [("Garcia2021Survey", 2021), ("Lee2020Deep", 2020)]),
    ]
    assert all(b.file is None for b in bad)


def test_check_citation_order_in_order_is_an_empty_list(fixtures):
    assert api.check_citation_order(fixtures / "sorted.tex", fixtures / "sample.bib") == []


def test_check_citation_order_of_a_quarto_project_names_the_document(tmp_path):
    (tmp_path / "_quarto.yml").write_text("project:\n  type: default\n  render: [a.qmd]\nbibliography: r.bib\n")
    (tmp_path / "a.qmd").write_text("One [@New; @Old].\n")
    (tmp_path / "r.bib").write_text("@misc{New, title={N}, year={2020}}\n@misc{Old, title={O}, year={2010}}\n")
    (bad,) = api.check_citation_order(tmp_path / "_quarto.yml", tmp_path / "r.bib")
    assert bad.file.endswith("a.qmd") and bad.line == 1 and bad.keys == [("New", 2020), ("Old", 2010)]


# --- guard -------------------------------------------------------------------------


ORIGINAL = """@article{Smith2015Data, title = {Data and Law}, doi = {10.1/smith}, year = {2015}}

@article{Wong2015Learning, title = {Learning Things}, year = {2015}}

@misc{Lee2020Deep, title = {Deep Stuff}, year = {2020}}
"""


@pytest.fixture
def repo(tmp_path):
    repo = git_init(tmp_path / "repo")
    run_git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    run_git(repo, "config", "commit.gpgsign", "false")
    (repo / "refs.bib").write_text(ORIGINAL)
    run_git(repo, "add", ".")
    run_git(repo, "commit", "-q", "-m", "base")
    return repo


def test_guard_an_untouched_bibliography(repo):
    result = api.guard(repo / "refs.bib")
    assert result.ok and result.exists and result.ref == "main"
    assert (result.old_count, result.deleted, result.renamed, result.added) == (3, [], [], 0)


def test_guard_deleted_renamed_and_added(repo):
    text = (ORIGINAL.replace("@misc{Lee2020Deep, title = {Deep Stuff}, year = {2020}}\n", "")
            .replace("Smith2015Data", "Smith2015DataLaw")
            + "\n@misc{New2021Thing, title = {New}, year = {2021}}\n")
    (repo / "refs.bib").write_text(text)
    result = api.guard(repo / "refs.bib", ref="main")
    assert not result.ok
    assert result.deleted == ["Lee2020Deep"]
    assert result.renamed == [("Smith2015Data", "Smith2015DataLaw")]
    assert result.added == 1


def test_guard_a_file_that_is_new_has_nothing_to_guard(repo):
    (repo / "other.bib").write_text("@misc{A, title={A}}\n")
    result = api.guard(repo / "other.bib")
    assert result.exists is False and result.ok and result.ref == "main"


def test_guard_an_unknown_ref_is_a_bibcurator_error(repo):
    with pytest.raises(BibCuratorError, match="unknown git ref 'nope'"):
        api.guard(repo / "refs.bib", ref="nope")


# --- find_abstract -----------------------------------------------------------------

# Every word once: the fake web rebuilds the inverted index from a dict of words.
ABSTRACT = ("We rebuild abstracts from inverted indexes, one word at time, until every sentence "
            "comes out long enough for plausibility checks to believe")


def test_find_abstract(fake):
    fake.abstracts["10.1000/oa"] = ABSTRACT
    entry = {"ID": "OaDoi", "ENTRYTYPE": "article", "title": "Inverted Indexes in Practice", "doi": "10.1000/oa"}
    found = api.find_abstract(entry)
    assert found.text == ABSTRACT and found.source == "openalex"
    assert "abstract" not in entry  # the entry is not changed
    assert fake.urls("https://api.openalex.org/works/doi:10.1000/oa")


def test_find_abstract_with_nothing_found_says_what_got_in_the_way(fake):
    entry = {"ID": "Nothing", "ENTRYTYPE": "article", "title": "Nobody has this", "doi": "10.1000/none"}
    found = api.find_abstract(entry, sources=["crossref"])
    assert found.text is None and found.source is None
    assert isinstance(found.notes, list)
    assert not [url for url in fake.urls() if "openalex" in url]  # only the sources asked


def test_find_abstract_rejects_an_unknown_source_and_an_entry_without_key():
    with pytest.raises(UsageError, match="unknown source"):
        api.find_abstract({"ID": "A"}, sources=["nowhere"])
    with pytest.raises(UsageError, match="ID"):
        api.find_abstract({"title": "x"})


# --- extract_references ------------------------------------------------------------


def test_extract_references(fixtures):
    extraction = api.extract_references(fixtures / "manuscripts" / "review.md")
    assert extraction.section.heading == "References"
    refs = extraction.references
    assert refs[0].arxiv_id == "1706.03762" and refs[0].year == 2017
    assert refs[1].doi == "10.1038/nature14539" and refs[1].authors[0] == "LeCun"
    assert all(isinstance(r, api.Reference) for r in refs)


def test_extract_references_of_a_document_without_a_section_is_a_usage_error(tmp_path):
    (tmp_path / "a.md").write_text("# Title\n\nNo bibliography here.\n")
    with pytest.raises(UsageError, match="no references section"):
        api.extract_references(tmp_path / "a.md")

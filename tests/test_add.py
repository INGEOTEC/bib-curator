import datetime
import json
import subprocess

import pytest

from bib_curator import UsageError, bib
from bib_curator.cli import main
from bib_curator.commands.add import parse_identifier

CROSSREF = "https://api.crossref.org/works/10.1038/nature14539"
ARXIV = "GET https://export.arxiv.org/api/query"
EXISTING = """@article{Smith2015DataLaw,
  author = {Smith, John},
  title = {Data and Law},
  journal = {Journal of Legal Analysis},
  year = {2015},
  doi = {10.1000/smith}
}

@misc{Odd   ,  title={Hand formatted},   year=1999}
"""


@pytest.fixture
def routes(fixtures):
    return {
        CROSSREF: (fixtures / "http" / "crossref_nature14539.json").read_bytes(),
        "HEAD https://doi.org/10.1038/nature14539": 302,
        "https://api.openalex.org/works/doi:10.1038/nature14539": json.dumps({"abstract_inverted_index": {
            "Deep": [0], "learning": [1], "allows": [2], "computational": [3], "models": [4], "to": [5],
            "learn": [6], "representations": [7], "of": [8], "data.": [9]}}),
        ARXIV: (fixtures / "http" / "arxiv_1706.03762.xml").read_bytes(),
        "HEAD https://arxiv.org/abs/1706.03762": 200,
        "*": 404,
    }


@pytest.fixture
def refs(tmp_path):
    path = tmp_path / "refs.bib"
    path.write_text(EXISTING)
    return path


def today():
    return datetime.date.today().isoformat()


def test_add_doi_appends_block(routes, refs, web, capsys):
    web(routes)
    assert main(["add", "10.1038/nature14539", "--reason", "#12", "--bib", str(refs)]) == 0
    text = refs.read_text()
    assert text.startswith(EXISTING)  # nothing before changed, byte for byte
    tail = text[len(EXISTING):]
    assert tail.startswith(f"\n% Added for #12; verified against CrossRef on {today()}\n@article{{LeCun2015DeepLearning,")
    entry = bib.load_bibliography(refs).entries_dict["LeCun2015DeepLearning"]
    assert entry["abstract"] == "Deep learning allows computational models to learn representations of data."
    assert [e["ID"] for e in bib.load_bibliography(refs).entries] == ["Smith2015DataLaw", "Odd",
                                                                      "LeCun2015DeepLearning"]
    out = capsys.readouterr().out
    assert "added    LeCun2015DeepLearning  (DOI 10.1038/nature14539; abstract: openalex)" in out


def test_added_entry_passes_checks(routes, refs, web, capsys, tmp_path):
    web(routes)
    main(["add", "https://doi.org/10.1038/nature14539", "--reason", "#12", "--bib", str(refs)])
    tex = tmp_path / "m.tex"
    tex.write_text(r"\citep{LeCun2015DeepLearning}")
    capsys.readouterr()
    assert main(["verify-metadata", str(tex), str(refs)]) == 0
    assert main(["verify-links", str(tex), str(refs)]) == 0
    assert main(["key-names", str(refs)]) == 1  # the pre-existing 'Odd' key...
    assert "BAD LeCun" not in capsys.readouterr().out  # ...but not the added one


def test_add_arxiv(routes, refs, web, capsys):
    web(routes)
    assert main(["add", "arXiv:1706.03762v5", "--reason", "survey of transformers", "--bib", str(refs)]) == 0
    text = refs.read_text()
    assert f"% Added for survey of transformers; verified against arXiv on {today()}\n@misc{{Vaswani2017AttentionNeed," in text
    entry = bib.load_bibliography(refs).entries_dict["Vaswani2017AttentionNeed"]
    assert entry["eprint"] == "1706.03762" and entry["archiveprefix"] == "arXiv"
    assert entry["abstract"].startswith("The dominant sequence transduction models")


def test_dry_run_writes_nothing(routes, refs, web, capsys):
    web(routes)
    assert main(["add", "10.1038/nature14539", "--reason", "#12", "--bib", str(refs), "--dry-run"]) == 0
    assert refs.read_text() == EXISTING
    out = capsys.readouterr().out
    assert "would add LeCun2015DeepLearning" in out
    assert f"% Added for #12; verified against CrossRef on {today()}" in out
    assert "@article{LeCun2015DeepLearning," in out


def test_reason_is_required(refs, capsys):
    with pytest.raises(SystemExit) as info:
        main(["add", "10.1038/nature14539", "--bib", str(refs)])
    assert info.value.code == 2
    assert main(["add", "10.1038/nature14539", "--bib", str(refs), "--reason", "  "]) == 2


@pytest.mark.parametrize(
    "existing, words",
    [
        ("@article{Other, title = {X}, doi = {10.1038/NATURE14539}}\n", "already in"),
        ("@article{LeCun2015DeepLearning, title = {Deep Learning}}\n", "same key and title"),
    ],
)
def test_duplicates_refused(routes, tmp_path, web, capsys, existing, words):
    path = tmp_path / "refs.bib"
    path.write_text(existing)
    web(routes)
    assert main(["add", "10.1038/nature14539", "--reason", "#1", "--bib", str(path)]) == 1
    assert words in capsys.readouterr().out
    assert path.read_text() == existing


def test_duplicate_arxiv_refused(routes, tmp_path, web, capsys):
    path = tmp_path / "refs.bib"
    existing = "@misc{Paper, title = {T}, url = {https://arxiv.org/abs/1706.03762v2}}\n"
    path.write_text(existing)
    opener = web(routes)
    assert main(["add", "1706.03762", "--reason", "#1", "--bib", str(path)]) == 1
    out = capsys.readouterr().out
    assert "already in" in out and "as Paper" in out
    assert opener.requests == []  # refused before asking anyone
    assert path.read_text() == existing


def test_same_key_different_work_gets_suffix(routes, tmp_path, web, capsys):
    path = tmp_path / "refs.bib"
    existing = "@article{LeCun2015DeepLearning, title = {Deep Learning for Robots}, year = {2015}}\n"
    path.write_text(existing)
    web(routes)
    assert main(["add", "10.1038/nature14539", "--reason", "#1", "--bib", str(path)]) == 0
    assert "@article{LeCun2015DeepLearninga," in path.read_text()


def test_same_doi_twice_in_one_run(routes, refs, web, capsys):
    web(routes)
    assert main(["add", "10.1038/nature14539", "doi:10.1038/nature14539", "--reason", "#1", "--bib", str(refs)]) == 1
    assert refs.read_text().count("@article{LeCun2015DeepLearning") == 1


def test_titles_and_numbers_refused(refs, capsys):
    assert main(["add", "Deep learning", "--reason", "#1", "--bib", str(refs)]) == 2
    assert main(["add", "3", "--reason", "#1", "--bib", str(refs)]) == 2
    assert "not a DOI or an arXiv id" in capsys.readouterr().err
    assert refs.read_text() == EXISTING


def test_unresolvable_link_not_added(routes, refs, web, capsys):
    routes["HEAD https://doi.org/10.1038/nature14539"] = 404
    web(routes)
    assert main(["add", "10.1038/nature14539", "--reason", "#1", "--bib", str(refs)]) == 1
    assert "does not resolve" in capsys.readouterr().out
    assert refs.read_text() == EXISTING


def test_unknown_doi(routes, refs, web, capsys):
    web(routes)
    assert main(["add", "10.9999/nope", "--reason", "#1", "--bib", str(refs)]) == 1
    assert "CrossRef does not know it" in capsys.readouterr().out


def test_rate_limit_in_plain_words(routes, refs, web, capsys):
    from bib_curator import http

    routes[CROSSREF] = http.Response(status=429)
    web(routes)
    assert main(["add", "10.1038/nature14539", "--reason", "#1", "--bib", str(refs)]) == 1
    out = capsys.readouterr().out
    assert "CrossRef refused the request: too many requests (HTTP 429)" in out
    assert "Traceback" not in out


def test_missing_keys_reported_with_keys_set(routes, refs, web, capsys):
    routes["https://api.openalex.org/works/doi:10.1038/nature14539"] = 404
    web(routes)
    main(["add", "10.1038/nature14539", "--reason", "#1", "--bib", str(refs)])
    out = capsys.readouterr().out
    assert "abstract: none found" in out
    assert "bib-curator keys set SPRINGER_API_KEY" in out


def test_guard_passes_after_add(routes, tmp_path, web, capsys):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    git("init", "-q")
    git("symbolic-ref", "HEAD", "refs/heads/main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test")
    git("config", "commit.gpgsign", "false")
    path = repo / "refs.bib"
    path.write_text(EXISTING)
    git("add", ".")
    git("commit", "-q", "-m", "base")
    web(routes)
    assert main(["add", "10.1038/nature14539", "1706.03762", "--reason", "#5", "--bib", str(path)]) == 0
    capsys.readouterr()
    assert main(["guard", str(path), "--ref", "main"]) == 0
    assert "0 deleted, 0 renamed, 2 added" in capsys.readouterr().out


def test_bib_from_configuration(routes, tmp_path, web, monkeypatch, capsys):
    (tmp_path / "refs.bib").write_text(EXISTING)
    (tmp_path / ".bib-curator.json").write_text(json.dumps({"manuscripts": [{"tex": "m.tex", "bib": "refs.bib"}]}))
    monkeypatch.chdir(tmp_path)
    web(routes)
    assert main(["add", "10.1038/nature14539", "--reason", "#1"]) == 0
    assert "LeCun2015DeepLearning" in (tmp_path / "refs.bib").read_text()


@pytest.mark.parametrize(
    "text, parsed",
    [
        ("10.1038/nature14539", ("doi", "10.1038/nature14539")),
        ("https://doi.org/10.1038/nature14539", ("doi", "10.1038/nature14539")),
        ("doi:10.1038/nature14539", ("doi", "10.1038/nature14539")),
        ("1706.03762", ("arxiv", "1706.03762")),
        ("arXiv:1706.03762v5", ("arxiv", "1706.03762")),
        ("https://arxiv.org/abs/1706.03762v2", ("arxiv", "1706.03762")),
        ("https://arxiv.org/pdf/1706.03762.pdf", ("arxiv", "1706.03762")),
        ("10.48550/arXiv.1706.03762", ("arxiv", "1706.03762")),
        ("hep-th/9901001", ("arxiv", "hep-th/9901001")),
    ],
)
def test_parse_identifier(text, parsed):
    assert parse_identifier(text) == parsed


@pytest.mark.parametrize("text", ["Deep learning", "12", "nature14539", "10.1038"])
def test_parse_identifier_refuses(text):
    with pytest.raises(UsageError):
        parse_identifier(text)

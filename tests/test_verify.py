import json

import pytest

from bib_curator.cli import main
from bib_curator.commands import verify


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "main.tex").write_text(r"\citep{LeCun2015DeepLearning}")
    (tmp_path / "refs.bib").write_text(
        "@article{LeCun2015DeepLearning, author = {LeCun, Yann}, title = {Deep learning},"
        " year = {2015}, doi = {10.1038/nature14539}}\n"
    )
    monkeypatch.chdir(tmp_path)

    def configure(**fields):
        data = {"manuscripts": [{"tex": "main.tex", "bib": "refs.bib"}], **fields}
        (tmp_path / ".bib-curator.json").write_text(json.dumps(data))

    return configure


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fake(name, manuscript, config, args):
        seen.append(name)
        print(f"ran {name}")
        return 1 if name == "key-names" and getattr(fake, "fail", False) else 0

    monkeypatch.setattr(verify, "run_check", fake)
    return seen


def test_runs_only_enabled_checks(project, calls, capsys):
    project(checks=["cite-order", "verify-links"])
    assert main(["verify"]) == 0
    assert calls == ["verify-links", "cite-order"]
    out = capsys.readouterr().out
    assert "== verify-links:" in out and "== cite-order:" in out
    assert "all checks passed: verify-links, cite-order" in out


def test_default_runs_all_five(project, calls):
    project()
    assert main(["verify"]) == 0
    assert calls == ["verify-links", "verify-metadata", "key-names", "cite-order", "guard"]


def test_only_option(project, calls):
    project(checks=["cite-order"])
    assert main(["verify", "--only", "key-names"]) == 0
    assert calls == ["key-names"]


def test_any_failure_exits_1(project, monkeypatch, capsys):
    project(checks=["key-names", "cite-order"])
    # real checks, no network needed: the key is fine, the order is fine...
    assert main(["verify"]) == 0
    # ...then break the key.
    text = open("refs.bib").read().replace("LeCun2015DeepLearning", "lecun")
    open("refs.bib", "w").write(text)
    open("main.tex", "w").write(r"\citep{lecun}")
    capsys.readouterr()
    assert main(["verify"]) == 1
    out = capsys.readouterr().out
    assert "FAILED: key-names" in out
    # Review fix-1: paths are shown relative to the working directory.
    assert "== key-names: main.tex refs.bib ==" in out
    assert "FAILED: key-names (refs.bib)" in out
    assert "BAD lecun" in out


def test_real_network_checks_go_through_fake_opener(project, web, fixtures, capsys):
    project(checks=["verify-links", "verify-metadata"])
    web({
        "HEAD https://doi.org/10.1038/nature14539": 302,
        "https://api.crossref.org/works/10.1038/nature14539":
            (fixtures / "http" / "crossref_nature14539.json").read_bytes(),
    })
    code = main(["verify"])
    out = capsys.readouterr().out
    # The fixture entry lists one author; CrossRef has three: an authors finding.
    assert code == 1
    assert "MISMATCH LeCun2015DeepLearning  authors" in out
    assert "FAILED: verify-metadata" in out and "verify-links (" not in out.split("FAILED:")[1]


def test_check_error_is_reported_not_raised(project, capsys):
    project(checks=["cite-order"])
    open("main.tex", "w").close()
    import os

    os.remove("main.tex")
    assert main(["verify"]) == 1
    out = capsys.readouterr().out
    assert "error:" in out and "FAILED: cite-order" in out


def test_unknown_check_in_configuration(project, capsys):
    project(checks=["spelling"])
    assert main(["verify"]) == 2
    assert "unknown check" in capsys.readouterr().err

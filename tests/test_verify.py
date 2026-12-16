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
        return 1 if name == "cite-order" and getattr(fake, "fail", False) else 0

    monkeypatch.setattr(verify, "run_check", fake)
    return seen


def test_runs_only_enabled_checks(project, calls, capsys):
    project(checks=["cite-order", "verify-links"])
    assert main(["verify"]) == 0
    assert calls == ["verify-links", "cite-order"]
    out = capsys.readouterr().out
    assert "== verify-links:" in out and "== cite-order:" in out
    assert "all checks passed: verify-links, cite-order" in out


def test_default_runs_all_four(project, calls):
    project()
    assert main(["verify"]) == 0
    assert calls == ["verify-links", "verify-metadata", "cite-order", "guard"]


def test_only_option(project, calls):
    project(checks=["verify-links", "cite-order"])
    assert main(["verify", "--only", "cite-order"]) == 0
    assert calls == ["cite-order"]


def test_only_key_names_is_a_usage_error(project, calls, capsys):
    project()
    with pytest.raises(SystemExit) as info:
        main(["verify", "--only", "key-names"])
    assert info.value.code == 2
    assert calls == []


def test_old_configuration_runs_the_other_checks_and_warns(project, calls, capsys):
    project(checks=["key-names", "cite-order"], key_pattern="^[A-Z]")
    assert main(["verify"]) == 0
    assert calls == ["cite-order"]
    captured = capsys.readouterr()
    assert "all checks passed: cite-order" in captured.out
    warnings = [line for line in captured.err.splitlines() if line.startswith("warning:")]
    assert len(warnings) == 1
    assert "key_pattern" in warnings[0] and "checks: key-names" in warnings[0]
    assert "obsolete" in warnings[0] and "0.4.0" in warnings[0]


def test_only_key_names_in_checks_falls_back_to_the_defaults(project, calls, capsys):
    project(checks=["key-names"])
    assert main(["verify"]) == 0
    assert calls == ["verify-links", "verify-metadata", "cite-order", "guard"]
    assert "obsolete" in capsys.readouterr().err


def test_any_failure_exits_1(project, monkeypatch, capsys):
    project(checks=["cite-order"])
    # a real check, no network needed: two cited works, in order...
    open("refs.bib", "a").write(
        "@article{Old2001Thing, author = {Old, A}, title = {Thing}, year = {2001}}\n"
    )
    open("main.tex", "w").write(r"\citep{Old2001Thing,LeCun2015DeepLearning}")
    assert main(["verify"]) == 0
    # ...then out of order.
    open("main.tex", "w").write(r"\citep{LeCun2015DeepLearning,Old2001Thing}")
    capsys.readouterr()
    assert main(["verify"]) == 1
    out = capsys.readouterr().out
    assert "FAILED: cite-order" in out
    # Review fix-1: paths are shown relative to the working directory.
    assert "== cite-order: main.tex refs.bib ==" in out
    assert "FAILED: cite-order (refs.bib)" in out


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

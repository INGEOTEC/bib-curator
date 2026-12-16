"""Regression against the original ``check_bib_links.py`` (d4e955b): the
same table of statuses, the same summary, the same exit code, and the same
requests, on recorded responses (``fixtures/http/links_responses.json``)."""

import json
import re

from bib_curator import http
from bib_curator.cli import main
from bib_curator.commands.verify_links import BROWSER_USER_AGENT


def translate(text: str) -> str:
    text = re.sub(r"^MAL ", "BAD ", text, flags=re.M)
    text = text.replace("sin-identificador", "no-identifier").replace("no-en-bib", "not-in-bib")
    text = text.replace("entradas citadas:", "cited entries:").replace("resuelven", "resolve")
    text = text.replace("sin identificador", "without identifier").replace("fallan o faltan", "fail or are missing")
    return text


def rows(text: str):
    """Each line split into columns (2+ spaces separate columns)."""
    return [re.split(r"\s{2,}", line.rstrip()) for line in text.splitlines()]


def responses(fixtures):
    return json.loads((fixtures / "http" / "links_responses.json").read_text())


def test_matches_original(fixtures, web, capsys):
    opener = web({k: v for k, v in responses(fixtures).items()})
    code = main(["verify-links", str(fixtures / "links.tex"), str(fixtures / "links.bib")])
    out = capsys.readouterr().out
    expected = translate((fixtures / "expected" / "verify_links.out").read_text(encoding="utf-8"))
    assert code == 1
    assert rows(out) == rows(expected)
    expected_requests = json.loads((fixtures / "expected" / "verify_links.requests.json").read_text())
    assert [f"{m} {u}" for m, u, _ in opener.requests] == expected_requests


def test_user_agents(fixtures, web, capsys):
    opener = web(responses(fixtures))
    main(["verify-links", str(fixtures / "links.tex"), str(fixtures / "links.bib")])
    for method, url, headers in opener.requests:
        agent = headers.get("User-agent")
        if url.startswith("https://doi.org/"):
            assert agent.startswith("bib-curator/"), url
        else:
            assert agent == BROWSER_USER_AGENT, url


def test_all_resolve_exit_0(tmp_path, web, capsys):
    (tmp_path / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "a.bib").write_text("@article{A, doi = {10.1/x}}\n")
    web({"HEAD https://doi.org/10.1/x": 302})
    assert main(["verify-links", str(tmp_path / "a.tex"), str(tmp_path / "a.bib")]) == 0
    out = capsys.readouterr().out
    assert "1 cited entries: 1 resolve, 0 without identifier, 0 fail or are missing" in out


def test_doi_is_not_followed(tmp_path, web):
    (tmp_path / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "a.bib").write_text("@article{A, doi = {10.1/x}}\n")
    seen = []

    def opener(request, timeout, follow):
        seen.append(follow)
        return http.Response(status=302)

    http.set_opener(opener)
    main(["verify-links", str(tmp_path / "a.tex"), str(tmp_path / "a.bib"), "--timeout", "3"])
    assert seen == [False]


def test_uses_configuration(tmp_path, web, monkeypatch, capsys):
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper" / "a.tex").write_text(r"\citep{A}")
    (tmp_path / "paper" / "a.bib").write_text("@misc{A, url = {https://example.org/a}}\n")
    (tmp_path / ".bib-curator.json").write_text(
        json.dumps({"manuscripts": [{"tex": "paper/a.tex", "bib": "paper/a.bib"}], "timeout": 4})
    )
    seen = []

    def opener(request, timeout, follow):
        seen.append(timeout)
        return http.Response(status=200)

    http.set_opener(opener)
    monkeypatch.chdir(tmp_path / "paper")
    assert main(["verify-links"]) == 0
    assert seen == [4.0]


def test_no_files_and_no_config_is_usage_error(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["verify-links"]) == 2
    assert "run /bib-curator:init" in capsys.readouterr().err


def test_verify_links_on_a_quarto_document(fixtures, web, capsys):
    web({})  # nothing is requested: the fixture's entries have no identifier
    quarto = fixtures / "quarto"
    assert main(["verify-links", str(quarto / "chapter.qmd"), str(quarto / "refs.bib")]) == 1
    out = capsys.readouterr().out
    listed = [line.split()[1] for line in out.splitlines() if line.startswith("BAD")]
    assert sorted(listed) == sorted(
        [
            "nocitedA", "nocitedB", "hanna2018universal", "mullainathan2017machine",
            "hoerl1970ridge", "athey2016recursive", "wager2018estimation", "smith:2020",
            "doe.2019", "suppressed2001", "braced_key", "endkey", "commakey", "semikey",
            "afterprice",
        ]
    )
    assert "neverCited" not in out and "sec-intro" not in out
    assert "15 cited entries" in out


def test_verify_links_quarto_checks_the_cited_keys(tmp_path, web, capsys):
    (tmp_path / "a.qmd").write_text("Cited [@A] and @sec-x and `@code`.\n")
    (tmp_path / "a.bib").write_text("@article{A, doi = {10.1/x}}\n@article{B, doi = {10.1/y}}\n")
    opener = web({"HEAD https://doi.org/10.1/x": 302})
    assert main(["verify-links", str(tmp_path / "a.qmd"), str(tmp_path / "a.bib")]) == 0
    assert [u for _, u, _ in opener.requests] == ["https://doi.org/10.1/x"]


def test_verify_links_on_a_quarto_project_checks_each_key_once(fixtures, web, tmp_path, capsys):
    import shutil

    book = tmp_path / "book"
    shutil.copytree(fixtures / "quarto_book", book)
    entries = "".join(
        f"@article{{{key}, doi = {{10.1/{key}}}}}\n"
        for key in ("alpha2000", "beta2010", "gamma2015", "delta2020", "epsilon2005", "unused1999")
    )
    (book / "references.bib").write_text(entries)
    opener = web({"*": 302})
    assert main(["verify-links", str(book / "_quarto.yml"), str(book / "references.bib")]) == 0
    urls = [url for _, url, _ in opener.requests]
    # alpha2000, beta2010 and gamma2015 are cited by several chapters: still one request each;
    # unused1999 is cited by none
    assert sorted(urls) == sorted(f"https://doi.org/10.1/{k}" for k in
                                  ("alpha2000", "beta2010", "gamma2015", "delta2020", "epsilon2005"))
    assert "5 cited entries: 5 resolve" in capsys.readouterr().out

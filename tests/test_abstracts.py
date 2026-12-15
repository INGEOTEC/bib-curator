"""``abstracts``: chain order, options, equal-title rule, reporting, and the
regression against the original ``add_abstracts.py`` (d4e955b)."""

import json
import re
import shutil
import urllib.parse

import pytest

from bib_curator import bib, credentials, http
from bib_curator.cli import main
from bib_curator.commands import abstracts as cmd

SECRET = "test-dummy-key-value-0001"


def norm(url: str) -> str:
    """The URL as the routes table writes it (see abstracts_routes.json)."""
    u = urllib.parse.unquote_plus(url)
    u = re.sub(r"([?&])api_key=[^&]*&?", r"\1", u).rstrip("?&")
    return u.replace("search.title=", "search=")


class Routes:
    """Fake opener: answers from a table keyed by normalised URL; anything else is a 404."""

    def __init__(self, fixtures, routes):
        self.fixtures = fixtures
        self.routes = routes
        self.seen = []  # normalised URLs
        self.raw = []  # (full url, headers)

    def __call__(self, request, timeout, follow):
        key = norm(request.full_url)
        self.seen.append(key)
        self.raw.append((request.full_url, dict(request.header_items())))
        value = self.routes.get(key, 404)
        if value in ("timeout", "refused"):
            import urllib.error

            if value == "timeout":
                raise TimeoutError("timed out")
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        if isinstance(value, int):
            return http.Response(status=value)
        body = b""
        if "file" in value:
            body = (self.fixtures / "http" / value["file"]).read_bytes()
        elif "json" in value:
            body = json.dumps(value["json"]).encode()
        elif "text" in value:
            body = value["text"].encode()
        return http.Response(status=value.get("status", 200), headers=value.get("headers", {}), body=body)


def regression_routes(fixtures):
    routes = json.loads((fixtures / "http" / "abstracts_routes.json").read_text())
    routes.pop("_comment")
    return routes


@pytest.fixture
def install(fixtures):
    def make(routes):
        opener = Routes(fixtures, routes)
        http.set_opener(opener)
        return opener

    return make


def translate(text: str) -> str:
    text = text.replace("ya-tenía  ", f"{'already-had':<17} ").replace("(título)", "(title)")
    text = text.replace(f"{'sin-resumen':<17}", f"{'no-abstract':<17}")
    text = text.replace("Entradas:", "Entries:").replace("resúmenes nuevos:", "new abstracts:")
    return text.replace("ya presentes:", "already present:").replace("sin resumen:", "without abstract:")


def test_matches_original(fixtures, tmp_path, install, monkeypatch, capsys):
    monkeypatch.setenv("SPRINGER_API_KEY", "dummy-springer")
    opener = install(regression_routes(fixtures))
    out_bib = tmp_path / "out.bib"
    assert main(["abstracts", str(fixtures / "abstracts.bib"), str(out_bib)]) == 0
    captured = capsys.readouterr()
    # Same entries with the same text as the original. Entries that got an
    # abstract are written exactly as the original writes them; the others
    # keep their original formatting (the original re-wrote the whole file;
    # review fix-1 keeps untouched entries and comments byte for byte).
    ours_text = out_bib.read_text(encoding="utf-8")
    theirs_text = (fixtures / "expected" / "abstracts.bib").read_text(encoding="utf-8")
    ours = bib.loads_bibliography(ours_text).entries
    theirs = bib.loads_bibliography(theirs_text).entries
    assert ours == theirs
    source = bib.load_bibliography(fixtures / "abstracts.bib").entries_dict
    ours_spans, theirs_spans = bib.entry_spans(ours_text), bib.entry_spans(theirs_text)
    filled = [e["ID"] for e in theirs if e.get("abstract") and not source[e["ID"]].get("abstract")]
    assert filled
    for key in filled:
        (a, b), (c, d) = ours_spans[key][0], theirs_spans[key][0]
        assert ours_text[a:b] == theirs_text[c:d]
    expected = translate((fixtures / "expected" / "abstracts.out").read_text(encoding="utf-8"))
    report = captured.out.split("\nNotes:")[0]
    # Labels are padded to 17 columns; "(título)" and "(title)" differ in length.
    squeeze = lambda text: [re.sub(r" +", " ", line) for line in text.splitlines()]  # noqa: E731
    assert squeeze(report) == squeeze(expected)
    assert captured.err == "Without abstract: Citation, NothingAnywhere\n"
    # CORE was asked (the addition), always after Semantic Scholar and before Springer.
    assert any(u.startswith("https://api.core.ac.uk/v3/search/works/") for u in opener.seen)


def test_order_and_fields_unchanged(fixtures, tmp_path, install, monkeypatch, capsys):
    install(regression_routes(fixtures))
    target = tmp_path / "refs.bib"
    shutil.copy(fixtures / "abstracts.bib", target)
    before = bib.load_bibliography(target).entries
    assert main(["abstracts", str(target)]) == 0
    after = bib.load_bibliography(target).entries
    assert [e["ID"] for e in after] == [e["ID"] for e in before]
    for old, new in zip(before, after):
        assert {k: v for k, v in new.items() if k != "abstract"} == {k: v for k, v in old.items() if k != "abstract"}
        if "abstract" in old:
            assert new["abstract"] == old["abstract"]


def test_chain_order_core_before_publishers(fixtures, tmp_path, install, monkeypatch, capsys):
    monkeypatch.setenv("SPRINGER_API_KEY", SECRET)
    monkeypatch.setenv("ELSEVIER_API_KEY", SECRET)
    (tmp_path / "a.bib").write_text("@article{A, title = {Nothing Found}, doi = {10.1/a}, eprint = {2101.00001}}\n")
    opener = install({})
    main(["abstracts", str(tmp_path / "a.bib")])
    hosts = []
    for url in opener.seen:
        host = urllib.parse.urlsplit(url).netloc
        label = {"api.openalex.org": "openalex", "export.arxiv.org": "arxiv", "api.crossref.org": "crossref",
                 "api.semanticscholar.org": "s2", "api.core.ac.uk": "core",
                 "api.springernature.com": "springer", "api.elsevier.com": "elsevier"}[host]
        if ("search" in url and label in ("openalex", "arxiv", "s2")) or "q=title:" in url:
            label += "-title"
        hosts.append(label)
    assert hosts == ["openalex", "openalex-title", "arxiv", "crossref", "s2", "core", "core-title",
                     "springer", "elsevier", "arxiv-title", "s2-title"]
    assert "search.title=" in opener.raw[1][0] and "search=" not in opener.raw[1][0].replace("search.title=", "")


def test_prefer_arxiv_order(tmp_path, install, capsys):
    (tmp_path / "a.bib").write_text("@article{A, title = {Nothing Found}, doi = {10.1/a}}\n")
    opener = install({})
    main(["abstracts", str(tmp_path / "a.bib"), "--prefer", "arxiv"])
    assert [urllib.parse.urlsplit(u).netloc for u in opener.seen] == [
        "api.crossref.org", "api.semanticscholar.org", "api.openalex.org", "api.core.ac.uk", "api.core.ac.uk",
        "export.arxiv.org", "api.semanticscholar.org", "api.openalex.org",
    ]


def test_sources_from_configuration(tmp_path, install, monkeypatch, capsys):
    (tmp_path / "a.bib").write_text("@article{A, title = {Nothing Found}, doi = {10.1/a}}\n")
    (tmp_path / ".bib-curator.json").write_text(json.dumps({"sources": ["crossref", "core"]}))
    monkeypatch.chdir(tmp_path)
    opener = install({})
    main(["abstracts", "a.bib"])
    assert [urllib.parse.urlsplit(u).netloc for u in opener.seen] == [
        "api.crossref.org", "api.core.ac.uk", "api.core.ac.uk",
    ]


def test_unknown_source_in_configuration(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.bib").write_text("@article{A, title = {X}}\n")
    (tmp_path / ".bib-curator.json").write_text(json.dumps({"sources": ["google"]}))
    monkeypatch.chdir(tmp_path)
    assert main(["abstracts", "a.bib"]) == 2
    assert "unknown source 'google'" in capsys.readouterr().err


def test_core_supplies_by_title(fixtures, tmp_path, install, capsys):
    (tmp_path / "a.bib").write_text("@misc{A, title = {Attention is all you need}}\n")
    install({'https://api.core.ac.uk/v3/search/works/?q=title:"attention is all you need"&limit=5':
             {"file": "core_title_attention.json"}})
    assert main(["abstracts", str(tmp_path / "a.bib")]) == 0
    assert "core (title)      A" in capsys.readouterr().out
    assert "The dominant sequence transduction" in (tmp_path / "a.bib").read_text()


def test_core_by_doi_with_key_in_header(tmp_path, install, monkeypatch, capsys):
    monkeypatch.setenv("CORE_API_KEY", SECRET)
    (tmp_path / "a.bib").write_text("@article{A, title = {T}, doi = {10.1/core}}\n")
    opener = install({'https://api.core.ac.uk/v3/search/works/?q=doi:"10.1/core"&limit=5': {"json": {
        "results": [{"doi": "10.1/core", "title": "T", "abstract": "An open-access copy keeps the abstract text."}]}}})
    main(["abstracts", str(tmp_path / "a.bib")])
    out = capsys.readouterr().out
    assert "core              A" in out
    core_headers = [h for u, h in opener.raw if "api.core.ac.uk" in u][0]
    assert core_headers["Authorization"] == f"Bearer {SECRET}"
    assert SECRET not in out


def test_title_match_requires_equal_normalised_titles(tmp_path, install, capsys):
    results = {"results": [
        {"title": "Attention Is All You Need In Speech Separation",
         "abstract_inverted_index": {"Near": [0], "miss": [1], "title": [2], "here": [3], "for": [4],
                                     "this": [5], "paper": [6], "on": [7], "speech": [8], "separation.": [9]}},
    ]}
    (tmp_path / "a.bib").write_text("@misc{A, title = {Attention Is All You Need}}\n")
    install({"https://api.openalex.org/works?search=Attention Is All You Need&per-page=5": {"json": results}})
    main(["abstracts", str(tmp_path / "a.bib")])
    assert "no-abstract       A" in capsys.readouterr().out

    results["results"][0]["title"] = "ATTENTION is all you need!"
    (tmp_path / "b.bib").write_text("@misc{B, title = {{A}ttention {I}s {A}ll {Y}ou {N}eed}}\n")
    install({"https://api.openalex.org/works?search=Attention Is All You Need&per-page=5": {"json": results}})
    main(["abstracts", str(tmp_path / "b.bib")])
    assert "openalex (title)  B" in capsys.readouterr().out


def test_only_and_overwrite(fixtures, tmp_path, install, capsys):
    target = tmp_path / "refs.bib"
    shutil.copy(fixtures / "abstracts.bib", target)
    routes = regression_routes(fixtures)
    opener = install(routes)
    main(["abstracts", str(target), "--only", "OaDoi", "HasAbstract"])
    out = capsys.readouterr().out
    assert out.splitlines()[:2] == [f"{'already-had':<17} HasAbstract", f"{'openalex':<17} OaDoi"]
    assert "already present: 9" in out
    assert all("10.1000/oa" in u for u in opener.seen)

    routes["https://api.openalex.org/works/doi:10.1000/oa"]["json"]["abstract_inverted_index"] = {
        "A": [0], "replaced": [1], "abstract": [2], "that": [3], "is": [4], "long": [5], "enough": [6], "here.": [7]}
    main(["abstracts", str(target), "--only", "OaDoi", "--overwrite"])
    assert "A replaced abstract that is long enough here." in bib.load_bibliography(target).entries_dict["OaDoi"][
        "abstract"]
    assert "already-had" not in capsys.readouterr().out


def test_no_option_takes_a_key(capsys):
    from bib_curator.cli import build_parser

    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    for name, subparser in sub.choices.items():
        for action in subparser._actions:
            for option in action.option_strings:
                assert "key" not in option.lower() or option == "--only", (name, option)
    with pytest.raises(SystemExit) as info:
        main(["abstracts", "x.bib", "--openalex-key", "abc"])
    assert info.value.code == 2


def test_openalex_key_from_credentials_never_printed(tmp_path, install, monkeypatch, capsys):
    credentials.set_value("OPENALEX_API_KEY", SECRET)
    (tmp_path / "a.bib").write_text("@article{A, title = {T}, doi = {10.1/a}}\n")
    opener = install({"https://api.openalex.org/works/doi:10.1/a": {"status": 500}})
    main(["abstracts", str(tmp_path / "a.bib")])
    captured = capsys.readouterr()
    assert f"api_key={SECRET}" in opener.raw[0][0]
    assert SECRET not in captured.out + captured.err


def test_openalex_budget_exhausted(tmp_path, install, capsys):
    (tmp_path / "a.bib").write_text("@article{A, title = {T}, doi = {10.1/a}}\n@article{B, title = {U}, doi = {10.1/b}}\n")
    opener = install({"https://api.openalex.org/works/doi:10.1/a": {"status": 429, "json": {
        "error": "Rate limit exceeded", "message": "You have used your daily budget of $0.10. Add an api_key."}}})
    assert main(["abstracts", str(tmp_path / "a.bib")]) == 0
    captured = capsys.readouterr()
    assert "free daily budget" in captured.out and "is exhausted" in captured.out
    assert "bib-curator keys set OPENALEX_API_KEY" in captured.out
    assert sum("api.openalex.org" in u for u in opener.seen) == 1  # not asked again
    assert "Traceback" not in captured.out + captured.err


def test_openalex_timed_out(fixtures, tmp_path, install, capsys):
    (tmp_path / "a.bib").write_text("@misc{A, title = {Slow Search}}\n")
    install({"https://api.openalex.org/works?search=Slow Search&per-page=5": {"json": {
        "meta": {"count": 0, "timed_out": True}, "results": []}}})
    main(["abstracts", str(tmp_path / "a.bib")])
    out = capsys.readouterr().out
    assert "OpenAlex cut the title search for A at 5 s (meta.timed_out)" in out


def test_semantic_scholar_429_without_key(tmp_path, install, capsys):
    (tmp_path / "a.bib").write_text("@article{A, title = {T}, doi = {10.1/a}}\n@article{B, title = {U}, doi = {10.1/b}}\n")
    opener = install({
        "https://api.semanticscholar.org/graph/v1/paper/DOI:10.1/a?fields=abstract": {"status": 429},
    })
    main(["abstracts", str(tmp_path / "a.bib")])
    out = capsys.readouterr().out
    assert ("Semantic Scholar answered 429 (too many requests) 1 time(s); it was not asked again in this run. "
            "Set S2_API_KEY with: bib-curator keys set S2_API_KEY") in out
    assert sum("semanticscholar" in u for u in opener.seen) == 1


def test_missing_keys_reported(tmp_path, install, capsys):
    (tmp_path / "a.bib").write_text("@article{A, title = {T}, doi = {10.1/a}}\n")
    install({})
    main(["abstracts", str(tmp_path / "a.bib")])
    out = capsys.readouterr().out
    assert "Springer Nature was skipped for 1 entry: SPRINGER_API_KEY is not set" in out
    assert "Elsevier was skipped for 1 entry: ELSEVIER_API_KEY is not set" in out
    assert "bib-curator keys set SPRINGER_API_KEY" in out
    assert "OPENALEX_API_KEY is not set" in out and "S2_API_KEY is not set" in out


@pytest.mark.parametrize("failure, words", [("timeout", "did not answer in time"), ("refused", "cannot reach CrossRef")])
def test_timeouts_and_connection_failures_in_plain_words(tmp_path, install, capsys, failure, words):
    (tmp_path / "a.bib").write_text("@article{A, title = {T}, doi = {10.1/a}}\n")
    install({"https://api.crossref.org/works/10.1/a": failure})
    assert main(["abstracts", str(tmp_path / "a.bib")]) == 0
    captured = capsys.readouterr()
    assert words in captured.out
    assert "Traceback" not in captured.out + captured.err


def test_elsevier_with_key(tmp_path, install, monkeypatch, capsys):
    monkeypatch.setenv("ELSEVIER_API_KEY", SECRET)
    (tmp_path / "a.bib").write_text("@article{A, title = {T}, doi = {10.1016/j.x}}\n")
    opener = install({"https://api.elsevier.com/content/abstract/doi/10.1016/j.x?httpAccept=application/json": {
        "json": {"abstracts-retrieval-response": {"coredata": {
            "dc:description": "Elsevier gives this abstract through its retrieval API with a key."}}}}})
    main(["abstracts", str(tmp_path / "a.bib")])
    out = capsys.readouterr().out
    assert "elsevier          A" in out
    headers = [h for u, h in opener.raw if "elsevier" in u][0]
    assert headers["X-els-apikey"] == SECRET
    assert SECRET not in out


def test_source_order_helper():
    assert cmd.source_order(None, None) == cmd.PREFER["openalex"]
    assert cmd.source_order("arxiv", ["core"]) == cmd.PREFER["arxiv"]
    assert cmd.source_order(None, ["Semantic-Scholar", "core", "core"]) == ("semanticscholar", "core")


def test_comments_and_untouched_entries_stay_byte_for_byte(tmp_path, install, capsys):
    # Review fix-1, found on a real project: the whole file used to be
    # re-written through bibtexparser, which moved every % comment (such as
    # the blocks add appends) to the top as @comment{...} and trimmed values.
    text = (
        "% Header comment of the project.\n"
        "@article{Kept,\n"
        "    title={Hand Formatted},   author = {Kept, Kim},\n"
        "    abstract = {Already here. }, year = 2000\n"
        "}\n"
        "\n"
        "% Added for #12; verified against CrossRef on 2026-12-14\n"
        "@article{Filled,\n  author = {Doe, Jane},\n  doi = {10.1/filled},\n  title = {Filled Here},\n"
        "  year = {2001}\n}\n"
        "\n% Trailing comment.\n"
    )
    target = tmp_path / "refs.bib"
    target.write_text(text, encoding="utf-8")
    words = "We study how comments survive when only one entry of a file is rewritten.".split()
    inverted = {w: [i] for i, w in enumerate(words)}
    install({"https://api.openalex.org/works/doi:10.1/filled": {"json": {"abstract_inverted_index": inverted}}})
    assert main(["abstracts", str(target)]) == 0
    after = target.read_text(encoding="utf-8")
    expected = text.replace(
        "@article{Filled,\n  author",
        "@article{Filled,\n  abstract = {We study how comments survive when only one entry of a file is rewritten.},\n  author",
    )
    assert after == expected


def test_nothing_new_leaves_the_file_untouched(tmp_path, install, capsys):
    text = "% c\n@article{Kept,   title={T}, abstract={A. }}\n"
    target = tmp_path / "refs.bib"
    target.write_text(text, encoding="utf-8")
    install({})
    assert main(["abstracts", str(target)]) == 0
    assert target.read_text(encoding="utf-8") == text

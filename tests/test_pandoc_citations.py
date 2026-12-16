"""Pandoc/Quarto citations: ``@key`` in ``.qmd``, ``.md``, ``.markdown``, ``.Rmd``."""

import pytest

from bib_curator import bib

REAL_KEYS = [
    "nocitedA",
    "nocitedB",
    "hanna2018universal",
    "mullainathan2017machine",
    "hoerl1970ridge",
    "athey2016recursive",
    "wager2018estimation",
    "smith:2020",
    "doe.2019",
    "suppressed2001",
    "braced_key",
    "endkey",
    "commakey",
    "semikey",
    "afterprice",
]


def keys(text):
    return bib.pandoc_cited_keys_in_text(text)


def test_fixture_returns_exactly_the_real_keys_in_order(fixtures):
    text = (fixtures / "quarto" / "chapter.qmd").read_text(encoding="utf-8")
    assert keys(text) == REAL_KEYS


@pytest.mark.parametrize(
    "text, expected",
    [
        ("see [@a]", ["a"]),
        ("see [@a; @b]", ["a", "b"]),
        ("[see @a, p. 3; and @b, chap. 2]", ["a", "b"]),
        ("[-@a]", ["a"]),
        ("as @a says", ["a"]),
        ("(@a) says", ["a"]),
        ("the end @key.", ["key"]),
        ("a comma @key, then", ["key"]),
        ("a semicolon @key; then", ["key"]),
        ("a colon @key: then", ["key"]),
        ("in brackets [@key].", ["key"]),
        ("@{key}", ["key"]),
        ("@{doe 2019/x}", ["doe 2019/x"]),
        ("@smith:2020 and @doe.2019", ["smith:2020", "doe.2019"]),
        ("@a/b#c$d%e&f+g?h<i>j~k", ["a/b#c$d%e&f+g?h<i>j~k"]),
        ("@_under and @9digit", ["_under", "9digit"]),
        ("@a @b @a", ["a", "b"]),
        ("@sec_x and @fig", ["sec_x", "fig"]),  # not a cross-reference: no dash
        ("@section-one", ["section-one"]),  # 'section' is not 'sec'
    ],
)
def test_is_a_citation(text, expected):
    assert keys(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "@sec-intro",
        "@fig-plot",
        "@tbl-results",
        "@eq-ridge",
        "@lst-code",
        "@thm-main",
        "@lem-a",
        "@cor-a",
        "@prp-a",
        "@cnj-a",
        "@def-a",
        "@exm-a",
        "@exr-a",
        "@sol-a",
        "@rem-a",
        "@alg-a",
        "@{sec-intro}",
        "[@fig-a; @tbl-b]",
        "```{python}\n@jax.jit\ndef f(): pass\n```",
        "```\n@plain\n```",
        "~~~\n@tilde\n~~~",
        "````\n```\n@inner\n```\n````",
        "```{r}\nx <- 1 # @comment\n",  # a block that never closes runs to the end
        "`@inline`",
        "``a ` @double``",
        "`{python} x @ y`",
        "T.T @ T and T_sub @ w_cp",
        "$a @b$",
        "$$\nX @Y\n$$",
        "name@example.org",
        "a.b-c@d.example.org",
        r"escaped \@key",
        "<!-- @hidden [@a; @b] -->",
        "<!--\n@multi\n-->",
        "::: {#refs}\n:::",
        "a lone @ sign and @* star",
        "https://example.org/@user",
        "---\ntitle: x\nauthor: someone@example.org\n---\n",
    ],
)
def test_is_not_a_citation(text):
    assert keys(text) == []


def test_text_around_excluded_regions_still_counts():
    text = "```\n@no\n```\n[@yes]\n`@no` @also $@no$ @and <!-- @no --> @last"
    assert keys(text) == ["yes", "also", "and", "last"]


def test_money_is_not_math():
    assert keys("costs $5 and $10 [@a]") == ["a"]
    assert keys(r"escaped \$x @a\$") == ["a"]


def test_front_matter_other_fields_are_not_citations():
    text = '---\ntitle: "@notacitation"\nabstract: "see @other"\n---\n\nBody @real.\n'
    assert keys(text) == ["real"]


def test_front_matter_only_at_the_start():
    # A '---' later is a horizontal rule, not a front matter.
    assert keys("Intro @a\n\n---\nnocite: |\n  @b\n---\n") == ["a", "b"]


@pytest.mark.parametrize(
    "front, expected",
    [
        ("nocite: |\n  @a, @b", ["a", "b"]),
        ("nocite: |\n  @a\n  @b\ntitle: t", ["a", "b"]),
        ("nocite: '@a, @b'", ["a", "b"]),
        ('nocite: "@a; @b"', ["a", "b"]),
        ("nocite: [@a, @b]", ["a", "b"]),
        ("nocite:\n  - '@a'\n  - '@b'", ["a", "b"]),
        ("nocite: |\n  @*", ["*"]),
        ("nocite: '@*'", ["*"]),
        ("nocite: |\n  @a, @sec-x, @b", ["a", "b"]),
        ("title: t", []),
    ],
)
def test_nocite(front, expected):
    assert keys(f"---\n{front}\n---\n\nBody.\n") == expected


def test_nocite_keys_come_first_and_are_not_repeated():
    text = "---\nnocite: |\n  @b, @z\n---\n\nText @a and @b and @z.\n"
    assert keys(text) == ["b", "z", "a"]


def test_nocite_star_with_citations():
    text = "---\nnocite: '@*'\n---\n\nText [@a].\n"
    assert keys(text) == ["*", "a"]


def groups(text):
    return [(c.line, c.keys) for c in bib.pandoc_citation_groups(text)]


def test_groups_with_their_lines(fixtures):
    text = (fixtures / "quarto" / "chapter.qmd").read_text(encoding="utf-8")
    lines = text.splitlines()
    found = groups(text)
    assert found == [
        (17, ["athey2016recursive", "wager2018estimation"]),
        (18, ["athey2016recursive", "wager2018estimation"]),
        (21, ["wager2018estimation", "hoerl1970ridge", "doe.2019"]),
    ]
    for line, _ in found:
        assert "[" in lines[line - 1]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("[@a]", []),
        ("[@a, p. 3]", []),
        ("@a and @b", []),
        ("[@a; @b]", [(1, ["a", "b"])]),
        ("[see @a, p. 3; @b, chap. 2; @c]", [(1, ["a", "b", "c"])]),
        ("[-@a; @b]", [(1, ["a", "b"])]),
        ("[@a; @sec-x]", []),  # one citation and one cross-reference
        ("[@sec-x; @fig-y]", []),
        ("one [@a] two\n\nthree [@b; @c]", [(3, ["b", "c"])]),
        ("[@a and @b]", []),  # one citation: only ';' separates citations
        ("`[@a; @b]`", []),
        ("```\n[@a; @b]\n```\n[@c; @d]", [(4, ["c", "d"])]),
        ("<!-- [@a; @b] -->", []),
        ("[text](https://example.org/@x; @y)", []),
    ],
)
def test_groups(text, expected):
    assert groups(text) == expected


def test_group_lines_count_stripped_regions():
    text = "---\ntitle: t\n---\n\n```\ncode\n\nmore\n```\n\n<!--\n-->\n[@a; @b]\n"
    assert groups(text) == [(13, ["a", "b"])]


@pytest.mark.parametrize("name", ["a.qmd", "a.md", "a.Rmd", "a.QMD", "a.MD", "a.markdown", "dir.tex/a.qmd"])
def test_pandoc_extensions(tmp_path, name):
    path = tmp_path / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(r"[@pandoc; @other] \citep{latex}", encoding="utf-8")
    assert bib.is_pandoc_file(path)
    assert bib.extract_cited_keys_in_order(path) == ["pandoc", "other"]
    assert bib.extract_cited_keys(path) == {"pandoc", "other"}
    assert [c.keys for c in bib.citation_groups_in_file(path)] == [["pandoc", "other"]]


@pytest.mark.parametrize("name", ["a.tex", "a", "a.txt", "a.TEX", "a.qmd.tex", "md"])
def test_latex_otherwise(tmp_path, name):
    path = tmp_path / name
    path.write_text(r"[@pandoc; @other] \citep{x, y}", encoding="utf-8")
    assert not bib.is_pandoc_file(path)
    assert bib.extract_cited_keys_in_order(path) == ["x", "y"]
    assert [c.keys for c in bib.citation_groups_in_file(path)] == [["x", "y"]]


def test_nocite_star_in_a_file(tmp_path):
    path = tmp_path / "a.qmd"
    path.write_text("---\nnocite: '@*'\n---\n\n[@a].\n", encoding="utf-8")
    assert bib.cited_keys_in_file(path) == ["*", "a"]
    # Like \nocite{*} in LaTeX: no key of its own for the checks that verify the cited ones.
    assert bib.extract_cited_keys_in_order(path) == ["a"]

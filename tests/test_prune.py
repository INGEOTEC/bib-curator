"""Regression against the outputs of the original ``extract_bibliography.py``
(INGEOTEC/LegalIA-overleaf at d4e955b), stored in ``fixtures/expected/``."""

import shutil

import pytest

from bib_curator.cli import main

# The original messages were in Spanish; the port prints them in English.
TRANSLATIONS = [
    ("Citas encontradas en el .tex:", "Citations found in the .tex:"),
    ("Entradas escritas en", "Entries written to"),
    ("Advertencia: no se encontraron citas en", "Warning: no citations found in"),
    ("clave(s) citadas no se encontraron en", "cited key(s) not found in"),
    ("Advertencia:", "Warning:"),
]


def translate(text: str) -> str:
    for spanish, english in TRANSLATIONS:
        text = text.replace(spanish, english)
    return text


def expected(fixtures, name, output, base):
    text = (fixtures / "expected" / name).read_text(encoding="utf-8")
    return translate(text).replace("{output}", str(output)).replace("{fixtures}", str(base))


@pytest.mark.parametrize(
    "case, tex, order",
    [("bib", "sample.tex", None), ("appearance", "sample.tex", "appearance"), ("none", "nocites.tex", None)],
)
def test_prune_matches_original(fixtures, tmp_path, capsys, case, tex, order):
    base = tmp_path / "in"
    shutil.copytree(fixtures, base)
    output = tmp_path / "out.bib"
    argv = ["prune", str(base / tex), str(base / "sample.bib"), str(output)]
    if order:
        argv[1:1] = ["--order", order]
    assert main(argv) == 0
    captured = capsys.readouterr()
    assert output.read_text(encoding="utf-8") == (fixtures / "expected" / f"prune_{case}.bib").read_text(
        encoding="utf-8"
    )
    assert captured.out == expected(fixtures, f"prune_{case}.out", output, base)
    assert captured.err == expected(fixtures, f"prune_{case}.err", output, base)


def test_prune_in_place(fixtures, tmp_path, capsys):
    bib_file = tmp_path / "refs.bib"
    shutil.copy(fixtures / "sample.bib", bib_file)
    assert main(["prune", str(fixtures / "sample.tex"), str(bib_file), str(bib_file)]) == 0
    assert bib_file.read_text(encoding="utf-8") == (fixtures / "expected" / "prune_bib.bib").read_text(
        encoding="utf-8"
    )


def test_prune_missing_file_is_a_clean_error(tmp_path, capsys):
    code = main(["prune", str(tmp_path / "nope.tex"), str(tmp_path / "x.bib"), str(tmp_path / "o.bib")])
    assert code == 1
    err = capsys.readouterr().err
    assert "nope.tex" in err and "Traceback" not in err


def test_prune_bad_order_is_usage_error(capsys):
    with pytest.raises(SystemExit) as info:
        main(["prune", "--order", "random", "a.tex", "b.bib", "c.bib"])
    assert info.value.code == 2


def quarto_keys(path):
    from bib_curator import bib

    return [entry["ID"] for entry in bib.load_bibliography(path).entries]


def test_prune_a_quarto_document(fixtures, tmp_path, capsys):
    output = tmp_path / "out.bib"
    quarto = fixtures / "quarto"
    assert main(["prune", str(quarto / "chapter.qmd"), str(quarto / "refs.bib"), str(output)]) == 0
    captured = capsys.readouterr()
    assert sorted(quarto_keys(output)) == sorted(
        [
            "nocitedA", "nocitedB", "hanna2018universal", "mullainathan2017machine",
            "hoerl1970ridge", "athey2016recursive", "wager2018estimation", "smith:2020",
            "doe.2019", "suppressed2001", "braced_key", "endkey", "commakey", "semikey",
            "afterprice",
        ]
    )
    assert "neverCited" not in output.read_text(encoding="utf-8")
    assert captured.err == ""


def test_prune_a_quarto_document_in_order_of_appearance(fixtures, tmp_path):
    output = tmp_path / "out.bib"
    quarto = fixtures / "quarto"
    assert main(["prune", "--order", "appearance", str(quarto / "chapter.qmd"), str(quarto / "refs.bib"),
                 str(output)]) == 0
    assert quarto_keys(output)[:4] == ["nocitedA", "nocitedB", "hanna2018universal", "mullainathan2017machine"]


def test_prune_nocite_star_keeps_the_whole_bib(fixtures, tmp_path, capsys):
    quarto = fixtures / "quarto"
    document = tmp_path / "a.qmd"
    document.write_text("---\nnocite: |\n  @*\n---\n\nOnly [@hanna2018universal].\n", encoding="utf-8")
    output = tmp_path / "out.bib"
    assert main(["prune", str(document), str(quarto / "refs.bib"), str(output)]) == 0
    captured = capsys.readouterr()
    assert quarto_keys(output) == quarto_keys(quarto / "refs.bib")
    assert "nocite: @*" in captured.err and "keeping every entry" in captured.err
    assert "Entries written" in captured.out


def test_prune_nocite_star_alone_does_not_warn_about_no_citations(tmp_path, capsys):
    document = tmp_path / "a.md"
    document.write_text("---\nnocite: '@*'\n---\n\nNothing else.\n", encoding="utf-8")
    (tmp_path / "r.bib").write_text("@article{a, year = {2000}}\n")
    assert main(["prune", str(document), str(tmp_path / "r.bib"), str(tmp_path / "o.bib")]) == 0
    assert "no citations found" not in capsys.readouterr().err


def test_prune_a_quarto_project_keeps_what_the_documents_with_that_bib_cite(fixtures, tmp_path, capsys):
    book = fixtures / "quarto_book"
    output = tmp_path / "out.bib"
    assert main(["prune", str(book / "_quarto.yml"), str(book / "references.bib"), str(output)]) == 0
    captured = capsys.readouterr()
    # the union of index, methods (with its nocite) and the appendix; not what intro.qmd
    # cites against its own other.bib, nor unused1999
    assert quarto_keys(output) == ["alpha2000", "beta2010", "gamma2015", "delta2020", "epsilon2005"]
    assert captured.err == ""


def test_prune_a_quarto_project_with_its_own_bib_chapter(fixtures, tmp_path):
    book = fixtures / "quarto_book"
    output = tmp_path / "out.bib"
    assert main(["prune", str(book / "chapters" / "intro.qmd"), str(book / "other.bib"), str(output)]) == 0
    assert quarto_keys(output) == ["own2018", "own2019"]


def test_prune_a_project_with_nocite_star_keeps_everything(tmp_path, capsys):
    (tmp_path / "_quarto.yml").write_text("bibliography: r.bib\nbook:\n  chapters: [a.qmd, b.qmd]\n")
    (tmp_path / "a.qmd").write_text("[@x]\n")
    (tmp_path / "b.qmd").write_text("---\nnocite: '@*'\n---\n")
    (tmp_path / "r.bib").write_text("@article{x, year={2000}}\n@article{y, year={2001}}\n")
    assert main(["prune", str(tmp_path / "_quarto.yml"), str(tmp_path / "r.bib"), str(tmp_path / "o.bib")]) == 0
    assert quarto_keys(tmp_path / "o.bib") == ["x", "y"]
    assert "keeping every entry" in capsys.readouterr().err


def test_prune_a_project_with_a_missing_chapter_is_a_clean_error(tmp_path, capsys):
    (tmp_path / "_quarto.yml").write_text("book:\n  chapters: [gone.qmd]\n")
    (tmp_path / "r.bib").write_text("")
    assert main(["prune", str(tmp_path / "_quarto.yml"), str(tmp_path / "r.bib"), str(tmp_path / "o.bib")]) == 2
    err = capsys.readouterr().err
    assert "gone.qmd" in err and "Traceback" not in err

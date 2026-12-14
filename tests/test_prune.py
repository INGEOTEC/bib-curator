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

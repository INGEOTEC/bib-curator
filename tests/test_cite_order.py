"""Regression against the outputs of the original ``check_cite_order.py``
(INGEOTEC/LegalIA-overleaf at d4e955b), stored in ``fixtures/expected/``."""

import pytest

from bib_curator.cli import main
from bib_curator.commands.cite_order import out_of_order


def translate(text: str) -> str:
    return text.replace("línea ", "line ").replace(
        "citas fuera de orden cronológico:", "citations out of chronological order:"
    )


@pytest.mark.parametrize(
    "tex, name, code",
    [("sample.tex", "cite_order_sample.out", 1), ("sorted.tex", "cite_order_sorted.out", 0)],
)
def test_cite_order_matches_original(fixtures, capsys, tex, name, code):
    assert main(["cite-order", str(fixtures / tex), str(fixtures / "sample.bib")]) == code
    out = capsys.readouterr().out
    assert out == translate((fixtures / "expected" / name).read_text(encoding="utf-8"))


def test_equal_years_are_in_order():
    years = {"a": 2015, "b": 2015, "c": 2016}
    assert out_of_order(r"\citep{b, a, c}", years) == []
    assert out_of_order(r"\citet{c, a}", years) == [(1, [("c", 2016), ("a", 2015)])]


def test_cite_and_capitalised_variants_are_not_checked():
    # Like the original: only \citep and \citet (and starred forms) are checked.
    years = {"a": 2020, "b": 2000}
    assert out_of_order(r"\cite{a, b} \parencite{a, b} \Citep{a, b}", years) == []
    assert out_of_order(r"\citep*[e.g.][]{a, b}", years) == [(1, [("a", 2020), ("b", 2000)])]


def test_wrong_arguments_exit_2():
    with pytest.raises(SystemExit) as info:
        main(["cite-order", "only.tex"])
    assert info.value.code == 2

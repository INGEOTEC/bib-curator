import pytest

from bib_curator import titles


@pytest.mark.parametrize(
    "a, b",
    [
        ("Deep Learning", "deep learning"),
        ("{Deep} {L}earning", "Deep learning"),
        ("Deep learning.", "Deep  learning"),
        (r"\emph{Deep} learning", "Deep learning"),
        (r"Garc{\'\i}a's na\"{\i}ve caf\'e", "García's naïve café"),
        (r"Stra{\ss}e \c{c}a \v{s}e", "Strasse ca se"),
        ("Law & Order", "Law and Order"),
        (r"Law \& Order", "law and order"),
        ("The <i>in vitro</i> study", "The in vitro study"),
        ("LegisSearch: models -- for law", "legissearch models for law"),
        (r"$\alpha$-Learning", "-learning"),
    ],
)
def test_same_title(a, b):
    assert titles.same_title(a, b), (titles.normalize(a), titles.normalize(b))


def test_different_titles():
    assert not titles.same_title("Deep learning", "Shallow learning")
    assert not titles.same_title("", "")
    assert not titles.same_title(None, "x")


def test_normalize():
    assert titles.normalize(r"  \textbf{Attention}  Is ALL you {N}eed!  ") == "attention is all you need"
    assert titles.normalize(None) == ""


def test_commands_are_not_mistaken_for_accents():
    # \c and \v are accents only when followed by a braced letter or a space.
    assert titles.normalize(r"\cite{x} and \vspace{2pt} text") == "x and 2pt text"


def test_words_keeps_case():
    assert titles.words(r"LegisSearch: Retrieval {M}odels for Garc{\'\i}a") == [
        "LegisSearch", "Retrieval", "Models", "for", "Garcia",
    ]


def test_unicode_punctuation_and_letters():
    # Review fix-1, found on a real project: U+2010 hyphens, em dashes and ß.
    assert titles.same_title("Hallucination‐Free AI", "{Hallucination-Free} AI")
    assert titles.same_title("codes—part I", "codes---part I")
    assert titles.same_title("Großberger", r"Gro{\ss}berger")
    assert titles.key_words("codes—part") == ["codes", "part"]
    assert titles.key_words("LEGAL‐BERT and t-SNE, version 1.0") == ["LEGALBERT", "and", "tSNE", "version", "10"]

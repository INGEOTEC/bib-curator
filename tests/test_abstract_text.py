from bib_curator import abstract_text as at


def test_inverted_index():
    assert at.from_inverted_index({"world": [1], "hello": [0, 2]}) == "hello world hello"
    assert at.from_inverted_index(None) is None
    assert at.from_inverted_index({}) is None


def test_tidy_strips_jats_and_html():
    text = "<jats:title>Abstract</jats:title>\n<jats:p>We  study <i>law</i> &amp; order.</jats:p>"
    assert at.tidy(text) == "We study law & order."


def test_tidy_leading_word():
    assert at.tidy("Summary: Short text") == "Short text"
    assert at.tidy("ABSTRACT. Short text") == "Short text"


def test_tidy_drops_prepended_affiliations():
    text = "1Institute for Law, Germany. 2Applied Lab e-mail: first.example; second.example One of the results."
    assert at.tidy(text) == "One of the results."


def test_tidy_arxiv_control_space():
    assert at.tidy("We use 3\\ GPUs") == "We use 3 GPUs"


def test_plausible():
    assert not at.plausible("Too short to be an abstract")
    assert not at.plausible("Smith J., Doe A. Journal Of Legal Studies Vol. 3, Pages 1-20.")
    assert at.plausible("We study how abstracts are written and why they matter for readers.")


def test_latex_escape():
    assert at.latex_escape("100% of a_b & {c} $d #e ~f ^g \\h") == (
        r"100\% of a\_b \& \{c\} \$d \#e \textasciitilde{}f \textasciicircum{}g \textbackslash{}h"
    )

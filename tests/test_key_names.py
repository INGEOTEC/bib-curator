import json

import pytest

from bib_curator.cli import main
from bib_curator.commands.key_names import expected_key, follows_default


@pytest.mark.parametrize(
    "entry, key",
    [
        ({"author": "Colombo, Ana and Pérez, Luis", "year": "2025",
          "title": "LegisSearch: Retrieval and Ranking Models"}, "Colombo2025LegisSearchModels"),
        ({"author": "LeCun, Yann and others", "year": "2015", "title": "Deep learning"}, "LeCun2015DeepLearning"),
        ({"author": "Ashish Vaswani", "year": "2017", "title": "Attention Is All You Need"},
         "Vaswani2017AttentionNeed"),
        ({"author": r"Garc{\'\i}a, Luis", "year": "2021", "title": "A survey of the field"},
         "Garcia2021SurveyField"),
        ({"author": "van der Berg, Jan", "year": "2010", "title": "On graphs"}, "VanDerBerg2010Graphs"),
        ({"author": "{World Health Organization}", "year": "2020", "title": "The {COVID}-19 report"},
         "WorldHealthOrganization2020COVID19Report"),
        # Review fix-1 (found on a real project): hyphenated and dotted words
        # are one word of the key, not cut at the hyphen or the dot.
        ({"author": "Chalkidis, Ilias", "year": "2020",
          "title": "{LEGAL-BERT}: The Muppets straight out of Law School"}, "Chalkidis2020LEGALBERTSchool"),
        ({"author": "Magesh, Varun", "year": "2025",
          "title": "Hallucination-Free? Assessing the Reliability of Leading AI Legal Research Tools"},
         "Magesh2025HallucinationFreeTools"),
        ({"author": "van der Maaten, Laurens", "year": "2008", "title": "Visualizing Data using t-SNE"},
         "VanDerMaaten2008VisualizingTSNE"),
        ({"author": "{OASIS TC}", "year": "2023", "title": "{LegalDocumentML (LegalDocML) Version 1.0}"},
         "OASISTC2023LegalDocumentML10"),
    ],
)
def test_expected_key(entry, key):
    assert expected_key(entry) == key


def test_follows_default():
    assert follows_default("Smith2015DataLaw", "Smith2015DataLaw")
    assert follows_default("smith2015datalaw", "Smith2015DataLaw")
    assert follows_default("Smith2015DataLawb", "Smith2015DataLaw")
    assert not follows_default("Smith2015DataLaw2", "Smith2015DataLaw")
    assert not follows_default("smith15", "Smith2015DataLaw")


def test_command_flags_and_prints_expected(fixtures, capsys):
    code = main(["key-names", str(fixtures / "metadata.bib")])
    out = capsys.readouterr().out
    assert code == 1
    assert "BAD Bengio2015DeepLearning" not in out  # follows the rule (wrong authors are not its business)
    assert "BAD LeCun2015DeepEveryone" not in out
    assert "expected: LeCun2015DeepLearning" in out
    assert "BAD LeCun2015DeepLearningScience" in out
    assert "BAD Vaswani2018AttentionNeed" not in out
    assert "BAD Nobody2000Book" in out and "expected: Nobody2000BookIdentifiers" in out
    assert "7 entries: 2 key(s) do not follow LastnameYearFirstwordLastword" in out


def test_all_good_exit_0(tmp_path, capsys):
    (tmp_path / "a.bib").write_text("@article{LeCun2015DeepLearning, author = {LeCun, Yann},"
                                    " title = {Deep learning}, year = {2015}}\n")
    assert main(["key-names", str(tmp_path / "a.bib")]) == 0


def test_pattern_from_configuration(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.bib").write_text("@article{lecun15, author = {LeCun, Yann}, title = {Deep learning},"
                                    " year = {2015}}\n@misc{BAD-KEY, title = {X}}\n")
    (tmp_path / ".bib-curator.json").write_text(json.dumps({"key_pattern": "[a-z]+\\d{2}"}))
    monkeypatch.chdir(tmp_path)
    assert main(["key-names", "a.bib"]) == 1
    out = capsys.readouterr().out
    assert "BAD BAD-KEY" in out and "lecun15" not in out
    assert main(["key-names", "a.bib", "--pattern", ".*"]) == 0


def test_invalid_pattern_is_usage_error(tmp_path, capsys):
    (tmp_path / "a.bib").write_text("@misc{A, title = {X}}\n")
    assert main(["key-names", str(tmp_path / "a.bib"), "--pattern", "("]) == 2

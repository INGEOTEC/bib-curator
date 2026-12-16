import json

import pytest

from bib_curator import bib
from bib_curator.commands.verify_metadata import compare
from bib_curator.entry_builder import assign_key, entry_from_record, expected_key
from bib_curator.sources import Record, arxiv, crossref


@pytest.fixture
def nature(fixtures):
    return crossref.parse(json.loads((fixtures / "http" / "crossref_nature14539.json").read_text()))


@pytest.fixture
def attention(fixtures):
    (record,) = arxiv.parse((fixtures / "http" / "arxiv_1706.03762.xml").read_bytes())
    return record


def test_journal_article(nature):
    entry = entry_from_record(nature)
    assert entry["ENTRYTYPE"] == "article"
    assert entry["author"] == "LeCun, Yann and Bengio, Yoshua and Hinton, Geoffrey"
    assert entry["title"] == "Deep learning"
    assert entry["journal"] == "Nature"
    assert entry["year"] == "2015"
    assert entry["volume"] == "521" and entry["number"] == "7553" and entry["pages"] == "436--444"
    assert entry["doi"] == "10.1038/nature14539"
    assert "publisher" not in entry
    assert compare({**entry, "ID": "x"}, nature) == []


def test_arxiv_is_misc_with_eprint(attention):
    entry = entry_from_record(attention)
    assert entry["ENTRYTYPE"] == "misc"
    assert entry["eprint"] == "1706.03762" and entry["archiveprefix"] == "arXiv"
    assert entry["url"] == "https://arxiv.org/abs/1706.03762"
    assert entry["author"].startswith("Vaswani, Ashish and Shazeer, Noam")
    assert "Gomez, Aidan N." in entry["author"]
    assert compare({**entry, "ID": "x"}, attention) == []
    assert bib.arxiv_id_of(entry) == "1706.03762"


@pytest.mark.parametrize(
    "kind, entry_type, venue_field",
    [
        ("proceedings-article", "inproceedings", "booktitle"),
        ("book-chapter", "incollection", "booktitle"),
        ("book", "book", None),
        ("posted-content", "misc", "howpublished"),
        ("dataset", "misc", "howpublished"),
    ],
)
def test_type_mapping(kind, entry_type, venue_field):
    record = Record(source="CrossRef", title="T & U", names=["Doe, Jane"], venues=["Venue 50%"], years=[2020],
                    doi="10.1/x", kind=kind, publisher="Pub", pages="1-2")
    entry = entry_from_record(record)
    assert entry["ENTRYTYPE"] == entry_type
    assert entry["title"] == r"T \& U"
    if venue_field:
        assert entry[venue_field] == r"Venue 50\%"
    if entry_type in ("book", "incollection", "inproceedings"):
        assert entry["publisher"] == "Pub"


def test_title_keeps_spelling_and_drops_tags():
    record = Record(source="CrossRef", title="The <i>LegisSearch</i> Corpus: BERT for Law", years=[2024],
                    names=["Colombo, Ana"], kind="journal-article")
    assert entry_from_record(record)["title"] == "The LegisSearch Corpus: BERT for Law"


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


def test_key_follows_rule(nature, attention):
    for record in (nature, attention):
        entry = entry_from_record(record)
        key = assign_key(entry, [])
        assert entry["ID"] == key
        assert key == expected_key(entry)
    assert assign_key(entry_from_record(nature), []) == "LeCun2015DeepLearning"
    assert assign_key(entry_from_record(attention), []) == "Vaswani2017AttentionNeed"


def test_key_collisions_get_suffixes(nature):
    entry = entry_from_record(nature)
    assert assign_key(entry, ["LeCun2015DeepLearning"]) == "LeCun2015DeepLearninga"
    assert assign_key(entry, ["lecun2015deeplearning", "LeCun2015DeepLearninga"]) == "LeCun2015DeepLearningb"
    assert expected_key(entry) == "LeCun2015DeepLearning"


def test_organisation_author():
    record = crossref.parse({"message": {"title": ["Report"], "author": [{"name": "World Health Organization"}],
                                         "type": "report", "issued": {"date-parts": [[2020]]}}})
    entry = entry_from_record(record)
    assert entry["author"] == "{World Health Organization}"
    assert assign_key(entry, []) == "WorldHealthOrganization2020Report"


def test_title_includes_the_crossref_subtitle():
    # Review fix-1: CrossRef keeps subtitles apart; the added entry cites both.
    record = Record(source="CrossRef", title="The Pleadings Game",
                    subtitle="An exercise in computational dialectics", years=[1994],
                    names=["Gordon, Thomas F."], authors=["Gordon"], kind="journal-article")
    entry = entry_from_record(record)
    assert entry["title"] == "The Pleadings Game: An exercise in computational dialectics"
    assert compare({**entry, "ID": "K"}, record) == []
